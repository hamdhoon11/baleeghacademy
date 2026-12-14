"""v0.8.70: Office. Where the admins work together and talk to teachers.

Chats
  - "Admins": one conversation every admin with the Office area is in. It is made the first time anyone opens the Office.
  - Group chats: an admin makes one, names it and picks the members (admins and/or teachers). Members can be added and removed later.
  - Direct chats: one person to one person. Admins can start one with any admin or teacher; a teacher can start one with an admin.
  - The superadmin can open every conversation (oversight) and reads them without being a member. Posting needs membership.
  - Each person has their own unread count and can mute a conversation (no pop-ups from it).
Documents (the office documents library, "Files")
  - Every file sent in a chat or on a task is also kept in the library with a NAME the sender must give and a number (DOC-2026-0001), so it can
    be found, viewed and downloaded later and quoted ("see DOC-2026-0014"). Downloads are called "<number> <name>.<ext>".
  - Admins see every document. A teacher sees the documents of their own conversations and tasks.
  - Each view and download is written to the activity log; the document shows who opened it and when.
  - The name can be changed by the person who sent it or the superadmin (logged, old -> new). Only the superadmin deletes a document; its
    record (number, name, who sent it, when) stays and says "deleted".
Tasks
  - An admin gives a task (TSK-0001) to an admin or a teacher: title, details, priority, due date, and "needs approval" (on by default).
  - The person doing it marks it In progress, then "Send for approval". The superadmin approves it, or sends it back with a note (it opens
    again for the same person). A task without approval is simply marked Done.
  - An admin can also send an approval REQUEST straight to the superadmin (for example a purchase); the superadmin approves or declines it.
  - Comments and documents can be added to a task; every step is kept on the task's history and in the activity log.
  - Everyone involved gets a bell notification, which also pops up on their phone when they have turned that on (push.py).
Urgent alerts (v0.8.70)
  - The superadmin, and the admins and teachers the superadmin allows (users.can_send_urgent, Office -> Urgent alerts), can send a chat message
    or give a task "as an urgent alert". It reaches every member, muted or not, as a bell notification and a pop-up that stays on screen.
    It goes through Do Not Disturb only on phones where the person let the portal through; the Office shows each person how.
Notes (v0.8.76, admins only)
  - A note has a title, text, a colour, a due date and a pin. Lines written "[ ] ..." are a checklist ticked on the card.
  - Private notes are seen by their writer only (the superadmin cannot read them). Shared notes are seen and edited by every admin with the
    Office area; every change to a shared note is in the activity log with who did it. Private notes are kept out of the activity log, which
    other admins can read.
  - Done / Reopen keeps track of what is finished. On the due date (and after it, while still open) the daily reminder run notifies the writer.
  - Deleting keeps the row (deleted_at), so a shared note's history stays.
Updates (v0.8.78, admins only): portalupdates.py. What changed in each version, read from the CHANGES files; admins are told when a
  new version goes live, and the versions they have not looked at yet are added to the badge.
Who
  - Admins need the "office" area. Teachers need no area; they only ever see what they were added to or given.
"""
import datetime as dt, os, re, uuid

from flask import g, jsonify, request

import common, idcodes
from learning import ALLOWED_MATERIAL, magic_ok

MAX_BODY = 4000
PAGE = 60
CLOSED = ("approved", "done", "cancelled", "rejected")
PRIORITIES = ("low", "normal", "high", "urgent")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def register(app, c):
    db, rows, one, audit, err, auth, store = c.db, c.rows, c.one, c.audit, c.err, c.auth, c.store
    OFF = auth("admin", "teacher", perm={"admin": "office"})
    ADM = auth("admin", perm="office")
    import portalupdates; portalupdates.register(app, c)   # v0.8.78: Office -> Updates

    # ---------------- helpers ----------------
    def me(): return g.user["id"]
    def is_admin(): return g.user["role"] == "admin"
    def sup(): return is_admin() and c.is_super(g.user)
    def now(): return c.utc_stamp()

    def body_in():
        return request.form if request.form else (request.get_json(silent=True) or {})

    def office_admins():
        return [u for u in rows("SELECT id,full_name,role,permissions FROM users WHERE role='admin' AND is_active=1 ORDER BY full_name") if c.has_perm(u, "office")]

    def super_list():
        return [i for i in c.super_ids()]

    def person(uid):
        return one("SELECT id,full_name,role,is_active,permissions FROM users WHERE id=?", (uid,))

    def reachable(uid):
        """An active admin with the Office area, or any active teacher."""
        u = person(uid)
        if not u or not u["is_active"]: return None
        if u["role"] == "teacher": return u
        if u["role"] == "admin" and c.has_perm(u, "office"): return u
        return None

    def admins_thread():
        t = one("SELECT * FROM office_threads WHERE kind='admins' ORDER BY id LIMIT 1")
        if t: return t
        db().execute("INSERT INTO office_threads(kind,title,created_at) VALUES('admins','Admins',?)", (now(),))
        db().commit()
        return one("SELECT * FROM office_threads WHERE kind='admins' ORDER BY id LIMIT 1")

    def member_ids(t):
        if t["kind"] == "admins": return [u["id"] for u in office_admins()]
        return [r["user_id"] for r in rows("SELECT m.user_id FROM office_members m JOIN users u ON u.id=m.user_id WHERE m.thread_id=? AND m.removed_at IS NULL AND u.is_active=1", (t["id"],))]

    def is_member(t, uid=None):
        uid = uid or me()
        if t["kind"] == "admins": return g.user["role"] == "admin" if uid == me() else uid in member_ids(t)
        return bool(one("SELECT 1 AS x FROM office_members WHERE thread_id=? AND user_id=? AND removed_at IS NULL", (t["id"], uid)))

    def can_urgent(uid=None):
        uid = uid or me()
        if uid == me() and sup(): return True
        u = one("SELECT role,is_active,can_send_urgent FROM users WHERE id=?", (uid,))
        return bool(u and u["is_active"] and u["role"] in ("admin", "teacher") and u["can_send_urgent"]) or (uid != me() and uid in super_list())

    def is_urgent(d):
        return d.get("urgent") in (True, 1, "1", "true", "on")

    def can_see(t): return is_member(t) or sup()
    def can_post(t): return is_member(t) and not t["archived_at"]
    def can_manage(t): return t["kind"] == "group" and is_admin() and (is_member(t) or sup())

    def thread_or_404(tid):
        t = one("SELECT * FROM office_threads WHERE id=?", (tid,))
        if not t or not can_see(t): return None
        return t

    def thread_name(t, viewer=None):
        if t["kind"] == "admins": return "Admins"
        if t["kind"] == "group": return t["title"] or "Group"
        others = [r["full_name"] for r in rows("SELECT u.full_name FROM office_members m JOIN users u ON u.id=m.user_id WHERE m.thread_id=? AND m.user_id<>? ORDER BY u.full_name",
                                               (t["id"], viewer or me()))]
        return " & ".join(others) or "Direct chat"

    def reads(tid, uid):
        return one("SELECT * FROM office_reads WHERE thread_id=? AND user_id=?", (tid, uid))

    def set_read(tid, uid, last_id=None, muted=None):
        r = reads(tid, uid)
        if not r:
            db().execute("INSERT INTO office_reads(thread_id,user_id,last_read_id,muted) VALUES(?,?,?,?)", (tid, uid, last_id or 0, 1 if muted else 0))
            return
        if last_id is not None and last_id > r["last_read_id"]: db().execute("UPDATE office_reads SET last_read_id=? WHERE id=?", (last_id, r["id"]))
        if muted is not None: db().execute("UPDATE office_reads SET muted=? WHERE id=?", (1 if muted else 0, r["id"]))

    def system_msg(tid, text, task_id=None, doc_id=None):
        mid = db().execute("INSERT INTO office_messages(thread_id,user_id,kind,body,task_id,doc_id,created_at) VALUES(?,?,'system',?,?,?,?)",
                           (tid, me(), text[:MAX_BODY], task_id, doc_id, now())).lastrowid
        db().execute("UPDATE office_threads SET last_message_at=? WHERE id=?", (now(), tid))
        return mid

    # ---------------- documents ----------------
    def save_file(f):
        if not f or not f.filename: raise ValueError("A file is required")
        ext = os.path.splitext(f.filename.lower())[1]
        if ext not in ALLOWED_MATERIAL: raise ValueError("This file type is not allowed. Allowed: " + ", ".join(ALLOWED_MATERIAL))
        mb = common.cap_mb(int(app.config.get("LEARNING_MAX_MB", 20)))
        data = f.read(mb * 1024 * 1024 + 1)
        if not data: raise ValueError("The file is empty")
        if len(data) > mb * 1024 * 1024: raise ValueError(f"File is too large ({mb} MB max)")
        if not magic_ok(ext, data[:16]): raise ValueError("File content does not match its type")
        name = uuid.uuid4().hex + ext
        store.put("learning", name, data)
        return name, common.shown_name(f.filename), len(data)

    def doc_title(v, file_name):
        t = re.sub(r"\s+", " ", (v or "").strip())
        if not t: raise ValueError("Give the document a name, so it can be found later in Office → Files")
        if len(t) > 120: raise ValueError("A document name can be at most 120 characters")
        return t

    def new_doc(f, title, thread_id=None, task_id=None):
        """Store the upload and its library record. Raises ValueError with a message for the person. The caller commits."""
        title = doc_title(title, f.filename if f else "")
        stored, shown, size = save_file(f)
        year = c.utc_stamp()[:4]
        no = f"DOC-{year}-{idcodes.next_number(db(), 'office_doc_' + year):04d}"
        did = db().execute("INSERT INTO office_docs(doc_no,title,file,file_name,size_bytes,thread_id,task_id,uploaded_by,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                           (no, title, stored, shown, size, thread_id, task_id, me(), now())).lastrowid
        audit("office_doc_add", "office_doc", did, f"{no} {title} ({shown})")
        return did, no, title, stored

    def doc_visible(d):
        if is_admin(): return True
        if d["thread_id"]:
            t = one("SELECT * FROM office_threads WHERE id=?", (d["thread_id"],))
            if t and is_member(t): return True
        if d["task_id"]:
            k = one("SELECT assigned_to,created_by FROM office_tasks WHERE id=?", (d["task_id"],))
            if k and me() in (k["assigned_to"], k["created_by"]): return True
        return False

    DQ = ("SELECT d.id,d.doc_no,d.title,d.file_name,d.size_bytes,d.thread_id,d.task_id,d.uploaded_by,d.created_at,d.renamed_at,d.deleted_at,"
          "u.full_name AS uploader,k.task_no,k.title AS task_title,th.kind AS thread_kind,th.title AS thread_title,"
          "(SELECT COUNT(*) FROM audit_log a WHERE a.entity='office_doc' AND a.entity_id=d.id AND a.action='office_doc_open') AS opens "
          "FROM office_docs d LEFT JOIN users u ON u.id=d.uploaded_by LEFT JOIN office_tasks k ON k.id=d.task_id LEFT JOIN office_threads th ON th.id=d.thread_id")

    def doc_shape(d):
        x = dict(d)
        x["where"] = (f"{d['task_no']} {d['task_title']}" if d["task_id"] and d["task_no"] else
                      ("Admins" if d["thread_kind"] == "admins" else d["thread_title"] if d["thread_kind"] == "group" else "Direct chat" if d["thread_kind"] else "Uploaded to Files"))
        x["can_rename"] = not d["deleted_at"] and (d["uploaded_by"] == me() or sup())
        x["can_delete"] = not d["deleted_at"] and sup()
        x["ext"] = os.path.splitext(d["file_name"] or "")[1].lower()
        return x

    def doc_brief(did):
        if not did: return None
        d = one("SELECT id,doc_no,title,file_name,size_bytes,deleted_at FROM office_docs WHERE id=?", (did,))
        return dict(d) if d else None

    # ---------------- summary (badge) ----------------
    def unread_total(uid, admin):
        n = 0
        for t in my_threads(uid, admin, include_all=False):
            n += t["unread"]
        return n

    def my_threads(uid, admin, include_all):
        if admin: admins_thread()
        ts = rows("SELECT * FROM office_threads ORDER BY COALESCE(last_message_at, created_at) DESC")
        mine = {r["thread_id"] for r in rows("SELECT thread_id FROM office_members WHERE user_id=? AND removed_at IS NULL", (uid,))}
        rd = {r["thread_id"]: r for r in rows("SELECT * FROM office_reads WHERE user_id=?", (uid,))}
        out = []
        for t in ts:
            member = (t["kind"] == "admins" and admin) or t["id"] in mine
            if not member and not include_all: continue
            r = rd.get(t["id"])
            last = r["last_read_id"] if r else 0
            unread = one("SELECT COUNT(*) AS n FROM office_messages WHERE thread_id=? AND id>? AND deleted_at IS NULL AND (user_id IS NULL OR user_id<>?)",
                         (t["id"], last, uid))["n"] if member else 0
            out.append({**dict(t), "member": member, "unread": unread, "muted": bool(r and r["muted"])})
        return out

    @app.get("/api/office/summary")
    @OFF
    def of_summary():
        uid, admin = me(), is_admin()
        open_mine = one(f"SELECT COUNT(*) AS n FROM office_tasks WHERE assigned_to=? AND status IN ('open','in_progress','returned')", (uid,))["n"]
        waiting = one("SELECT COUNT(*) AS n FROM office_tasks WHERE status='submitted'")["n"] if sup() else 0
        unread = unread_total(uid, admin)
        notes_due = one("SELECT COUNT(*) AS n FROM office_notes WHERE deleted_at IS NULL AND status='open' AND remind=1 AND due_date IS NOT NULL AND due_date<=? "
                        "AND (shared=1 OR created_by=?)", (today(), uid))["n"] if admin else 0   # v0.8.76
        updates_new = c.office_updates_summary(uid) if admin and c.has_perm(g.user, "office") else 0   # v0.8.78
        return jsonify(unread_messages=unread, my_open_tasks=open_mine, approvals_waiting=waiting, notes_due=notes_due, updates_new=updates_new,
                       badge=unread + open_mine + waiting + notes_due + updates_new, is_super=sup(),
                       can_urgent=can_urgent())

    @app.get("/api/office/people")
    @OFF
    def of_people():
        admins = [{"id": u["id"], "full_name": u["full_name"], "role": "admin", "is_super": u["id"] in super_list()} for u in office_admins()]
        if not is_admin(): return jsonify(people=admins)
        teachers = [{"id": u["id"], "full_name": u["full_name"], "role": "teacher", "is_super": False}
                    for u in rows("SELECT id,full_name FROM users WHERE role='teacher' AND is_active=1 ORDER BY full_name")]
        return jsonify(people=admins + teachers)

    # ---------------- conversations ----------------
    @app.get("/api/office/threads")
    @OFF
    def of_threads():
        uid, admin = me(), is_admin()
        include_all = request.args.get("all") == "1" and sup()
        ts = my_threads(uid, admin, include_all)
        out = []
        for t in ts:
            if t["archived_at"] and request.args.get("archived") != "1" and not t["unread"]: continue
            last = one("SELECT m.body,m.kind,m.doc_id,m.deleted_at,m.user_id,u.full_name FROM office_messages m LEFT JOIN users u ON u.id=m.user_id WHERE m.thread_id=? ORDER BY m.id DESC LIMIT 1", (t["id"],))
            preview = ""
            if last:
                if last["deleted_at"]: preview = "Message removed"
                else:
                    d = doc_brief(last["doc_id"])
                    preview = (last["body"] or "") or (f"📎 {d['doc_no']} {d['title']}" if d else "")
                    if last["kind"] != "system" and last["user_id"] == uid: preview = f"You: {preview}"
                    elif last["kind"] != "system" and last["full_name"] and t["kind"] != "direct": preview = f"{last['full_name'].split(' ')[0]}: {preview}"
            names = ["All admins"] if t["kind"] == "admins" else [r["full_name"] for r in rows(
                "SELECT u.full_name FROM office_members m JOIN users u ON u.id=m.user_id WHERE m.thread_id=? AND m.removed_at IS NULL ORDER BY u.full_name", (t["id"],))]
            other = None
            if t["kind"] == "direct":
                o = one("SELECT u.role FROM office_members m JOIN users u ON u.id=m.user_id WHERE m.thread_id=? AND m.user_id<>? LIMIT 1", (t["id"], uid))
                other = o["role"] if o else None
            out.append({"id": t["id"], "kind": t["kind"], "name": thread_name(t), "members": names, "other_role": other, "unread": t["unread"], "muted": t["muted"],
                        "member": t["member"], "archived": bool(t["archived_at"]), "last_at": t["last_message_at"] or t["created_at"], "preview": preview[:120]})
        return jsonify(threads=out, can_create=admin, is_super=sup())

    @app.post("/api/office/threads")
    @OFF
    def of_thread_add():
        d = request.get_json(silent=True) or {}
        kind = d.get("kind") or "group"
        ids = []
        for x in d.get("member_ids") or []:
            try: ids.append(int(x))
            except (TypeError, ValueError): return err("Choose people from the list")
        ids = [i for i in dict.fromkeys(ids) if i != me()]
        for i in ids:
            if not reachable(i): return err("One of the people chosen cannot use the Office (inactive, or an admin without the Office area)", 409)
        if kind == "direct":
            if len(ids) != 1: return err("Choose one person for a direct chat")
            other = person(ids[0])
            if not is_admin() and other["role"] != "admin": return err("Teachers can start a direct chat with an admin only", 403)
            ex = one("SELECT t.id FROM office_threads t WHERE t.kind='direct' AND "
                     "(SELECT COUNT(*) FROM office_members m WHERE m.thread_id=t.id AND m.removed_at IS NULL AND m.user_id IN (?,?))=2 AND "
                     "(SELECT COUNT(*) FROM office_members m WHERE m.thread_id=t.id AND m.removed_at IS NULL)=2", (me(), ids[0]))
            if ex: return jsonify(id=ex["id"], existing=True)
            tid = db().execute("INSERT INTO office_threads(kind,created_by,created_at,last_message_at) VALUES('direct',?,?,?)", (me(), now(), now())).lastrowid
            for u in (me(), ids[0]): db().execute("INSERT INTO office_members(thread_id,user_id,added_by,added_at) VALUES(?,?,?,?)", (tid, u, me(), now()))
            audit("office_chat_start", "office_thread", tid, f"direct with {other['full_name']}")
            db().commit()
            return jsonify(id=tid), 201
        if kind != "group": return err("Unknown kind of conversation")
        if not is_admin(): return err("Only admins can make group chats", 403)
        title = re.sub(r"\s+", " ", (d.get("title") or "").strip())
        if not title: return err("Give the group a name")
        if len(title) > 80: return err("A group name can be at most 80 characters")
        if not ids: return err("Choose at least one person to add")
        tid = db().execute("INSERT INTO office_threads(kind,title,created_by,created_at,last_message_at) VALUES('group',?,?,?,?)", (title, me(), now(), now())).lastrowid
        for u in [me()] + ids: db().execute("INSERT INTO office_members(thread_id,user_id,added_by,added_at) VALUES(?,?,?,?)", (tid, u, me(), now()))
        names = [person(i)["full_name"] for i in ids]
        system_msg(tid, f"{g.user['full_name']} made the group \"{title}\" with {', '.join(names)}")
        audit("office_group_create", "office_thread", tid, f"{title}: {', '.join(names)}")
        c.notify(ids, "office", f"{g.user['full_name']} added you to \"{title}\"", "A new conversation in the Office.", f"office:c{tid}")
        db().commit()
        return jsonify(id=tid), 201

    @app.patch("/api/office/threads/<int:tid>")
    @ADM
    def of_thread_edit(tid):
        t = thread_or_404(tid)
        if not t: return err("Conversation not found", 404)
        if not can_manage(t): return err("Only an admin in this group can change it", 403)
        d = request.get_json(silent=True) or {}
        if "title" in d:
            title = re.sub(r"\s+", " ", (d.get("title") or "").strip())
            if not title or len(title) > 80: return err("Give the group a name (at most 80 characters)")
            if title != t["title"]:
                db().execute("UPDATE office_threads SET title=? WHERE id=?", (title, tid))
                system_msg(tid, f"{g.user['full_name']} renamed the group to \"{title}\"")
                audit("office_group_rename", "office_thread", tid, None, old=t["title"], new=title)
        if "archived" in d:
            on = d["archived"] in (True, 1, "1", "true")
            if on != bool(t["archived_at"]):
                db().execute("UPDATE office_threads SET archived_at=? WHERE id=?", (now() if on else None, tid))
                system_msg(tid, f"{g.user['full_name']} {'closed' if on else 'reopened'} this group")
                audit("office_group_archive" if on else "office_group_unarchive", "office_thread", tid, t["title"])
        db().commit()
        return jsonify(ok=True)

    @app.post("/api/office/threads/<int:tid>/members")
    @ADM
    def of_member_add(tid):
        t = thread_or_404(tid)
        if not t: return err("Conversation not found", 404)
        if not can_manage(t): return err("People can be added to group chats only, by an admin in the group", 403)
        added = []
        for x in (request.get_json(silent=True) or {}).get("user_ids") or []:
            try: uid = int(x)
            except (TypeError, ValueError): return err("Choose people from the list")
            u = reachable(uid)
            if not u: return err("One of the people chosen cannot use the Office", 409)
            m = one("SELECT * FROM office_members WHERE thread_id=? AND user_id=?", (tid, uid))
            if m and not m["removed_at"]: continue
            if m: db().execute("UPDATE office_members SET removed_at=NULL, added_by=?, added_at=? WHERE id=?", (me(), now(), m["id"]))
            else: db().execute("INSERT INTO office_members(thread_id,user_id,added_by,added_at) VALUES(?,?,?,?)", (tid, uid, me(), now()))
            added.append(u)
        if not added: return jsonify(ok=True, added=0)
        names = ", ".join(u["full_name"] for u in added)
        system_msg(tid, f"{g.user['full_name']} added {names}")
        audit("office_member_add", "office_thread", tid, f"{t['title']}: {names}")
        c.notify([u["id"] for u in added], "office", f"{g.user['full_name']} added you to \"{t['title']}\"", "Open the Office to read the conversation.", f"office:c{tid}")
        db().commit()
        return jsonify(ok=True, added=len(added))

    @app.delete("/api/office/threads/<int:tid>/members/<int:uid>")
    @OFF
    def of_member_remove(tid, uid):
        t = thread_or_404(tid)
        if not t: return err("Conversation not found", 404)
        if t["kind"] != "group": return err("Only group chats have members to remove", 409)
        if uid != me() and not can_manage(t): return err("Only an admin in this group can remove people", 403)
        m = one("SELECT * FROM office_members WHERE thread_id=? AND user_id=? AND removed_at IS NULL", (tid, uid))
        if not m: return err("This person is not in the group", 404)
        db().execute("UPDATE office_members SET removed_at=? WHERE id=?", (now(), m["id"]))
        who = person(uid)["full_name"]
        system_msg(tid, f"{who} left the group" if uid == me() else f"{g.user['full_name']} removed {who}")
        audit("office_member_remove", "office_thread", tid, f"{t['title']}: {who}")
        db().commit()
        return jsonify(ok=True)

    @app.post("/api/office/threads/<int:tid>/mute")
    @OFF
    def of_mute(tid):
        t = thread_or_404(tid)
        if not t or not is_member(t): return err("Conversation not found", 404)
        set_read(tid, me(), muted=(request.get_json(silent=True) or {}).get("muted") in (True, 1, "1", "true"))
        db().commit()
        return jsonify(ok=True)

    # ---------------- messages ----------------
    MQ = ("SELECT m.id,m.thread_id,m.user_id,m.kind,m.body,m.doc_id,m.task_id,m.urgent,m.reply_to,m.edited_at,m.deleted_at,m.created_at,u.full_name AS author,u.role AS author_role,"
          "r.body AS reply_body,r.deleted_at AS reply_deleted,ru.full_name AS reply_author,k.task_no,k.title AS task_title,k.status AS task_status "
          "FROM office_messages m LEFT JOIN users u ON u.id=m.user_id LEFT JOIN office_messages r ON r.id=m.reply_to LEFT JOIN users ru ON ru.id=r.user_id "
          "LEFT JOIN office_tasks k ON k.id=m.task_id")

    def msg_shape(m, supers):
        x = dict(m)
        x["mine"] = m["user_id"] == me() and m["kind"] == "text"
        x["urgent"] = bool(m["urgent"])
        x["can_edit"] = x["mine"] and not m["deleted_at"]
        x["can_delete"] = m["kind"] == "text" and not m["deleted_at"] and (x["mine"] or sup())
        x["author_super"] = m["user_id"] in supers
        x["doc"] = doc_brief(m["doc_id"]) if not m["deleted_at"] else None
        x["reply_body"] = None if m["reply_deleted"] else (m["reply_body"] or "")[:140] if m["reply_to"] else None
        x.pop("reply_deleted", None)
        if m["deleted_at"]: x["body"] = None
        return x

    @app.get("/api/office/threads/<int:tid>/messages")
    @OFF
    def of_messages(tid):
        t = thread_or_404(tid)
        if not t: return err("Conversation not found", 404)
        before, after = request.args.get("before", type=int), request.args.get("after", type=int)
        if after is not None: ms = rows(MQ + " WHERE m.thread_id=? AND m.id>? ORDER BY m.id LIMIT 300", (tid, after))
        elif before: ms = list(reversed(rows(MQ + " WHERE m.thread_id=? AND m.id<? ORDER BY m.id DESC LIMIT ?", (tid, before, PAGE))))
        else: ms = list(reversed(rows(MQ + " WHERE m.thread_id=? ORDER BY m.id DESC LIMIT ?", (tid, PAGE))))
        oldest = ms[0]["id"] if ms else None
        more = bool(oldest and one("SELECT 1 AS x FROM office_messages WHERE thread_id=? AND id<? LIMIT 1", (tid, oldest)))
        sig = one("SELECT COUNT(*) AS n, MAX(id) AS last, MAX(COALESCE(edited_at,'')) AS e, MAX(COALESCE(deleted_at,'')) AS d, "
                  "(SELECT COALESCE(SUM(last_read_id),0) FROM office_reads r WHERE r.thread_id=?) AS r FROM office_messages WHERE thread_id=?", (tid, tid))
        member = is_member(t)
        mine = reads(tid, me())
        my_last_read = mine["last_read_id"] if mine else 0   # v0.8.71: where the "unread messages" line goes, before this visit marks them read
        others = [u for u in member_ids(t) if u != me()]
        if others:   # v0.8.71: ✓✓ ticks: the newest message every other member has read
            rmap = {r["user_id"]: r["last_read_id"] for r in rows(f"SELECT user_id,last_read_id FROM office_reads WHERE thread_id=? AND user_id IN ({','.join('?' * len(others))})", (tid, *others))}
            seen_upto = min(rmap.get(u, 0) for u in others)
        else: seen_upto = 0
        if member and sig["last"] and request.args.get("peek") != "1":
            set_read(tid, me(), last_id=sig["last"]); db().commit()
        supers = set(super_list())
        mem = ([{"id": u["id"], "full_name": u["full_name"], "role": "admin"} for u in office_admins()] if t["kind"] == "admins" else
               [dict(r) for r in rows("SELECT u.id,u.full_name,u.role FROM office_members m JOIN users u ON u.id=m.user_id WHERE m.thread_id=? AND m.removed_at IS NULL ORDER BY u.role, u.full_name", (tid,))])
        r = reads(tid, me())
        return jsonify(thread={"id": tid, "kind": t["kind"], "name": thread_name(t), "archived": bool(t["archived_at"]), "member": member,
                               "can_post": can_post(t), "can_manage": can_manage(t), "muted": bool(r and r["muted"]), "members": mem},
                       messages=[msg_shape(m, supers) for m in ms], more=more, my_last_read=my_last_read, seen_upto=seen_upto, me=me(),
                       signature="|".join(str(sig[k] or "") for k in ("n", "last", "e", "d", "r")))

    @app.post("/api/office/threads/<int:tid>/messages")
    @OFF
    def of_post(tid):
        t = thread_or_404(tid)
        if not t: return err("Conversation not found", 404)
        if not can_post(t): return err("This conversation is closed" if t["archived_at"] else "Only members can write here", 403)
        d = body_in()
        text = (d.get("body") or "").strip()
        f = request.files.get("file")
        if not text and not (f and f.filename): return err("Write a message or attach a document")
        if len(text) > MAX_BODY: return err(f"A message can be at most {MAX_BODY} characters")
        reply = None
        if d.get("reply_to"):
            try: reply = int(d["reply_to"])
            except (TypeError, ValueError): return err("Reply not found", 404)
            if not one("SELECT id FROM office_messages WHERE id=? AND thread_id=? AND deleted_at IS NULL", (reply, tid)): return err("The message you replied to was removed", 404)
        urgent = is_urgent(d)
        if urgent and not can_urgent(): return err("Only the superadmin and the people they allow can send urgent alerts", 403)
        did = no = title = None
        if f and f.filename:
            try: did, no, title, _ = new_doc(f, d.get("doc_title"), thread_id=tid)
            except ValueError as x: return err(str(x))
        mid = db().execute("INSERT INTO office_messages(thread_id,user_id,kind,body,doc_id,reply_to,urgent,created_at) VALUES(?,?,'text',?,?,?,?,?)",
                           (tid, me(), text or None, did, reply, 1 if urgent else 0, now())).lastrowid
        db().execute("UPDATE office_threads SET last_message_at=? WHERE id=?", (now(), tid))
        set_read(tid, me(), last_id=mid)
        muted = {r["user_id"] for r in rows("SELECT user_id FROM office_reads WHERE thread_id=? AND muted=1", (tid,))}
        to = [u for u in member_ids(t) if u != me() and u not in muted]
        head = g.user["full_name"] + ("" if t["kind"] == "direct" else " · " + thread_name(t))
        line = text or ""
        if did: line = (line + "\n" if line else "") + f"📎 {no} {title}"
        if urgent:   # everyone in the conversation, muted or not; kept in the bell too
            c.notify([u for u in member_ids(t) if u != me()], "office", "URGENT · " + head, line[:300], f"office:c{tid}", urgent=True)
            audit("office_urgent_message", "office_thread", tid, f"{thread_name(t)}: {line[:200]}")
        elif getattr(c, "push_now", None): c.push_now(to, head, line[:200], f"office:c{tid}", f"office-c{tid}")
        db().commit()
        return jsonify(id=mid, doc_id=did, doc_no=no, urgent=urgent), 201

    @app.patch("/api/office/messages/<int:mid>")
    @OFF
    def of_msg_edit(mid):
        m = one("SELECT * FROM office_messages WHERE id=?", (mid,))
        if not m or m["deleted_at"] or m["kind"] != "text": return err("Message not found", 404)
        if m["user_id"] != me(): return err("You can only edit your own messages", 403)
        text = ((request.get_json(silent=True) or {}).get("body") or "").strip()
        if not text and not m["doc_id"]: return err("A message cannot be empty. Delete it instead.")
        if len(text) > MAX_BODY: return err(f"A message can be at most {MAX_BODY} characters")
        if text == (m["body"] or ""): return jsonify(ok=True, changed=False)
        db().execute("UPDATE office_messages SET body=?, edited_at=? WHERE id=?", (text or None, now(), mid))
        audit("office_message_edit", "office_message", mid, None, old=(m["body"] or "")[:300], new=text[:300])
        db().commit()
        return jsonify(ok=True, changed=True)

    @app.delete("/api/office/messages/<int:mid>")
    @OFF
    def of_msg_delete(mid):
        m = one("SELECT * FROM office_messages WHERE id=?", (mid,))
        if not m or m["deleted_at"] or m["kind"] != "text": return err("Message not found", 404)
        t = thread_or_404(m["thread_id"])
        if not t: return err("Message not found", 404)
        own = m["user_id"] == me()
        if not own and not sup(): return err("Only the superadmin can remove other people's messages", 403)
        db().execute("UPDATE office_messages SET body=NULL, deleted_at=?, deleted_by=? WHERE id=?", (now(), me(), mid))
        author = person(m["user_id"])
        audit("office_message_remove", "office_message", mid, f"by {author['full_name'] if author else m['user_id']}: {(m['body'] or '')[:250]}")
        db().commit()   # a document sent with it stays in Office -> Files
        return jsonify(ok=True)

    # ---------------- documents library ----------------
    @app.get("/api/office/docs")
    @OFF
    def of_docs():
        a, w, args = request.args, [], []
        if not (sup() and a.get("deleted") == "1"): w.append("d.deleted_at IS NULL")
        q = (a.get("q") or "").strip()[:100].lower()
        if q:
            w.append("(LOWER(d.title) LIKE ? OR LOWER(d.doc_no) LIKE ? OR LOWER(d.file_name) LIKE ?)"); args += [f"%{q}%"] * 3
        for key, col in (("thread_id", "d.thread_id"), ("task_id", "d.task_id"), ("uploaded_by", "d.uploaded_by")):
            v = a.get(key, type=int)
            if v: w.append(f"{col}=?"); args.append(v)
        for key, op in (("from", ">="), ("to", "<=")):
            v = (a.get(key) or "").strip()
            if v:
                if not DATE.match(v): return err("Dates must be YYYY-MM-DD")
                w.append(f"substr(d.created_at,1,10){op}?"); args.append(v)
        if a.get("ext"):
            w.append("LOWER(d.file_name) LIKE ?"); args.append("%" + a["ext"].lower().strip(".")[:5])
        if not is_admin():
            w.append("(d.thread_id IN (SELECT thread_id FROM office_members WHERE user_id=? AND removed_at IS NULL) OR "
                     "d.task_id IN (SELECT id FROM office_tasks WHERE assigned_to=? OR created_by=?))"); args += [me()] * 3
        ds = rows(DQ + (" WHERE " + " AND ".join(w) if w else "") + " ORDER BY d.id DESC LIMIT 500", args)
        return jsonify(docs=[doc_shape(d) for d in ds], can_upload=is_admin(), is_super=sup())

    @app.post("/api/office/docs")
    @ADM
    def of_doc_upload():
        d, f = body_in(), request.files.get("file")
        if not (f and f.filename): return err("Choose a file")
        try: did, no, title, _ = new_doc(f, d.get("title"))
        except ValueError as x: return err(str(x))
        db().commit()
        return jsonify(id=did, doc_no=no), 201

    def doc_or_404(did):
        d = one(DQ + " WHERE d.id=?", (did,))
        if not d or not doc_visible(d): return None
        return d

    @app.get("/api/office/docs/<int:did>")
    @OFF
    def of_doc(did):
        d = doc_or_404(did)
        if not d: return err("Document not found", 404)
        opens = rows("SELECT a.at,a.detail,u.full_name FROM audit_log a LEFT JOIN users u ON u.id=a.user_id WHERE a.entity='office_doc' AND a.entity_id=? "
                     "AND a.action IN ('office_doc_open','office_doc_rename','office_doc_delete','office_doc_add') ORDER BY a.id DESC LIMIT 200", (did,)) if is_admin() else []
        return jsonify(doc=doc_shape(d), history=[dict(o) for o in opens])

    @app.get("/api/office/docs/<int:did>/file")
    @OFF
    def of_doc_file(did):
        d = one("SELECT * FROM office_docs WHERE id=?", (did,))
        if not d or not doc_visible(d) or d["deleted_at"] or not d["file"]: return err("Document not found", 404)
        dl = request.args.get("download") == "1"
        audit("office_doc_open", "office_doc", did, f"{'downloaded' if dl else 'viewed'} {d['doc_no']}")
        db().commit()
        ext = os.path.splitext(d["file_name"] or "")[1].lower()
        shown = common.shown_name(f"{d['doc_no']} {d['title']}")[:110] + ext
        resp = store.send("learning", d["file"], shown, as_attachment=dl)
        return common.file_headers(resp, shown, attachment=dl)

    @app.patch("/api/office/docs/<int:did>")
    @OFF
    def of_doc_rename(did):
        d = doc_or_404(did)
        if not d or d["deleted_at"]: return err("Document not found", 404)
        if d["uploaded_by"] != me() and not sup(): return err("Only the person who sent it or the superadmin can rename a document", 403)
        try: title = doc_title((request.get_json(silent=True) or {}).get("title"), d["file_name"])
        except ValueError as x: return err(str(x))
        if title == d["title"]: return jsonify(ok=True, changed=False)
        db().execute("UPDATE office_docs SET title=?, renamed_at=? WHERE id=?", (title, now(), did))
        audit("office_doc_rename", "office_doc", did, d["doc_no"], old=d["title"], new=title)
        db().commit()
        return jsonify(ok=True, changed=True)

    @app.delete("/api/office/docs/<int:did>")
    @ADM
    def of_doc_delete(did):
        if not sup(): return err("Only the superadmin can delete office documents", 403)
        d = one("SELECT * FROM office_docs WHERE id=?", (did,))
        if not d or d["deleted_at"]: return err("Document not found", 404)
        db().execute("UPDATE office_docs SET file=NULL, deleted_at=?, deleted_by=? WHERE id=?", (now(), me(), did))
        audit("office_doc_delete", "office_doc", did, f"{d['doc_no']} {d['title']} ({d['file_name']})")
        db().commit()
        if d["file"]: store.delete("learning", d["file"])
        return jsonify(ok=True)

    # ---------------- tasks ----------------
    TQ = ("SELECT k.*,a.full_name AS assignee,a.role AS assignee_role,cb.full_name AS creator,db_.full_name AS decider,"
          "(SELECT COUNT(*) FROM office_docs d WHERE d.task_id=k.id AND d.deleted_at IS NULL) AS docs,"
          "(SELECT COUNT(*) FROM office_task_events e WHERE e.task_id=k.id AND e.kind='comment') AS comments "
          "FROM office_tasks k LEFT JOIN users a ON a.id=k.assigned_to LEFT JOIN users cb ON cb.id=k.created_by LEFT JOIN users db_ ON db_.id=k.decided_by")

    def today():
        return (dt.datetime.strptime(now(), "%Y-%m-%d %H:%M:%S").replace(tzinfo=dt.timezone.utc) + dt.timedelta(hours=5)).strftime("%Y-%m-%d")

    def task_visible(k):
        return is_admin() or k["assigned_to"] == me() or k["created_by"] == me()

    def task_shape(k):
        x = dict(k)
        mine, creator, s = k["assigned_to"] == me(), k["created_by"] == me(), k["status"]
        closed = s in CLOSED
        x["overdue"] = bool(k["due_date"] and not closed and s != "submitted" and k["due_date"] < today())
        x["needs_approval"] = bool(k["needs_approval"])
        x["can_start"] = mine and s in ("open", "returned")
        x["can_submit"] = mine and k["needs_approval"] and s in ("open", "in_progress", "returned")
        x["can_done"] = mine and not k["needs_approval"] and s in ("open", "in_progress", "returned")
        x["can_decide"] = sup() and s == "submitted"
        x["can_edit"] = not closed and (creator or sup()) and is_admin()
        x["can_cancel"] = not closed and (creator or sup()) and is_admin()
        x["can_reopen"] = closed and (creator or sup()) and is_admin()
        return x

    def event(tid, kind, note=None, doc_id=None):
        db().execute("INSERT INTO office_task_events(task_id,user_id,kind,note,doc_id,at) VALUES(?,?,?,?,?,?)", (tid, me(), kind, (note or None) and str(note)[:MAX_BODY], doc_id, now()))
        db().execute("UPDATE office_tasks SET updated_at=? WHERE id=?", (now(), tid))

    def tell(uids, title, body, tid, urgent=False):
        c.notify([u for u in uids if u and u != me()], "office", ("URGENT · " if urgent else "") + title, body, f"office:t{tid}", urgent=urgent)

    def task_or_404(tid):
        k = one(TQ + " WHERE k.id=?", (tid,))
        if not k or not task_visible(k): return None
        return k

    def fields(d, creating, k=None):
        out = {}
        if creating or "title" in d:
            v = re.sub(r"\s+", " ", (d.get("title") or "").strip())
            if not v: return None, "Give the task a title"
            if len(v) > 160: return None, "A title can be at most 160 characters"
            out["title"] = v
        if creating or "description" in d: out["description"] = (d.get("description") or "").strip()[:MAX_BODY] or None
        if creating or "priority" in d:
            v = d.get("priority") or "normal"
            if v not in PRIORITIES: return None, "Priority must be low, normal, high or urgent"
            out["priority"] = v
        if creating or "due_date" in d:
            v = (d.get("due_date") or "").strip() or None
            if v and not DATE.match(v): return None, "The due date must be YYYY-MM-DD"
            out["due_date"] = v
        if creating or "needs_approval" in d:
            out["needs_approval"] = 0 if d.get("needs_approval") in (False, 0, "0", "false") else 1
        if (creating and (d.get("kind") or "task") == "task") or "assigned_to" in d:
            try: uid = int(d.get("assigned_to"))
            except (TypeError, ValueError): return None, "Choose who will do it"
            if not reachable(uid): return None, "This person cannot be given tasks (inactive, or an admin without the Office area)"
            out["assigned_to"] = uid
        return out, None

    @app.get("/api/office/tasks")
    @OFF
    def of_tasks():
        a = request.args
        view = a.get("view") or ("all" if is_admin() else "mine")
        w, args = [], []
        if not is_admin(): view = "mine"
        if view == "mine": w.append("k.assigned_to=?"); args.append(me())
        elif view == "created": w.append("k.created_by=?"); args.append(me())
        elif view == "approvals": w.append("k.status='submitted'")
        elif view != "all": return err("Unknown view")
        st = a.get("status") or ""
        if st == "active": w.append("k.status IN ('open','in_progress','returned','submitted')")
        elif st == "closed": w.append("k.status IN ('approved','done','cancelled','rejected')")
        elif st:
            if st not in ("open", "in_progress", "submitted", "approved", "returned", "done", "cancelled", "rejected"): return err("Unknown status")
            w.append("k.status=?"); args.append(st)
        who = a.get("assigned_to", type=int)
        if who: w.append("k.assigned_to=?"); args.append(who)
        q = (a.get("q") or "").strip()[:100].lower()
        if q: w.append("(LOWER(k.title) LIKE ? OR LOWER(k.task_no) LIKE ? OR LOWER(COALESCE(k.description,'')) LIKE ?)"); args += [f"%{q}%"] * 3
        ks = rows(TQ + (" WHERE " + " AND ".join(w) if w else "") +
                  " ORDER BY CASE k.status WHEN 'submitted' THEN 0 WHEN 'returned' THEN 1 WHEN 'in_progress' THEN 2 WHEN 'open' THEN 3 ELSE 4 END, "
                  "CASE k.priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'normal' THEN 2 ELSE 3 END, COALESCE(k.due_date,'9999'), k.id DESC LIMIT 500", args)
        counts = {}
        if is_admin():
            for r in rows("SELECT status, COUNT(*) AS n FROM office_tasks GROUP BY status"): counts[r["status"]] = r["n"]
        return jsonify(tasks=[task_shape(k) for k in ks], counts=counts, is_super=sup(), can_create=is_admin(), view=view)

    @app.post("/api/office/tasks")
    @ADM
    def of_task_add():
        d = request.get_json(silent=True) or {}
        kind = d.get("kind") or "task"
        if kind not in ("task", "request"): return err("Unknown kind")
        v, m = fields(d, True)
        if m: return err(m)
        if kind == "request": v["assigned_to"], v["needs_approval"] = None, 1
        urgent = is_urgent(d)
        if urgent and not can_urgent(): return err("Only the superadmin and the people they allow can send urgent alerts", 403)
        thread = None
        if d.get("thread_id"):
            thread = thread_or_404(int(d["thread_id"])) if str(d["thread_id"]).isdigit() else None
            if not thread or not can_post(thread): return err("Conversation not found", 404)
        no = f"TSK-{idcodes.next_number(db(), 'office_task'):04d}"
        status = "submitted" if kind == "request" else "open"
        tid = db().execute("INSERT INTO office_tasks(task_no,kind,title,description,assigned_to,created_by,priority,due_date,needs_approval,urgent,status,thread_id,submitted_at,created_at,updated_at) "
                           "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                           (no, kind, v["title"], v["description"], v["assigned_to"], me(), v["priority"], v["due_date"], v["needs_approval"], 1 if urgent else 0, status,
                            thread["id"] if thread else None, now() if kind == "request" else None, now(), now())).lastrowid
        if urgent: audit("office_urgent_task", "office_task", tid, f"{no} {v['title']}")
        event(tid, "created", v["description"])
        if kind == "request":
            audit("office_request_create", "office_task", tid, f"{no} {v['title']}")
            tell(super_list(), f"Approval needed: {v['title']}", f"{no} from {g.user['full_name']}", tid, urgent)
        else:
            who = person(v["assigned_to"])["full_name"]
            audit("office_task_create", "office_task", tid, f"{no} {v['title']} -> {who}" + (f", due {v['due_date']}" if v["due_date"] else ""))
            tell([v["assigned_to"]], f"New task from {g.user['full_name']}: {v['title']}",
                 f"{no}" + (f" · due {v['due_date']}" if v["due_date"] else "") + (f" · {v['priority']}" if v["priority"] in ("high", "urgent") else ""), tid, urgent)
        if thread: system_msg(thread["id"], f"{g.user['full_name']} created {'approval request' if kind == 'request' else 'task'} {no}: {v['title']}", task_id=tid)
        db().commit()
        return jsonify(id=tid, task_no=no), 201

    @app.get("/api/office/tasks/<int:tid>")
    @OFF
    def of_task(tid):
        k = task_or_404(tid)
        if not k: return err("Task not found", 404)
        ev = rows("SELECT e.id,e.kind,e.note,e.doc_id,e.at,u.full_name AS who FROM office_task_events e LEFT JOIN users u ON u.id=e.user_id WHERE e.task_id=? ORDER BY e.id", (tid,))
        return jsonify(task=task_shape(k), events=[{**dict(e), "doc": doc_brief(e["doc_id"])} for e in ev])

    @app.patch("/api/office/tasks/<int:tid>")
    @ADM
    def of_task_edit(tid):
        k = task_or_404(tid)
        if not k: return err("Task not found", 404)
        if not task_shape(k)["can_edit"]: return err("Only the person who made the task or the superadmin can change it, and only while it is open", 403)
        d = request.get_json(silent=True) or {}
        if k["kind"] == "request": d.pop("assigned_to", None)
        v, m = fields(d, False, k)
        if m: return err(m)
        ch = {f: v[f] for f in v if str(v[f]) != str(k[f])}
        if not ch: return jsonify(ok=True, changed=False)
        db().execute(f"UPDATE office_tasks SET {','.join(f + '=?' for f in ch)} WHERE id=?", (*ch.values(), tid))
        note = "; ".join(f"{f.replace('_', ' ')}: {k[f] or '-'} → {ch[f] or '-'}" for f in ch if f != "assigned_to")
        if "assigned_to" in ch:
            new = person(ch["assigned_to"])["full_name"]
            event(tid, "assigned", f"Given to {new}")
            tell([ch["assigned_to"]], f"Task given to you: {v.get('title', k['title'])}", f"{k['task_no']} from {g.user['full_name']}", tid)
            note = (note + "; " if note else "") + f"assigned: {k['assignee'] or '-'} → {new}"
        elif note: event(tid, "edited", note)
        if note and "assigned_to" in ch and len(ch) > 1: event(tid, "edited", note)
        audit("office_task_edit", "office_task", tid, f"{k['task_no']}: {note}"[:300])
        db().commit()
        return jsonify(ok=True, changed=True)

    @app.post("/api/office/tasks/<int:tid>/status")
    @OFF
    def of_task_status(tid):
        k = task_or_404(tid)
        if not k: return err("Task not found", 404)
        d = request.get_json(silent=True) or {}
        to, note = d.get("status"), (d.get("note") or "").strip()[:MAX_BODY]
        x = task_shape(k)
        rule = {"in_progress": "can_start", "submitted": "can_submit", "done": "can_done", "cancelled": "can_cancel", "open": "can_reopen"}.get(to)
        if not rule: return err("Unknown step")
        if not x[rule]: return err("You cannot do this step on this task now", 403)
        if to == "cancelled" and not note: return err("Say why the task is cancelled")
        sets = {"status": to}
        if to == "submitted": sets["submitted_at"] = now()
        if to == "open": sets.update(decided_by=None, decided_at=None, decision_note=None, submitted_at=None)
        db().execute(f"UPDATE office_tasks SET {','.join(f + '=?' for f in sets)} WHERE id=?", (*sets.values(), tid))
        label = {"in_progress": "started", "submitted": "sent for approval", "done": "marked done", "cancelled": "cancelled", "open": "reopened"}[to]
        event(tid, {"submitted": "submitted", "cancelled": "cancelled"}.get(to, "status"), (label.capitalize() + (f": {note}" if note else "")))
        audit("office_task_" + {"in_progress": "start", "submitted": "submit", "done": "done", "cancelled": "cancel", "open": "reopen"}[to], "office_task", tid,
              f"{k['task_no']} {k['title']}" + (f" ({note[:150]})" if note else ""), old=k["status"], new=to)
        if to == "submitted": tell(super_list(), f"Waiting for your approval: {k['title']}", f"{k['task_no']} · {g.user['full_name']} finished it" + (f": {note[:150]}" if note else ""), tid)
        elif to in ("done", "in_progress"): tell([k["created_by"]], f"{g.user['full_name']} {label} {k['task_no']}", k["title"], tid)
        else: tell([k["assigned_to"], k["created_by"]], f"{k['task_no']} {label} by {g.user['full_name']}", k["title"] + (f" · {note[:150]}" if note else ""), tid)
        if k["thread_id"] and to in ("submitted", "done", "cancelled"):
            t = one("SELECT * FROM office_threads WHERE id=?", (k["thread_id"],))
            if t: system_msg(t["id"], f"{k['task_no']} {label} by {g.user['full_name']}", task_id=tid)
        db().commit()
        return jsonify(ok=True)

    @app.post("/api/office/tasks/<int:tid>/decide")
    @ADM
    def of_task_decide(tid):
        if not sup(): return err("Only the superadmin approves tasks", 403)
        k = task_or_404(tid)
        if not k: return err("Task not found", 404)
        if k["status"] != "submitted": return err("This is not waiting for approval", 409)
        d = request.get_json(silent=True) or {}
        dec, note = d.get("decision"), (d.get("note") or "").strip()[:MAX_BODY]
        if dec not in ("approve", "return", "reject"): return err("Choose approve, send back or decline")
        if dec == "return" and k["kind"] == "request": return err("An approval request is approved or declined")
        if dec in ("return", "reject") and not note: return err("Write a note saying why")
        to = {"approve": "approved", "return": "returned", "reject": "rejected"}[dec]
        db().execute("UPDATE office_tasks SET status=?, decided_by=?, decided_at=?, decision_note=? WHERE id=?", (to, me(), now(), note or None, tid))
        label = {"approved": "Approved", "returned": "Sent back", "rejected": "Declined"}[to]
        event(tid, to, label + (f": {note}" if note else ""))
        audit("office_task_" + to, "office_task", tid, f"{k['task_no']} {k['title']}" + (f" ({note[:150]})" if note else ""), old="submitted", new=to)
        tell([k["assigned_to"], k["created_by"]], f"{label}: {k['title']}", f"{k['task_no']} by {g.user['full_name']}" + (f" · {note[:150]}" if note else ""), tid)
        if k["thread_id"]:
            t = one("SELECT * FROM office_threads WHERE id=?", (k["thread_id"],))
            if t: system_msg(t["id"], f"{k['task_no']} {label.lower()} by {g.user['full_name']}", task_id=tid)
        db().commit()
        return jsonify(ok=True, status=to)

    @app.post("/api/office/tasks/<int:tid>/comments")
    @OFF
    def of_task_comment(tid):
        k = task_or_404(tid)
        if not k: return err("Task not found", 404)
        d = body_in()
        text, f = (d.get("body") or "").strip(), request.files.get("file")
        if not text and not (f and f.filename): return err("Write a comment or attach a document")
        if len(text) > MAX_BODY: return err(f"A comment can be at most {MAX_BODY} characters")
        did = no = title = None
        if f and f.filename:
            try: did, no, title, _ = new_doc(f, d.get("doc_title"), task_id=tid)
            except ValueError as x: return err(str(x))
        event(tid, "document" if did and not text else "comment", text or None, did)
        audit("office_task_comment", "office_task", tid, f"{k['task_no']}: {(text or '')[:200]}" + (f" [{no}]" if no else ""))
        who = [k["assigned_to"], k["created_by"]] + (super_list() if k["status"] == "submitted" or k["kind"] == "request" else [])
        tell(who, f"{g.user['full_name']} on {k['task_no']}", (text or f"📎 {no} {title}")[:200], tid)
        db().commit()
        return jsonify(ok=True, doc_id=did, doc_no=no), 201

    # ---------------- urgent alert senders (superadmin) ----------------
    @app.get("/api/office/urgent-senders")
    @ADM
    def of_urgent_list():
        if not sup(): return err("Only the superadmin decides who can send urgent alerts", 403)
        supers = set(super_list())
        ps = [dict(u) for u in rows("SELECT id,full_name,role,permissions,can_send_urgent FROM users WHERE role IN ('admin','teacher') AND is_active=1 ORDER BY role, full_name")
              if u["role"] == "teacher" or c.has_perm(u, "office")]
        return jsonify(people=[{"id": p["id"], "full_name": p["full_name"], "role": p["role"], "is_super": p["id"] in supers,
                                "allowed": p["id"] in supers or bool(p["can_send_urgent"])} for p in ps])

    @app.post("/api/office/urgent-senders")
    @ADM
    def of_urgent_set():
        if not sup(): return err("Only the superadmin decides who can send urgent alerts", 403)
        d = request.get_json(silent=True) or {}
        try: uid = int(d.get("user_id"))
        except (TypeError, ValueError): return err("Choose a person")
        u = reachable(uid)
        if not u: return err("This person cannot use the Office", 404)
        if uid in super_list(): return err("The superadmin can always send urgent alerts", 409)
        on = 1 if is_urgent({"urgent": d.get("allowed")}) else 0
        old = one("SELECT can_send_urgent FROM users WHERE id=?", (uid,))["can_send_urgent"]
        if int(old or 0) == on: return jsonify(ok=True, changed=False)
        db().execute("UPDATE users SET can_send_urgent=? WHERE id=?", (on, uid))
        audit("office_urgent_allow" if on else "office_urgent_disallow", "user", uid, u["full_name"], old=old, new=on)
        if on: c.notify([uid], "office", "You can now send urgent alerts", "In the Office, tick \"Urgent alert\" on a message or a task. Use it only when it cannot wait.", "office")
        db().commit()
        return jsonify(ok=True, changed=True)

    # ---------------- notes (admins) ----------------
    NOTE_COLORS = ("plain", "yellow", "green", "blue", "pink", "purple")
    NQ = ("SELECT n.*,cu.full_name AS writer,uu.full_name AS editor,du.full_name AS doner FROM office_notes n LEFT JOIN users cu ON cu.id=n.created_by "
          "LEFT JOIN users uu ON uu.id=n.updated_by LEFT JOIN users du ON du.id=n.done_by")

    def note_or_404(nid):
        n = one(NQ + " WHERE n.id=? AND n.deleted_at IS NULL", (nid,))
        if not n or not (n["shared"] or n["created_by"] == me()): return None
        return n

    def note_shape(n):
        x = dict(n)
        x["mine"] = n["created_by"] == me()
        x["shared"], x["pinned"], x["remind"] = bool(n["shared"]), bool(n["pinned"]), bool(n["remind"])
        x["overdue"] = bool(n["due_date"] and n["status"] == "open" and n["due_date"] < today())
        x["due_today"] = bool(n["due_date"] and n["status"] == "open" and n["due_date"] == today())
        lines = (n["body"] or "").split("\n")
        boxes = [l for l in lines if re.match(r"^\s*\[( |x|X)\]\s", l)]
        x["checks"] = len(boxes); x["checked"] = sum(1 for l in boxes if re.match(r"^\s*\[(x|X)\]", l))
        x["can_delete"] = x["mine"] or sup()
        return x

    def note_fields(d, creating):
        out = {}
        if creating or "title" in d: out["title"] = re.sub(r"\s+", " ", (d.get("title") or "").strip())[:160] or None
        if creating or "body" in d:
            b = (d.get("body") or "").replace("\r\n", "\n").rstrip()
            if len(b) > 20000: return None, "A note can be at most 20,000 characters"
            out["body"] = b or None
        if creating and not (out.get("title") or out.get("body")): return None, "Write a title or some text"
        if creating or "shared" in d: out["shared"] = 1 if is_urgent({"urgent": d.get("shared")}) else 0
        if creating or "pinned" in d: out["pinned"] = 1 if is_urgent({"urgent": d.get("pinned")}) else 0
        if creating or "remind" in d: out["remind"] = 0 if d.get("remind") in (False, 0, "0", "false") else 1
        if creating or "color" in d:
            v = d.get("color") or "plain"
            if v not in NOTE_COLORS: return None, "Unknown colour"
            out["color"] = v
        if creating or "due_date" in d:
            v = (d.get("due_date") or "").strip() or None
            if v and not DATE.match(v): return None, "The due date must be YYYY-MM-DD"
            out["due_date"] = v
        return out, None

    def note_log(n, action, detail=None, **kw):
        if n["shared"]: audit(action, "office_note", n["id"], (n["title"] or (n["body"] or "")[:60] or "note") + (f": {detail}" if detail else ""), **kw)

    @app.get("/api/office/notes")
    @ADM
    def of_notes():
        a, w, args = request.args, ["n.deleted_at IS NULL", "(n.shared=1 OR n.created_by=?)"], [me()]
        scope = a.get("scope") or "all"
        if scope == "mine": w.append("n.shared=0")
        elif scope == "shared": w.append("n.shared=1")
        elif scope != "all": return err("Unknown scope")
        st = a.get("status") or "open"
        if st in ("open", "done"): w.append("n.status=?"); args.append(st)
        elif st != "all": return err("Unknown status")
        q = (a.get("q") or "").strip()[:100].lower()
        if q: w.append("(LOWER(COALESCE(n.title,'')) LIKE ? OR LOWER(COALESCE(n.body,'')) LIKE ?)"); args += [f"%{q}%"] * 2
        ns = rows(NQ + " WHERE " + " AND ".join(w) + " ORDER BY n.pinned DESC, CASE WHEN n.status='open' AND n.due_date IS NOT NULL THEN 0 ELSE 1 END, "
                  "CASE WHEN n.status='open' THEN n.due_date END, COALESCE(n.updated_at,n.created_at) DESC LIMIT 500", args)
        counts = one("SELECT SUM(CASE WHEN status='open' THEN 1 ELSE 0 END) AS open, SUM(CASE WHEN status='done' THEN 1 ELSE 0 END) AS done, "
                     "SUM(CASE WHEN status='open' AND due_date IS NOT NULL AND due_date<=? THEN 1 ELSE 0 END) AS due "
                     "FROM office_notes WHERE deleted_at IS NULL AND (shared=1 OR created_by=?)", (today(), me()))
        return jsonify(notes=[note_shape(n) for n in ns], counts={k: counts[k] or 0 for k in ("open", "done", "due")}, colors=NOTE_COLORS)

    @app.post("/api/office/notes")
    @ADM
    def of_note_add():
        v, m = note_fields(request.get_json(silent=True) or {}, True)
        if m: return err(m)
        nid = db().execute("INSERT INTO office_notes(title,body,shared,pinned,remind,color,due_date,created_by,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                           (v["title"], v["body"], v["shared"], v["pinned"], v["remind"], v["color"], v["due_date"], me(), now(), now())).lastrowid
        note_log(one("SELECT * FROM office_notes WHERE id=?", (nid,)), "office_note_add")
        db().commit()
        return jsonify(id=nid), 201

    @app.patch("/api/office/notes/<int:nid>")
    @ADM
    def of_note_edit(nid):
        n = note_or_404(nid)
        if not n: return err("Note not found", 404)
        d = request.get_json(silent=True) or {}
        if "shared" in d and n["created_by"] != me(): return err("Only the person who wrote the note can make it private or shared", 403)
        v, m = note_fields(d, False)
        if m: return err(m)
        if "title" in v or "body" in v:
            if not ((v.get("title", n["title"])) or (v.get("body", n["body"]))): return err("A note needs a title or some text")
        ch = {k: v[k] for k in v if v[k] != n[k]}
        if "status" in d:
            if d["status"] not in ("open", "done"): return err("Unknown status")
            if d["status"] != n["status"]:
                ch["status"] = d["status"]; ch["done_by"] = me() if d["status"] == "done" else None; ch["done_at"] = now() if d["status"] == "done" else None
        if not ch: return jsonify(ok=True, changed=False)
        ch["updated_by"], ch["updated_at"] = me(), now()
        db().execute(f"UPDATE office_notes SET {','.join(k + '=?' for k in ch)} WHERE id=?", (*ch.values(), nid))
        what = [k for k in ch if k not in ("updated_by", "updated_at", "done_by", "done_at")]
        if "status" in ch: note_log(n, "office_note_done" if ch["status"] == "done" else "office_note_reopen")
        if "shared" in ch:
            if ch["shared"]: note_log({**dict(n), "shared": 1}, "office_note_share")
            else: note_log(n, "office_note_unshare")
        rest = [k for k in what if k not in ("status", "shared")]
        if rest: note_log(n, "office_note_edit", ", ".join(k.replace("_", " ") for k in rest))
        db().commit()
        return jsonify(ok=True, changed=True)

    @app.post("/api/office/notes/<int:nid>/check")
    @ADM
    def of_note_check(nid):
        """Tick or untick one checklist line (counted among the checklist lines only), without sending the whole text back."""
        n = note_or_404(nid)
        if not n: return err("Note not found", 404)
        d = request.get_json(silent=True) or {}
        try: k = int(d.get("item"))
        except (TypeError, ValueError): return err("Choose a checklist item")
        lines, seen = (n["body"] or "").split("\n"), -1
        for i, l in enumerate(lines):
            mt = re.match(r"^(\s*)\[( |x|X)\](\s.*)$", l)
            if not mt: continue
            seen += 1
            if seen == k:
                on = d.get("done") in (True, 1, "1", "true")
                lines[i] = f"{mt.group(1)}[{'x' if on else ' '}]{mt.group(3)}"
                db().execute("UPDATE office_notes SET body=?, updated_by=?, updated_at=? WHERE id=?", ("\n".join(lines), me(), now(), nid))
                note_log(n, "office_note_check", f"{'ticked' if on else 'unticked'} \"{mt.group(3).strip()[:80]}\"")
                db().commit()
                return jsonify(ok=True)
        return err("That checklist item is gone (the note was changed). Reload.", 409)

    @app.delete("/api/office/notes/<int:nid>")
    @ADM
    def of_note_delete(nid):
        n = note_or_404(nid)
        if not n: return err("Note not found", 404)
        if n["created_by"] != me() and not sup(): return err("Only the person who wrote it or the superadmin can delete a shared note", 403)
        db().execute("UPDATE office_notes SET deleted_at=?, deleted_by=? WHERE id=?", (now(), me(), nid))
        note_log(n, "office_note_delete")
        db().commit()
        return jsonify(ok=True)

    def notes_due(day, push):
        """Daily reminder run: an open note with a due date today or earlier tells its writer, once a day."""
        made = 0
        for n in rows("SELECT n.id,n.title,n.body,n.due_date,n.created_by FROM office_notes n JOIN users u ON u.id=n.created_by AND u.is_active=1 "
                      "WHERE n.deleted_at IS NULL AND n.status='open' AND n.remind=1 AND n.due_date IS NOT NULL AND n.due_date<=?", (day.isoformat(),)):
            late = n["due_date"] < day.isoformat()
            made += push([n["created_by"]], "office_note", ("Note overdue: " if late else "Note due today: ") + (n["title"] or (n["body"] or "")[:60] or "note"),
                         (f"It was due on {n['due_date']}." if late else "") + ((" " + (n["body"] or "")[:150]) if n["body"] else ""), f"office:n{n['id']}",
                         f"note:{n['id']}:{day.isoformat()}")
        return made
    app.extensions.setdefault("daily_reminders", []).append(("office_notes", notes_due))

    # ---------------- activity (admins) ----------------
    @app.get("/api/office/activity")
    @ADM
    def of_activity():
        try: limit = max(1, min(500, int(request.args.get("limit", 200))))
        except ValueError: return err("limit must be a number")
        rs = rows("SELECT a.id,a.at,a.action,a.entity,a.entity_id,a.detail,a.old_value,a.new_value,u.full_name AS who FROM audit_log a LEFT JOIN users u ON u.id=a.user_id "
                  "WHERE a.action LIKE 'office_%' AND a.action<>'office_message_edit' ORDER BY a.id DESC LIMIT ?", (limit,))
        return jsonify(items=[dict(r) for r in rs])
