"""v0.8.86: Final tests: the question paper, handing in scanned work, and grading with two approvals.

In the test (times: finaltest.clock)
  reading   the students see the question paper; the writing time has not started
  running   they write; the paper stays on the screen (and the test link, when the test also has one)
  handin    they photograph or scan their pages and upload them. "Stop writing" starts this earlier for one student.

            v0.8.92: "Hand in" -> check_state waiting: the student stays in the test area while the invigilator looks at the pages in the test room.
            "ok" -> the student may press Finish; "back" (with a reason) -> the student corrects the pages and hands in again. Nobody is shut out by
            a slow check: waiting lasts up to finaltest.CHECK_MIN after the close, then the work counts as handed in.

After the test each student's work moves through these steps (final_test_students.work). Every move is in the test's log.
  submitted   handed in: with the invigilator, who checks the pages (and may add a missing one, or take away a wrong one)
      send -> sent         waits for an admin
      approve -> released  the batch's teacher sees it now, and gives a grade and feedback (kept as a draft, nobody else is told)
      submit -> graded     waits for an admin
      publish -> published the grade is in the gradebook (assignments/submissions, kind "test") and the student is told
  An admin can send work back: "return" (sent -> submitted, to the invigilator) and "return_grades" (graded or published -> released, to the
  teacher), always with a reason. A published grade stays in the gradebook until the corrected one is approved.

  POST   /api/final-tests/<id>/paper                 admin: multipart {file}: attach or replace the question paper
  DELETE /api/final-tests/<id>/paper                 admin
  GET    /api/final-tests/<id>/paper?client=         admin and invigilator; the student in the test while reading or writing; the teacher when it is over
  POST   /api/final-tests/<id>/stop-writing          student {client}
  POST   /api/final-tests/<id>/hand-in               student {client}
  POST   /api/final-tests/<id>/files                 multipart {file}: the student in the hand-in time (client), or the invigilator/admin for one (student_id)
  GET    /api/final-tests/<id>/files/<fid>           the student whose it is; invigilator and admin; the teacher once it is released
  DELETE /api/final-tests/<id>/files/<fid>?client=   the same people as the upload
  GET    /api/final-tests/<id>/papers                everybody's work, for the invigilator, admin and teacher
  POST   /api/final-tests/<id>/papers/move           {step, student_ids, note}
  POST   /api/final-tests/<id>/papers/<sid>/grade    {grade, feedback}: the teacher (or an admin)
"""
from types import SimpleNamespace

from flask import g, jsonify, request

import common

MAX_PAGES = 30
STATES = ("submitted", "sent", "released", "graded", "published")
TEACHER_SEES = ("released", "graded", "published")
# step: (from, to, who, needs a reason)
STEPS = {
    "send": (("submitted",), "sent", "staff", False),
    "return": (("sent",), "submitted", "admin", True),
    "approve": (("sent",), "released", "admin", False),
    "submit": (("released",), "graded", "teacher", False),
    "return_grades": (("graded", "published"), "released", "admin", True),
    "publish": (("graded",), "published", "admin", False),
}


def state(st):
    """Where a student's work is, or None when there is none (not taken, or still in the test)."""
    if st["work"]: return st["work"]
    return "submitted" if st["status"] == "finished" or (st["status"] == "removed" and st["entered_at"]) else None


def register(app, c, ft):
    db, rows, one, audit, err, auth, store = c.db, c.rows, c.one, c.audit, c.err, c.auth, c.store
    PEOPLE = auth("admin", "teacher", "invigilator", perm={"admin": ft.AREA, "teacher": "classroom"})
    ALL = auth("admin", "teacher", "invigilator", "student", perm={"admin": ft.AREA, "teacher": "classroom"})
    GRADER = auth("admin", "teacher", perm={"admin": ft.AREA, "teacher": "classroom"})
    HANDS = auth("admin", "invigilator", "student", perm={"admin": ft.AREA})
    NF = ("Final test not found", 404)

    def teaches(T): return T["batch_id"] in app.extensions["teacher_batches"](g.user["id"]) or app.extensions["reads_all"]()   # v0.8.90: reading only

    def reach(tid):
        """The test for an admin, its invigilator or its teacher, else None."""
        if g.user["role"] == "teacher":
            T = ft.test(tid)
            return T if T and teaches(T) else None
        return ft.watch(tid)

    def files(tid, sid):
        return [{"id": f["id"], "name": f["file_name"], "by_staff": f["uploaded_by"] != sid} for f in
                rows("SELECT id,file_name,uploaded_by FROM final_test_files WHERE test_id=? AND student_id=? ORDER BY id", (tid, sid))]

    def counts(T):
        out = dict.fromkeys(STATES, 0)
        for st in rows("SELECT status,work,entered_at FROM final_test_students WHERE test_id=?", (T["id"],)):
            s = state(st)
            if s: out[s] += 1
        return {k: v for k, v in out.items() if k in TEACHER_SEES} if g.user["role"] == "teacher" else out

    def result(T, st):
        """What the student may know about their work. The grade only after an admin approved it (then it is the gradebook's)."""
        s = state(st) if st else None
        if not s: return None
        r = one("SELECT grade,feedback FROM submissions WHERE assignment_id=? AND student_id=?", (T["assignment_id"], st["student_id"])) if T["assignment_id"] else None
        return {"files": files(T["id"], st["student_id"]), **({"grade": r["grade"], "feedback": r["feedback"], "max_points": T["max_points"]} if r and r["grade"] is not None else {})}

    def delete_files(T):
        """With the test. Before the commit: files kept in the database go in the same transaction."""
        for f in rows("SELECT file FROM final_test_files WHERE test_id=?", (T["id"],)): store.delete("learning", f["file"])
        if T["paper_file"]: store.delete("learning", T["paper_file"])

    def save(f):
        name, _, shown = common.save_private(f, store, "learning")
        return name, shown

    def send(stored, shown):
        return common.file_headers(store.send("learning", stored, shown or stored), shown or stored)

    # ---------- the question paper ----------
    @app.post("/api/final-tests/<int:tid>/paper")
    @ft.ADMIN
    def fp_paper_set(tid):
        T = ft.test(tid)
        if not T: return err(*NF)
        ph = ft.phase(ft.clock(T))
        if ph in ("handin", "over"): return err("This test is over", 409)
        if not T["paper_file"] and ph in ("reading", "running"): return err("The test has already started without a paper, so one cannot be added now. Add a new test instead.", 409)
        try: stored, shown = save(request.files.get("file"))
        except ValueError as x: return err(str(x))
        try:
            if T["paper_file"]: store.delete("learning", T["paper_file"])
            db().execute("UPDATE final_tests SET paper_file=?, paper_name=?, updated_at=? WHERE id=?", (stored, shown, ft.text(ft.utcnow()), tid))
            if ph in ("reading", "running"): ft.event(tid, None, "paper_replaced", None, g.user["id"])
            audit("final_test_paper", "final_test", tid, f"{T['title']}: {shown}" + (" (replaced)" if T["paper_file"] else ""), batch_id=T["batch_id"]); db().commit()
        except Exception:
            db().rollback(); store.delete("learning", stored); db().commit(); raise
        return jsonify(ok=True), 201

    @app.delete("/api/final-tests/<int:tid>/paper")
    @ft.ADMIN
    def fp_paper_del(tid):
        T = ft.test(tid)
        if not T or not T["paper_file"]: return err("File not found", 404)
        if ft.phase(ft.clock(T)) in ("reading", "running", "handin"): return err("The test is running. You can replace the paper, but not take it away.", 409)
        store.delete("learning", T["paper_file"])
        db().execute("UPDATE final_tests SET paper_file=NULL, paper_name=NULL WHERE id=?", (tid,))
        audit("final_test_paper_removed", "final_test", tid, T["title"], batch_id=T["batch_id"]); db().commit()
        return jsonify(ok=True)

    @app.get("/api/final-tests/<int:tid>/paper")
    @ALL
    def fp_paper_get(tid):
        role = g.user["role"]
        if role == "student":
            T, st, bad = ft.inside(tid)
            if bad: return bad
            if ft.phase(ft.clock(T, st)) not in ("reading", "running") or (T["camera"] == "required" and not st["cam"]): return err("The paper is not open now", 403)
        else:
            T = reach(tid)
            if not T: return err(*NF)
            ph = ft.phase(ft.clock(T))
            if role == "teacher" and ph != "over": return err("The paper can be opened when the test is over", 403)
            if role == "invigilator" and ph == "early": return err("The paper can be opened when the test area opens", 403)
        if not T["paper_file"]: return err("File not found", 404)
        return send(T["paper_file"], T["paper_name"])

    # ---------- handing in ----------
    @app.post("/api/final-tests/<int:tid>/stop-writing")
    @ft.STUDENT
    def fp_stop(tid):
        T, st, bad = ft.inside(tid)
        if bad: return bad
        if not T["uploads"]: return err("This test has no pages to hand in", 409)
        if ft.phase(ft.clock(T, st)) != "running": return err("You can do this only in the writing time", 409)
        db().execute("UPDATE final_test_students SET wrote_at=?, away=0 WHERE test_id=? AND student_id=?", (ft.text(ft.utcnow()), tid, g.user["id"]))
        ft.event(tid, g.user["id"], "stopped_writing"); db().commit()
        return jsonify(ok=True)

    @app.post("/api/final-tests/<int:tid>/hand-in")
    @ft.STUDENT
    def fp_hand_in(tid):
        T, st, bad = ft.inside(tid)
        if bad: return bad
        if not T["uploads"]: return err("This test has no pages to hand in", 409)
        if st["check_state"] in ("waiting", "ok"): return jsonify(ok=True)   # pressed twice
        if ft.phase(ft.clock(T, st)) != "handin": return err("Pages can be handed in only in the hand-in time", 409)
        db().execute("UPDATE final_test_students SET check_state='waiting', check_note=NULL, handed_in_at=?, away=0 WHERE test_id=? AND student_id=?", (ft.text(ft.utcnow()), tid, g.user["id"]))
        ft.event(tid, g.user["id"], "handed_in", str(len(files(tid, g.user["id"])))); db().commit()
        return jsonify(ok=True)

    def hand(tid, sid=None):
        """Who may add or take away pages now: (test, student id, error answer)."""
        if g.user["role"] == "student":
            T, st, bad = ft.inside(tid)
            if bad: return None, None, bad
            if not T["uploads"]: return None, None, err("This test has no pages to hand in", 409)
            if st["check_state"] in ("waiting", "ok"): return None, None, err("You have already handed in your pages", 409)
            if ft.phase(ft.clock(T, st)) != "handin": return None, None, err("Pages can be uploaded only in the hand-in time", 409)
            return T, g.user["id"], None
        T = ft.watch(tid)
        st = ft.row(tid, sid) if T and sid else None
        if not st: return None, None, err("Student not found in this test", 404)
        ft.close_out(T); st = ft.row(tid, sid)
        if st["status"] == "in": return None, None, err("This student is still in the test", 409)
        s = state(st)
        if s is None and ft.phase(ft.clock(T)) != "over": return None, None, err("The test is not over yet", 409)
        if s not in (None, "submitted") and not (s == "sent" and g.user["role"] == "admin"): return None, None, err("This work has already been sent on", 409)
        return T, sid, None

    @app.post("/api/final-tests/<int:tid>/files")
    @HANDS
    def fp_file_add(tid):
        T, sid, bad = hand(tid, request.form.get("student_id", type=int))
        if bad: return bad
        if len(files(tid, sid)) >= MAX_PAGES: return err(f"At most {MAX_PAGES} files can be handed in")
        try: stored, shown = save(request.files.get("file"))
        except ValueError as x: return err(str(x))
        now, staff = ft.text(ft.utcnow()), g.user["role"] != "student"
        try:
            fid = db().execute("INSERT INTO final_test_files(test_id,student_id,file,file_name,uploaded_by,created_at) VALUES(?,?,?,?,?,?)", (tid, sid, stored, shown, g.user["id"], now)).lastrowid
            if staff:   # pages that reached the academy another way; a student who never got to hand in counts as handed in now
                db().execute("UPDATE final_test_students SET status=CASE WHEN status='allowed' THEN 'finished' ELSE status END, work=COALESCE(work,'submitted'), handed_in_at=COALESCE(handed_in_at,?) WHERE test_id=? AND student_id=?", (now, tid, sid))
                ft.event(tid, sid, "page_added", shown, g.user["id"]); audit("final_test_page_add", "final_test", tid, f"student {sid}: {shown}", batch_id=T["batch_id"])
            db().commit()
        except Exception:
            db().rollback(); store.delete("learning", stored); db().commit(); raise
        return jsonify(id=fid, files=files(tid, sid)), 201

    @app.delete("/api/final-tests/<int:tid>/files/<int:fid>")
    @HANDS
    def fp_file_del(tid, fid):
        f = one("SELECT * FROM final_test_files WHERE id=? AND test_id=?", (fid, tid))
        T, sid, bad = hand(tid, f["student_id"] if f else None)
        if bad: return bad
        if not f or f["student_id"] != sid: return err("File not found", 404)
        store.delete("learning", f["file"]); db().execute("DELETE FROM final_test_files WHERE id=?", (fid,))
        if g.user["role"] != "student":
            ft.event(tid, sid, "page_removed", f["file_name"], g.user["id"]); audit("final_test_page_remove", "final_test", tid, f"student {sid}: {f['file_name']}", batch_id=T["batch_id"])
        db().commit()
        return jsonify(ok=True, files=files(tid, sid))

    @app.get("/api/final-tests/<int:tid>/files/<int:fid>")
    @ALL
    def fp_file_get(tid, fid):
        f = one("SELECT * FROM final_test_files WHERE id=? AND test_id=?", (fid, tid))
        if not f: return err("File not found", 404)
        if g.user["role"] == "student": ok = f["student_id"] == g.user["id"]
        else: ok = reach(tid) and (g.user["role"] != "teacher" or state(ft.row(tid, f["student_id"])) in TEACHER_SEES)
        return send(f["file"], f["file_name"]) if ok else err("File not found", 404)

    # ---------- checking, approving, grading ----------
    @app.get("/api/final-tests/<int:tid>/papers")
    @PEOPLE
    def fp_list(tid):
        T = reach(tid)
        if not T: return err(*NF)
        ft.close_out(T)
        role, out, waiting = g.user["role"], [], 0
        by = {}
        for f in rows("SELECT id,student_id,file_name,uploaded_by FROM final_test_files WHERE test_id=? ORDER BY id", (tid,)):
            by.setdefault(f["student_id"], []).append({"id": f["id"], "name": f["file_name"], "by_staff": f["uploaded_by"] != f["student_id"]})
        for st in rows("SELECT s.*,u.full_name,u.login_id,r.full_name AS graded_by_name FROM final_test_students s JOIN users u ON u.id=s.student_id LEFT JOIN users r ON r.id=s.graded_by "
                       "WHERE s.test_id=? ORDER BY u.full_name", (tid,)):
            s = state(st)
            if role == "teacher" and s not in TEACHER_SEES: waiting += 1 if s else 0; continue
            x = {"id": st["student_id"], "full_name": st["full_name"], "login_id": st["login_id"], "status": st["status"], "state": s, "handed_in_at": st["handed_in_at"], "checked": st["check_state"] == "ok",
                 "away_count": st["away_count"], "files": by.get(st["student_id"], [])}
            if s and (role != "invigilator" or s == "submitted"): x["note"] = st["work_note"]   # a note from an admin to whoever has the work now
            if role != "invigilator": x.update(grade=st["grade"], feedback=st["feedback"], graded_by=st["graded_by_name"])   # an invigilator never sees grades
            out.append(x)
        return jsonify(test=ft.card(T), students=out, waiting=waiting, role=role)

    @app.post("/api/final-tests/<int:tid>/papers/<int:sid>/grade")
    @GRADER
    def fp_grade(tid, sid):
        T = reach(tid); st = ft.row(tid, sid) if T else None
        if not st or (g.user["role"] == "teacher" and state(st) not in TEACHER_SEES): return err("Student not found in this test", 404)
        if state(st) != "released": return err("This grade has been sent and cannot be changed now. An admin can send it back.", 409)
        d = request.get_json(silent=True) or {}
        try: gr = round(float(d.get("grade")), 2)
        except (TypeError, ValueError): gr = None
        if gr is None or not 0 <= gr <= T["max_points"]: return err(f"Grade must be a number from 0 to {T['max_points']}")
        db().execute("UPDATE final_test_students SET grade=?, feedback=?, graded_by=?, graded_at=? WHERE test_id=? AND student_id=?",
                     (gr, str(d.get("feedback") or "").strip()[:2000] or None, g.user["id"], ft.text(ft.utcnow()), tid, sid))
        audit("final_test_grade", "final_test", tid, f"student {sid}: {gr} / {T['max_points']}", batch_id=T["batch_id"], old=st["grade"], new=gr); db().commit()
        return jsonify(ok=True, grade=gr)

    def to_gradebook(T, sts):
        """The approved grades become a "test" in the batch's gradebook. Made once per test, at the first approval. Does not commit."""
        aid = T["assignment_id"]
        if not aid:
            aid = db().execute("INSERT INTO assignments(batch_id,title,kind,max_points,created_by) VALUES(?,?,'test',?,?)", (T["batch_id"], T["title"], T["max_points"], g.user["id"])).lastrowid
            db().execute("UPDATE final_tests SET assignment_id=? WHERE id=?", (aid, T["id"]))
        for st in sts:
            old = one("SELECT id FROM submissions WHERE assignment_id=? AND student_id=?", (aid, st["student_id"]))
            if old: db().execute("UPDATE submissions SET grade=?,feedback=?,graded_by=?,graded_at=? WHERE id=?", (st["grade"], st["feedback"], st["graded_by"], st["graded_at"], old["id"]))
            else: db().execute("INSERT INTO submissions(assignment_id,student_id,submitted_at,grade,feedback,graded_by,graded_at) VALUES(?,?,?,?,?,?,?)",
                               (aid, st["student_id"], st["handed_in_at"], st["grade"], st["feedback"], st["graded_by"], st["graded_at"]))
            c.notify([st["student_id"]], "grade", "Final test result", f"{T['title']}: {st['grade']:g} / {T['max_points']}", f"final_test:{T['id']}")

    @app.post("/api/final-tests/<int:tid>/papers/move")
    @PEOPLE
    def fp_move(tid):
        T, role = reach(tid), g.user["role"]
        if not T: return err(*NF)
        d = request.get_json(silent=True) or {}
        step = STEPS.get(d.get("step"))
        if not step: return err("Unknown action")
        frm, to, who, needs = step
        if role != "admin" and role != {"staff": "invigilator", "teacher": "teacher"}.get(who): return err("You do not have access to this", 403)
        note = str(d.get("note") or "").strip()[:500] or None
        if needs and not note: return err("Write the reason")
        try: ids = {int(i) for i in d.get("student_ids") or []}
        except (TypeError, ValueError): return err("Student not found")
        if not ids: return err("Choose at least one student")
        ft.close_out(T)
        sts = [st for st in rows("SELECT * FROM final_test_students WHERE test_id=?", (tid,)) if st["student_id"] in ids and state(st) in frm]
        if not sts: return err("This has already been done. Reload the page to see where the work is now.", 409)
        if d["step"] == "submit" and any(st["grade"] is None for st in sts): return err("Give every chosen student a grade first")
        for st in sts:
            db().execute("UPDATE final_test_students SET work=?, work_note=? WHERE test_id=? AND student_id=?", (to, note, tid, st["student_id"]))
            ft.event(tid, st["student_id"], "work_" + d["step"], note, g.user["id"])
        if d["step"] == "publish": to_gradebook(T, sts)
        audit("final_test_" + d["step"], "final_test", tid, "students " + ", ".join(str(st["student_id"]) for st in sts) + (f": {note}" if note else ""), batch_id=T["batch_id"], old=state(sts[0]), new=to)
        n, link = len(sts), f"final_test:{tid}"
        admins = [i for i in c.notify_admins_with(ft.AREA) if i != g.user["id"]]
        say = {"send": (admins, f"Test papers to approve: {T['title']}", f"{n} checked by {g.user['full_name']}", link),
               "return": ([i["id"] for i in ft.invigilators(tid)], f"Test papers sent back: {T['title']}", note, link),
               "approve": ([T["teacher_id"]] if T["teacher_id"] else [], f"Test papers to grade: {T['title']}", f"{n} papers", f"classroom:{T['batch_id']}:final"),
               "submit": (admins, f"Test grades to approve: {T['title']}", f"{n} graded by {g.user['full_name']}", link),
               "return_grades": ([T["teacher_id"]] if T["teacher_id"] else [], f"Test grades sent back: {T['title']}", note, f"classroom:{T['batch_id']}:final")}.get(d["step"])
        if say: c.notify(say[0], "final_test", say[1][:120], say[2], say[3])
        db().commit()
        return jsonify(ok=True, changed=n)

    return SimpleNamespace(files=files, counts=counts, result=result, delete_files=delete_files)
