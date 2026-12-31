"""v0.8.89: results per course. Each course says which kinds of work make the final mark and how many marks each is worth
(Dhivehi Level 1: class work 10, tutorials 10, assignments 20, final test 60; Arabic Level 1 has a class test as well).

PARTS and where their marks come from:
  classwork    Classroom -> Assignments, type "Class work or homework"
  tutorials    graded tutorial answers. A tutorial counts for a batch when it is of the batch's course and was posted between the batch's start date and
               its test date (or last class date); a graded answer sent in that time counts too. Comment-only tutorials never count
  assignments  type "Assignment"
  class_test   type "Test / quiz"
  final_test   type "Final test", and the tests of the Final test tab after an admin approved the grade

Two numbers, never mixed:
  so far  only what is graded. Marks of a part = points got / points possible of the graded items x the part's marks
  final   made when an admin publishes the batch's results, and kept as it was then (final_results). Class work, tutorials and assignments with no
          work and no mark count as 0. A student with ungraded work, or without a mark for a test, gets no final result until that is fixed.
A course without a setup behaves as before this version: single marks and an average.

  GET/PUT /api/courses/<id>/results-setup   admin with Courses   {parts: {part: marks}, pass_mark}; the marks add up to 100; {} removes the setup
  GET     /api/results/<batch>              admin with Classroom, the batch's own teacher
  POST    /api/results/<batch>/publish      admin with Classroom; again = update with the marks of now
  POST    /api/results/<batch>/withdraw     admin with Classroom
Students get theirs inside GET /api/my/grades ("result").
"""
import json

from flask import g, jsonify, request

import auditview

PARTS = ("classwork", "tutorials", "assignments", "class_test", "final_test")
NAMES = {"classwork": "Class work and homework", "tutorials": "Tutorials", "assignments": "Assignments", "class_test": "Class test", "final_test": "Final test"}
ZERO_IF_MISSING = ("classwork", "tutorials", "assignments")
# what a teacher picks when adding work: type -> (assignments.kind, assignments.result_part)
TYPES = {"assignment": ("assignment", None), "classwork": ("assignment", "classwork"), "test": ("test", None), "final_test": ("test", "final_test")}


def part_of(a, finals=()):
    """The part an assignments row counts in."""
    if a["id"] in finals: return "final_test"
    return a["result_part"] or ("class_test" if a["kind"] == "test" else "assignments")


def register(app, c, manage, roster, batch_att):
    db, rows, one, audit, err, auth = c.db, c.rows, c.one, c.audit, c.err, c.auth
    q = lambda x: ",".join("?" * len(x))

    def scheme(cid):
        """({part: marks} in the order of PARTS, pass mark). Empty = not set up."""
        w = {r["part"]: r["weight"] for r in rows("SELECT part,weight FROM course_result_parts WHERE course_id=?", (cid,))}
        return {p: w[p] for p in PARTS if p in w}, (one("SELECT pass_mark FROM courses WHERE id=?", (cid,)) or {}).get("pass_mark") or 50

    def work(b, sids):
        """{student: {part: [item]}}. item: title, max_points, due_date, grade, feedback, status (graded | submitted | pending)."""
        out = {s: {p: [] for p in PARTS} for s in sids}
        if not sids: return out
        def put(sid, part, x, s, submitted):
            grade = s["grade"] if s else None
            out[sid][part].append({"id": x["id"], "title": x["title"], "max_points": x["max_points"], "due_date": x.get("due_date"), "grade": grade, "feedback": s["feedback"] if s else None,
                                   "status": "graded" if grade is not None else "submitted" if submitted else "pending"})
        finals = {r["assignment_id"] for r in rows("SELECT assignment_id FROM (SELECT batch_id,assignment_id FROM final_tests UNION ALL SELECT batch_id,assignment_id FROM final_test_batches) f WHERE batch_id=? AND assignment_id IS NOT NULL", (b["id"],))}
        subs = {(r["assignment_id"], r["student_id"]): r for r in rows(
            f"SELECT s.assignment_id,s.student_id,s.grade,s.feedback,s.submitted_at FROM submissions s JOIN assignments a ON a.id=s.assignment_id WHERE a.batch_id=? AND s.student_id IN ({q(sids)})", (b["id"], *sids))}
        for a in rows("SELECT id,title,kind,result_part,max_points,due_date FROM assignments WHERE batch_id=? ORDER BY COALESCE(due_date,'9999-12-31'),id", (b["id"],)):
            for sid in sids:
                s = subs.get((a["id"], sid))
                put(sid, part_of(a, finals), a, s, bool(s and s["submitted_at"]))
        # tutorials belong to a course, not to a batch: the batch's own time decides
        d = one("SELECT start_date,test_date,last_class_date FROM batches WHERE id=?", (b["id"],))
        lo = auditview.utc_bounds(d["start_date"][:10]) if d["start_date"] else ""
        end = d["test_date"] or d["last_class_date"]
        hi = auditview.utc_bounds(end[:10], end=True) if end else "9999"
        tuts = rows("SELECT id,title,max_points,created_at FROM tutorials WHERE course_id=? AND max_points IS NOT NULL ORDER BY id", (b["course_id"],))
        ans = {(r["tutorial_id"], r["student_id"]): r for r in rows(
            "SELECT s.tutorial_id,s.student_id,s.grade,s.feedback,s.submitted_at FROM tutorial_submissions s JOIN tutorials t ON t.id=s.tutorial_id "
            f"WHERE t.course_id=? AND s.student_id IN ({q(sids)})", (b["course_id"], *sids))} if tuts else {}
        inside = lambda at: lo <= (at or "") < hi
        for t in tuts:
            for sid in sids:
                s = ans.get((t["id"], sid))
                if inside(t["created_at"]) or (s and inside(s["submitted_at"])): put(sid, "tutorials", t, s, bool(s))
        return out

    def marks(got, mx, weight):
        return round(got * weight / mx, 1) if mx else None

    def result(weights, pass_mark, parts):
        """One student's numbers, from work()."""
        out, final, zero, why = [], [], 0, []
        for p, w in weights.items():
            items = parts[p]
            done = [i for i in items if i["grade"] is not None]
            waiting = sum(1 for i in items if i["status"] == "submitted")
            none = [i for i in items if i["status"] == "pending"]
            got, mx = sum(i["grade"] for i in done), sum(i["max_points"] for i in done)
            out.append({"part": p, "weight": w, "marks": marks(got, mx, w), "graded": len(done), "count": len(items)})
            if waiting: why.append({"why": "to_grade", "part": p, "n": waiting})
            elif not items or (p not in ZERO_IF_MISSING and none): why.append({"why": "no_mark", "part": p, "n": len(none)})
            zero += len(none) if p in ZERO_IF_MISSING else 0
            final.append({"part": p, "weight": w, "marks": marks(got, mx + sum(i["max_points"] for i in none), w) or 0})
        got = [x for x in out if x["marks"] is not None]
        total = round(sum(x["marks"] for x in final), 1)
        return {"parts": out, "earned": round(sum(x["marks"] for x in got), 1), "out_of": sum(x["weight"] for x in got), "not_ready": why, "missing": zero,
                "if_published": None if why else {"parts": final, "total": total, "passed": total >= pass_mark}}

    def published(bid, sid=None):
        return {r["student_id"]: {"total": r["total"], "passed": bool(r["passed"]), "pass_mark": r["pass_mark"], "parts": json.loads(r["parts"]), "published_at": r["published_at"]}
                for r in rows("SELECT * FROM final_results WHERE batch_id=?" + (" AND student_id=?" if sid else ""), (bid, sid) if sid else (bid,))}

    def for_student(uid, bs):
        """{batch id: what this student may see}: the setup, their own graded items by part, marks so far, and the final result once published. None = no setup."""
        out = {}
        for b in bs:
            weights, pm = scheme(b["course_id"])
            fin = published(b["id"], uid).get(uid)
            if not weights and not fin: out[b["id"]] = None; continue
            mine = work(b, [uid])[uid]
            r = result(weights, pm, mine)
            hidden = {x["assignment_id"] for x in rows("SELECT assignment_id FROM (SELECT batch_id,assignment_id FROM final_tests UNION ALL SELECT batch_id,assignment_id FROM final_test_batches) f WHERE batch_id=? AND assignment_id IS NOT NULL", (b["id"],))}
            show = lambda p: [i for i in mine[p] if i["grade"] is not None or p != "final_test" or i["id"] not in hidden]   # an approval that is still going on is not shown
            for x in r["parts"]: x["items"] = show(x["part"])
            out[b["id"]] = {"pass_mark": pm, "parts": r["parts"], "earned": r["earned"], "out_of": r["out_of"], "final": fin,
                            "other": [i for p in PARTS if p not in weights for i in show(p) if p != "tutorials"]}
        return out

    def batch_results(b):
        weights, pm = scheme(b["course_id"])
        sts, fin = roster(b["id"]), published(b["id"])
        out = {"parts": [{"part": p, "weight": w} for p, w in weights.items()], "pass_mark": pm, "students": []}
        w, att = work(b, [s["id"] for s in sts]) if weights else {}, batch_att(b["id"])
        for s in sts:
            r = result(weights, pm, w[s["id"]]) if weights else {"parts": [], "earned": 0, "out_of": 0, "not_ready": [], "missing": 0, "if_published": None}
            f, now_ = fin.get(s["id"]), r["if_published"]
            out["students"].append({"student_id": s["id"], "full_name": s["full_name"], **r, "attendance_pct": att.get(s["id"], {}).get("pct"), "final": f,
                                    "changed": bool(f and weights and (not now_ or now_["total"] != f["total"] or now_["passed"] != f["passed"]))})
        return out
    app.extensions["batch_results"] = batch_results

    @app.get("/api/courses/<int:cid>/results-setup")
    @auth("admin", perm="courses")
    def rs_get(cid):
        if not one("SELECT 1 x FROM courses WHERE id=?", (cid,)): return err("Course not found", 404)
        w, pm = scheme(cid)
        return jsonify(parts=w, pass_mark=pm)

    @app.put("/api/courses/<int:cid>/results-setup")
    @auth("admin", perm="courses")
    def rs_put(cid):
        co = one("SELECT name FROM courses WHERE id=?", (cid,))
        if not co: return err("Course not found", 404)
        d = request.get_json(silent=True) or {}
        given = d.get("parts")
        if not isinstance(given, dict) or any(p not in PARTS for p in given): return err("Unknown part of the final mark")
        whole = lambda v: 0 if v in (None, "") else int(str(v))
        try: new, pm = {p: whole(given.get(p)) for p in PARTS}, whole(d.get("pass_mark", 50))
        except ValueError: return err("Marks must be whole numbers")
        if any(v < 0 or v > 100 for v in new.values()): return err("Marks must be from 0 to 100")
        new = {p: v for p, v in new.items() if v}
        if new and sum(new.values()) != 100: return err(f"The marks must add up to 100. They add up to {sum(new.values())}.")
        if not 1 <= pm <= 100: return err("The pass mark must be from 1 to 100")
        old, old_pm = scheme(cid)
        say = lambda w, p: ", ".join(f"{NAMES[k]} {v}" for k, v in w.items()) + f"; pass {p}" if w else "not set up"
        db().execute("DELETE FROM course_result_parts WHERE course_id=?", (cid,))
        for p, v in new.items(): db().execute("INSERT INTO course_result_parts(course_id,part,weight) VALUES(?,?,?)", (cid, p, v))
        db().execute("UPDATE courses SET pass_mark=? WHERE id=?", (pm, cid))
        audit("results_setup", "course", cid, f"{co['name']}: {say(old, old_pm)} -> {say(new, pm)}", course_id=cid); db().commit()
        return jsonify(ok=True, parts=new, pass_mark=pm)

    @app.get("/api/results/<int:bid>")
    @auth("admin", "teacher", perm="classroom")
    def rs_batch(bid):
        b, e = manage(bid)
        if e: return e
        return jsonify(batch_results(b))

    @app.post("/api/results/<int:bid>/publish")
    @auth("admin", perm="classroom")
    def rs_publish(bid):
        b, e = manage(bid)
        if e: return e
        r = batch_results(b)
        if not r["parts"]: return err("Set up how results are counted for this course first (Courses, Edit).", 409)
        ready = [s for s in r["students"] if s["if_published"]]
        if not ready: return err("No student is ready yet. The list shows what is missing for each.", 409)
        co = one("SELECT c.name FROM courses c WHERE c.id=?", (b["course_id"],))
        for s in ready:
            n, sid = s["if_published"], s["student_id"]
            db().execute("DELETE FROM final_results WHERE batch_id=? AND student_id=?", (bid, sid))
            db().execute("INSERT INTO final_results(batch_id,student_id,total,passed,pass_mark,parts,published_at,published_by) VALUES(?,?,?,?,?,?,?,?)",
                         (bid, sid, n["total"], int(n["passed"]), r["pass_mark"], json.dumps(n["parts"]), c.utc_stamp(), g.user["id"]))
            if not s["final"] or s["changed"]:
                c.notify([sid], "grade", "Final result" if not s["final"] else "Final result updated", f"{co['name']}: {n['total']:g} / 100", "progress")
                audit("publish_result", "final_result", sid, f"{s['full_name']}: {n['total']:g} / 100", batch_id=bid, old=s["final"]["total"] if s["final"] else None, new=n["total"])
        db().commit()
        return jsonify(ok=True, published=len(ready), not_ready=len(r["students"]) - len(ready))

    @app.post("/api/results/<int:bid>/withdraw")
    @auth("admin", perm="classroom")
    def rs_withdraw(bid):
        b, e = manage(bid)
        if e: return e
        n = one("SELECT COUNT(*) n FROM final_results WHERE batch_id=?", (bid,))["n"]
        if not n: return err("No results are published for this batch", 409)
        db().execute("DELETE FROM final_results WHERE batch_id=?", (bid,))
        audit("withdraw_results", "batch", bid, f"{n} final results taken back", batch_id=bid); db().commit()
        return jsonify(ok=True, withdrawn=n)

    return for_student
