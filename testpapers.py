"""v0.8.73: Teachers' room -> Test papers. A teacher uploads a test paper they prepared; a head teacher reviews it and comments.

Who sees a paper (v0.8.93): the teacher who uploaded it, the head teachers and the admins of the Teachers' room. A HEAD TEACHER'S own paper: that
head teacher and the admins only, not another head teacher. "All classes" (v0.8.90) no longer opens test papers. Nobody else: another teacher gets
"not found" for the paper, its files and its comments, and never sees it in the list. Students never reach any route here.

The steps:
  1. The teacher uploads the paper (title, optional batch and test date, notes, the file). Status: "To review". The head teachers are told
     (when there is no head teacher, the admins of the Teachers' room are).
  2. A head teacher or an admin opens it, downloads it, and writes a comment with one of: "Approve", "Needs changes" or a plain comment.
     The teacher is told. A head teacher's own paper is reviewed by an admin.
  3. For "Needs changes" the teacher uploads a corrected version (version 2, 3, ...). Every version is kept; the status goes back to
     "To review" and the reviewers are told. The teacher can also reply with a comment.
  Approving again after a new version is the same step 2.

Changing a paper: the teacher edits the title, batch, date and notes of their own paper. Deleting: the teacher, while it is not approved;
an admin, any time. Deleting removes every version's file. Every step is in the activity log.

  GET    /api/staff/papers?status=&teacher_id=&q=      the papers this person may see, with counts per status
  POST   /api/staff/papers                             multipart {title, batch_id, test_date, notes, file}
  GET    /api/staff/papers/<id>                         the paper, its versions and its comments
  PATCH  /api/staff/papers/<id>                         {title, batch_id, test_date, notes}  the teacher who uploaded it (or an admin)
  DELETE /api/staff/papers/<id>                         the teacher while not approved, or an admin
  POST   /api/staff/papers/<id>/versions               multipart {file, note}  the teacher who uploaded it: a corrected version
  POST   /api/staff/papers/<id>/comments               {body, decision: "" | "approved" | "changes"}  decisions: head teacher / admin
  GET    /api/staff/papers/<id>/files/<vid>            one version's file
"""
import datetime as dt
import re

from flask import g, jsonify, request

AREA = "staff_room"
STATUSES = ("submitted", "changes", "approved")
WORDS = {"submitted": "To review", "changes": "Needs changes", "approved": "Approved"}
MAX_COMMENT = 4000


def register(app, c, save, rm, send):
    """save(file) -> (stored, shown), rm(stored), send(stored, shown): the Teachers' room's own file helpers (same checks, same private area)."""
    db, rows, one, audit, err, auth = c.db, c.rows, c.one, c.audit, c.err, c.auth
    ROOM = auth("admin", "teacher", perm=AREA)

    def is_head(uid):
        r = one("SELECT t.is_head FROM teachers t JOIN users u ON u.id=t.user_id WHERE t.user_id=? AND u.role='teacher' AND u.is_active=1", (uid,))
        return bool(r and r["is_head"])

    def reviewer():
        return g.user["role"] == "admin" or is_head(g.user["id"])

    def heads():
        return [r["id"] for r in rows("SELECT u.id,u.role,u.permissions FROM users u JOIN teachers t ON t.user_id=u.id "
                                      "WHERE u.role='teacher' AND u.is_active=1 AND t.is_head=1") if c.has_perm(r, AREA)]

    def reviewers_to_tell(owner):
        """Head teachers; for a head teacher's own paper, or with no head teacher, the admins of the Teachers' room."""
        ids = [] if is_head(owner) else heads()
        return ids or [i for i in c.notify_admins_with(AREA) if i != owner]

    def form():
        return request.form if request.form else (request.get_json(silent=True) or {})

    def paper_for(pid):
        """The paper when this person may see it, else None (the caller answers 404: a paper someone may not see does not exist for them)."""
        p = one("SELECT * FROM test_papers WHERE id=?", (pid,))
        if not p: return None
        return p if may_see(p, g.user["id"], g.user["role"]) else None

    def may_see(p, uid, role):
        return role == "admin" or p["teacher_id"] == uid or (is_head(uid) and not is_head(p["teacher_id"]))

    def who_may(p, ids):
        """Of these people, the ones who can (still) see the paper: nobody is told about a paper they cannot open."""
        return [u["id"] for u in rows("SELECT id,role FROM users WHERE is_active=1") if u["id"] in set(ids) and may_see(p, u["id"], u["role"])]

    def fields(d, creating):
        out = {}
        if creating or "title" in d:
            title = re.sub(r"\s+", " ", str(d.get("title") or "")).strip()
            if not title: return None, "Give the paper a title, for example \"Mid-term test, Arabic Level 1\""
            out["title"] = title[:160]
        if creating or "batch_id" in d:
            b = d.get("batch_id")
            if b in (None, "", "0", 0): out["batch_id"] = None
            else:
                try: b = int(b)
                except (TypeError, ValueError): return None, "Batch not found"
                if not one("SELECT id FROM batches WHERE id=?", (b,)): return None, "Batch not found"
                out["batch_id"] = b
        if creating or "test_date" in d:
            v = str(d.get("test_date") or "").strip()
            if v:
                try: dt.date.fromisoformat(v)
                except ValueError: return None, "Enter the test date like 2027-01-20"
            out["test_date"] = v or None
        if creating or "notes" in d:
            out["notes"] = str(d.get("notes") or "").strip()[:2000] or None
        return out, None

    LIST = ("SELECT p.id,p.title,p.teacher_id,p.batch_id,p.test_date,p.notes,p.status,p.version,p.created_at,p.updated_at,p.reviewed_at,"
            "u.full_name AS teacher_name,r.full_name AS reviewed_by_name,b.code AS batch_code,co.name AS course_name,"
            "(SELECT COUNT(*) FROM test_paper_comments x WHERE x.paper_id=p.id) AS comments "
            "FROM test_papers p LEFT JOIN users u ON u.id=p.teacher_id LEFT JOIN users r ON r.id=p.reviewed_by "
            "LEFT JOIN batches b ON b.id=p.batch_id LEFT JOIN courses co ON co.id=b.course_id")

    def shape(p):
        x = dict(p)
        x["status_text"] = WORDS.get(p["status"], p["status"])
        x["mine"] = p["teacher_id"] == g.user["id"]
        return x

    @app.get("/api/staff/papers")
    @ROOM
    def tp_list():
        rv, me = reviewer(), g.user["id"]
        OTHER_HEADS = "p.teacher_id NOT IN (SELECT t.user_id FROM teachers t JOIN users h ON h.id=t.user_id WHERE t.is_head=1 AND h.role='teacher' AND h.is_active=1)"
        w, a = ([], []) if g.user["role"] == "admin" else ([f"(p.teacher_id=? OR {OTHER_HEADS})"], [me]) if rv else (["p.teacher_id=?"], [me])
        seen, seen_a = list(w), list(a)
        if request.args.get("teacher_id", "").isdigit() and rv: w.append("p.teacher_id=?"); a.append(int(request.args["teacher_id"]))
        q = (request.args.get("q") or "").strip()[:80]
        if q: w.append("(LOWER(p.title) LIKE ? OR LOWER(COALESCE(u.full_name,'')) LIKE ?)"); a += [f"%{q.lower()}%"] * 2
        base = rows(LIST + (" WHERE " + " AND ".join(w) if w else "") + " ORDER BY CASE p.status WHEN 'submitted' THEN 0 WHEN 'changes' THEN 1 ELSE 2 END, "
                    "COALESCE(p.updated_at, p.created_at) DESC, p.id DESC LIMIT 500", a)
        counts = {s: sum(1 for p in base if p["status"] == s) for s in STATUSES}
        st = request.args.get("status") or ""
        shown = [p for p in base if not st or p["status"] == st]
        teachers = rows("SELECT DISTINCT u.id,u.full_name FROM test_papers p JOIN users u ON u.id=p.teacher_id" + (" WHERE " + " AND ".join(seen) if seen else "") + " ORDER BY u.full_name", seen_a) if rv else []
        return jsonify(papers=[shape(p) for p in shown], counts=counts, can_review=reviewer(), sees_all=rv, is_admin=g.user["role"] == "admin",
                       teachers=[dict(t) for t in teachers], no_head=not heads(), is_head=g.user["role"] == "teacher" and rv)

    @app.post("/api/staff/papers")
    @ROOM
    def tp_add():
        v, m = fields(form(), True)
        if m: return err(m)
        f = request.files.get("file")
        if not (f and f.filename): return err("Attach the test paper (PDF, Word or a photo)")
        try: stored, shown = save(f)
        except ValueError as x: return err(str(x))
        now, me = c.utc_stamp(), g.user["id"]
        try:
            pid = db().execute("INSERT INTO test_papers(teacher_id,title,batch_id,test_date,notes,status,version,created_at) VALUES(?,?,?,?,?,?,?,?)",
                               (me, v["title"], v["batch_id"], v["test_date"], v["notes"], "submitted", 1, now)).lastrowid
            db().execute("INSERT INTO test_paper_files(paper_id,version,file,file_name,note,uploaded_by,created_at) VALUES(?,?,?,?,?,?,?)",
                         (pid, 1, stored, shown, None, me, now))
            audit("test_paper_add", "test_paper", pid, v["title"])
            c.notify(reviewers_to_tell(me), "test_paper", f"Test paper to review: {v['title']}"[:120], f"From {g.user['full_name']}", f"staff_room:{pid}")
            db().commit()
        except Exception:
            db().rollback(); rm(stored); raise
        return jsonify(id=pid), 201

    @app.get("/api/staff/papers/<int:pid>")
    @ROOM
    def tp_get(pid):
        p = paper_for(pid)
        if not p: return err("Test paper not found", 404)
        x = shape(one(LIST + " WHERE p.id=?", (pid,)))
        vs = rows("SELECT v.id,v.version,v.file_name,v.note,v.created_at,u.full_name AS uploaded_by_name FROM test_paper_files v "
                  "LEFT JOIN users u ON u.id=v.uploaded_by WHERE v.paper_id=? ORDER BY v.version DESC", (pid,))
        cs = rows("SELECT x.id,x.user_id,x.body,x.decision,x.version,x.created_at,u.full_name AS author,u.role AS author_role,COALESCE(t.is_head,0) AS author_head "
                  "FROM test_paper_comments x LEFT JOIN users u ON u.id=x.user_id LEFT JOIN teachers t ON t.user_id=x.user_id "
                  "WHERE x.paper_id=? ORDER BY x.id", (pid,))
        rv, mine, adm = reviewer(), p["teacher_id"] == g.user["id"], g.user["role"] == "admin"
        x.update(versions=[dict(v) for v in vs],
                 comments=[{**dict(cm), "author_head": bool(cm["author_head"]) and cm["author_role"] == "teacher", "mine": cm["user_id"] == g.user["id"]} for cm in cs],
                 can_decide=rv and (not mine or adm), can_upload=mine, can_edit=mine or adm,
                 can_delete=adm or (mine and p["status"] != "approved"))
        return jsonify(x)

    @app.patch("/api/staff/papers/<int:pid>")
    @ROOM
    def tp_edit(pid):
        p = paper_for(pid)
        if not p: return err("Test paper not found", 404)
        if p["teacher_id"] != g.user["id"] and g.user["role"] != "admin": return err("Only the teacher who uploaded it can change it", 403)
        v, m = fields(request.get_json(silent=True) or {}, False)
        if m: return err(m)
        if not v: return err("Nothing to update")
        ch = {k: x for k, x in v.items() if str(p[k] or "") != str(x or "")}
        if not ch: return jsonify(ok=True, changed=False)
        db().execute(f"UPDATE test_papers SET {','.join(k + '=?' for k in ch)}, updated_at=? WHERE id=?", (*ch.values(), c.utc_stamp(), pid))
        audit("test_paper_update", "test_paper", pid, "; ".join(f"{k}: {p[k]} -> {ch[k]}" for k in ch)); db().commit()
        return jsonify(ok=True, changed=True)

    @app.delete("/api/staff/papers/<int:pid>")
    @ROOM
    def tp_delete(pid):
        p = paper_for(pid)
        if not p: return err("Test paper not found", 404)
        adm, mine = g.user["role"] == "admin", p["teacher_id"] == g.user["id"]
        if not (adm or mine): return err("Only the teacher who uploaded it or an admin can delete it", 403)
        if mine and not adm and p["status"] == "approved": return err("An approved paper can only be deleted by an admin", 403)
        files = [r["file"] for r in rows("SELECT file FROM test_paper_files WHERE paper_id=?", (pid,))]
        db().execute("DELETE FROM test_paper_comments WHERE paper_id=?", (pid,))
        db().execute("DELETE FROM test_paper_files WHERE paper_id=?", (pid,))
        db().execute("DELETE FROM test_papers WHERE id=?", (pid,))
        audit("test_paper_delete", "test_paper", pid, f"{p['title']} ({len(files)} version(s))" + ("" if mine else f", uploaded by user {p['teacher_id']}"))
        db().commit()
        for f in files: rm(f)
        return jsonify(ok=True)

    @app.post("/api/staff/papers/<int:pid>/versions")
    @ROOM
    def tp_version(pid):
        p = paper_for(pid)
        if not p: return err("Test paper not found", 404)
        if p["teacher_id"] != g.user["id"]: return err("Only the teacher who uploaded the paper can add a corrected version", 403)
        f = request.files.get("file")
        if not (f and f.filename): return err("Attach the corrected paper")
        note = str(form().get("note") or "").strip()[:MAX_COMMENT] or None
        try: stored, shown = save(f)
        except ValueError as x: return err(str(x))
        n, now = int(p["version"] or 1) + 1, c.utc_stamp()
        try:
            db().execute("INSERT INTO test_paper_files(paper_id,version,file,file_name,note,uploaded_by,created_at) VALUES(?,?,?,?,?,?,?)",
                         (pid, n, stored, shown, note, g.user["id"], now))
            db().execute("UPDATE test_papers SET version=?, status='submitted', updated_at=? WHERE id=?", (n, now, pid))
            if note:
                db().execute("INSERT INTO test_paper_comments(paper_id,user_id,body,decision,version,created_at) VALUES(?,?,?,?,?,?)", (pid, g.user["id"], note, None, n, now))
            audit("test_paper_version", "test_paper", pid, f"{p['title']}: version {n}", old=p["status"], new="submitted")
            tell = ([p["reviewed_by"]] if p["reviewed_by"] and p["reviewed_by"] != g.user["id"] else []) + reviewers_to_tell(g.user["id"])
            c.notify(who_may(p, tell) or reviewers_to_tell(p["teacher_id"]), "test_paper", f"Corrected test paper to review: {p['title']}"[:120], f"Version {n} from {g.user['full_name']}" + (f": {note}" if note else ""), f"staff_room:{pid}")
            db().commit()
        except Exception:
            db().rollback(); rm(stored); raise
        return jsonify(ok=True, version=n), 201

    @app.post("/api/staff/papers/<int:pid>/comments")
    @ROOM
    def tp_comment(pid):
        p = paper_for(pid)
        if not p: return err("Test paper not found", 404)
        d = request.get_json(silent=True) or {}
        text = str(d.get("body") or "").strip()
        decision = d.get("decision") or None
        if decision not in (None, "approved", "changes"): return err("Choose Approve, Needs changes or a comment")
        mine, adm = p["teacher_id"] == g.user["id"], g.user["role"] == "admin"
        if decision:
            if not reviewer(): return err("Only a head teacher or an admin can approve or ask for changes", 403)
            if mine and not adm: return err("Your own paper is reviewed by an admin", 403)
            if decision == "changes" and not text: return err("Write what needs to change")
        elif not text: return err("Write a comment")
        if len(text) > MAX_COMMENT: return err(f"A comment can be at most {MAX_COMMENT} characters")
        now = c.utc_stamp()
        db().execute("INSERT INTO test_paper_comments(paper_id,user_id,body,decision,version,created_at) VALUES(?,?,?,?,?,?)",
                     (pid, g.user["id"], text or None, decision, p["version"], now))
        if decision:
            db().execute("UPDATE test_papers SET status=?, reviewed_by=?, reviewed_at=?, updated_at=? WHERE id=?", (decision, g.user["id"], now, now, pid))
            audit("test_paper_" + decision, "test_paper", pid, f"{p['title']} v{p['version']}" + (f": {text[:200]}" if text else ""), old=p["status"], new=decision)
        if not mine:   # a reviewer wrote: tell the teacher
            title = {"approved": f"Test paper approved: {p['title']}", "changes": f"Changes asked on your test paper: {p['title']}"}.get(decision, f"Comment on your test paper: {p['title']}")
            c.notify([p["teacher_id"]], "test_paper", title[:120], f"{g.user['full_name']}: {text}" if text else g.user["full_name"], f"staff_room:{pid}")
        else:          # the teacher replied: tell whoever reviewed it, or the head teachers
            tell = [p["reviewed_by"]] if p["reviewed_by"] else reviewers_to_tell(g.user["id"])
            c.notify([i for i in who_may(p, tell) or reviewers_to_tell(p["teacher_id"]) if i != g.user["id"]], "test_paper", f"Reply on test paper: {p['title']}"[:120], f"{g.user['full_name']}: {text}", f"staff_room:{pid}")
        db().commit()
        return jsonify(ok=True, status=decision or p["status"]), 201

    @app.get("/api/staff/papers/<int:pid>/files/<int:vid>")
    @ROOM
    def tp_file(pid, vid):
        p = paper_for(pid)
        if not p: return err("Test paper not found", 404)
        v = one("SELECT file, file_name FROM test_paper_files WHERE id=? AND paper_id=?", (vid, pid))
        if not v or not v["file"]: return err("File not found", 404)
        return send(v["file"], v["file_name"])
