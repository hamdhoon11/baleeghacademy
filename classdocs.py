"""v0.8.84: Classroom -> Outline and rules. The office uploads course outlines and rules and regulations; teachers and students read them.

A document is shown to one of:
  batch   one batch
  course  every batch of one course, new batches included (the usual choice for a course outline)
  all     every batch (the usual choice for the academy's rules and regulations)

Who may do what (checked here on every call):
  admin with Classroom   upload and delete; sees every document
  teacher                reads the documents of the batches they teach
  student                reads the documents of the batches they are ACTIVELY enrolled in (shown on top of their Materials page)

  GET    /api/class-docs?batch_id=     the documents of the caller's batches (or of one batch)
  POST   /api/class-docs               multipart {kind: outline|rules, scope: batch|course|all, batch_id, title?, note?, file}
  GET    /api/class-docs/<id>/file     the file
  DELETE /api/class-docs/<id>          remove it, with its file
"""
import re

from flask import g, jsonify, request

KINDS = {"outline": "Course outline", "rules": "Rules and regulations"}
SCOPES = ("batch", "course", "all")
ALLOWED = (".pdf", ".docx", ".pptx", ".jpg", ".jpeg", ".png")


def register(app, c, my_batches, save_file, rm, send_private):
    """The helpers are learning.py's own: my_batches(batch_id) is THE rule for whose batches these are. Returns visible(batches) for My files."""
    db, rows, one, audit, err, auth = c.db, c.rows, c.one, c.audit, c.err, c.auth
    READ = {"student": "materials", "teacher": "classroom", "admin": "classroom"}

    LIST = ("SELECT d.id,d.kind,d.scope,d.title,d.note,d.file_name,d.created_at,d.batch_id,d.course_id,b.code AS batch_code,co.name AS course_name,"
            "u.full_name AS uploader FROM class_docs d LEFT JOIN batches b ON b.id=d.batch_id LEFT JOIN courses co ON co.id=COALESCE(d.course_id,b.course_id) "
            "LEFT JOIN users u ON u.id=d.uploaded_by")

    def visible(bs):
        """The documents of these batches: outlines first, the newest first. No batch = nothing."""
        if not bs: return []
        ids, cids = sorted({b["id"] for b in bs}), sorted({b["course_id"] for b in bs})
        q = lambda x: ",".join("?" * len(x))
        return rows(f"{LIST} WHERE d.scope='all' OR (d.scope='course' AND d.course_id IN ({q(cids)})) OR (d.scope='batch' AND d.batch_id IN ({q(ids)})) "
                    "ORDER BY CASE d.kind WHEN 'outline' THEN 0 ELSE 1 END, d.id DESC", (*cids, *ids))

    def readers(scope, b):
        """(student ids, {teacher id: one of their batches}) of the document's batches; closed batches are not told."""
        w, a = ("1=1", []) if scope == "all" else ("b.id=?", [b["id"]]) if scope == "batch" else ("b.course_id=?", [b["course_id"]])
        w += " AND b.status<>'closed'"
        st = [r["id"] for r in rows("SELECT DISTINCT u.id FROM enrollments e JOIN batches b ON b.id=e.batch_id JOIN users u ON u.id=e.student_id "
                                    f"WHERE e.status='active' AND u.is_active=1 AND {w}", a)]
        te = {r["id"]: r["bid"] for r in rows(f"SELECT u.id, MIN(b.id) AS bid FROM batches b JOIN users u ON u.id=b.teacher_id WHERE u.is_active=1 AND {w} GROUP BY u.id", a)}
        return st, te

    @app.get("/api/class-docs")
    @auth(perm=READ)
    def cd_list():
        return jsonify(visible(my_batches(request.args.get("batch_id", type=int))))

    @app.post("/api/class-docs")
    @auth("admin", perm="classroom")
    def cd_add():
        f = request.form if request.form else (request.get_json(silent=True) or {})
        kind, scope = f.get("kind"), f.get("scope")
        if kind not in KINDS: return err("Choose Course outline or Rules and regulations")
        if scope not in SCOPES: return err("Choose who sees it")
        try: bid = int(f.get("batch_id") or 0)
        except (TypeError, ValueError): bid = 0
        b = one("SELECT id,code,course_id FROM batches WHERE id=?", (bid,)) if bid else None
        if scope != "all" and not b: return err("Batch not found", 404)
        title = re.sub(r"\s+", " ", str(f.get("title") or "")).strip()[:160] or KINDS[kind]
        note = str(f.get("note") or "").strip()[:1000] or None
        up = request.files.get("file")
        if not (up and up.filename): return err("Choose the file to upload")
        try: stored, shown = save_file(up, ALLOWED)
        except ValueError as x: return err(str(x))
        try:
            did = db().execute("INSERT INTO class_docs(kind,scope,batch_id,course_id,title,note,file,file_name,uploaded_by,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                               (kind, scope, b["id"] if scope == "batch" else None, b["course_id"] if scope == "course" else None,
                                title, note, stored, shown, g.user["id"], c.utc_stamp())).lastrowid
            students, teachers = readers(scope, b)
            say, key = f"New: {KINDS[kind].lower()}", f"class_doc:{did}"
            c.notify(students, "class_doc_new", say, title, "materials", key)          # students have no Classroom tab
            for t, one_batch in teachers.items():
                c.notify([t], "class_doc_new", say, title, f"classroom:{one_batch}:docs", key)
            audit("add_class_doc", "class_doc", did, f"{title} ({scope})", batch_id=b["id"] if scope == "batch" else None)
            db().commit()
        except Exception:
            db().rollback(); rm(stored); db().commit(); raise
        return jsonify(id=did), 201

    @app.get("/api/class-docs/<int:did>/file")
    @auth(perm=READ)
    def cd_file(did):
        d = one("SELECT file,file_name FROM class_docs WHERE id=?", (did,))
        if not d: return err("File not found", 404)
        if g.user["role"] != "admin" and not app.extensions["reads_all"]() and did not in {x["id"] for x in visible(my_batches())}: return err("You do not have access to this document", 403)
        return send_private(d["file"], d["file_name"])

    @app.delete("/api/class-docs/<int:did>")
    @auth("admin", perm="classroom")
    def cd_delete(did):
        d = one("SELECT title,scope,file,batch_id FROM class_docs WHERE id=?", (did,))
        if not d: return err("Document not found", 404)
        rm(d["file"])   # before the commit: files kept in the database are deleted by the same commit
        db().execute("DELETE FROM class_docs WHERE id=?", (did,))
        audit("delete_class_doc", "class_doc", did, f"{d['title']} ({d['scope']})", batch_id=d["batch_id"]); db().commit()
        return jsonify(ok=True)

    return visible
