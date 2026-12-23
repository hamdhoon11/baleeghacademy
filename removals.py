"""v0.8.77: Deletions and voids. One trail of everything removed or cancelled in the portal, and full-admin approval for money removals.

Money removals wait for a full admin:
  voiding an invoice, waiving an invoice, voiding a dropped student's open invoices, reversing a payment, deleting an expense and voiding a
  teacher payment. When an admin who is LIMITED to certain areas does one, nothing changes yet: a request is saved, the full admins are told,
  and the item stays as it is (still counted) with "Waiting for approval". A full admin approves it (the change is then made, exactly as the
  route would have made it, with every check run again at that moment) or rejects it (nothing changes). The person who asked can cancel
  their request while it waits. A full admin's own removals go straight through and are in the trail as done by a full admin.

The trail (full admins only) lists every removal: the requests above with who asked and who approved or rejected, and every other delete,
void, waive, reversal, removal and class cancellation from the activity log. It can be filtered and downloaded as a PDF void report.

  gate(action, entity, entity_id, summary, amount)   called by the money routes after their own checks; None = go on, else the 202 answer
  GET  /api/removals?status=pending|approved|rejected|cancelled|failed|all     requests (a limited admin sees only their own)
  GET  /api/removals/pending-ids                    {entity: [ids]} of waiting requests, for the "Waiting for approval" tags
  POST /api/removals/<id>/approve {note}            full admin
  POST /api/removals/<id>/reject  {note}            full admin (a note is required)
  POST /api/removals/<id>/cancel                    the admin who asked, while it waits
  GET  /api/removals/trail?date_from&date_to&kind=money|all&q    full admin
  GET  /api/removals/trail.pdf (same filters)       full admin: the void report
"""
import json
import re

from flask import g, jsonify, make_response, request

import auditview

# what each kind of removal is called on screen and in the report
LABELS = {
    "invoice_void": "Invoice voided", "invoice_waive": "Invoice waived", "invoices_void_open": "Open invoices voided (student dropped)",
    "payment_reverse": "Payment reversed", "expense_delete": "Expense deleted", "teacher_payment_void": "Teacher payment voided",
    "delete_user": "Person deleted", "delete_course": "Course deleted", "delete_batch": "Batch deleted", "delete_enrollment": "Enrollment deleted",
    "delete_assignment": "Assignment deleted", "delete_material": "Material deleted", "delete_recording": "Recording deleted",
    "delete_class_doc": "Course outline or rules deleted",
    "delete_tutorial": "Tutorial deleted", "delete_id_files": "ID copies deleted", "expense_category_delete": "Expense category deleted",
    "recurring_expense_delete": "Monthly expense deleted", "family_remove_member": "Removed from a family", "discount_end": "Discount ended",
    "interest_delete": "Removed from the interest list", "office_doc_delete": "Office document deleted", "office_member_remove": "Removed from an office chat",
    "office_message_remove": "Office message deleted", "post_delete": "Notice board post deleted", "post_comment_remove": "Notice board comment deleted",
    "staff_file_delete": "Teachers' guide file deleted", "staff_folder_delete": "Teachers' guide folder deleted",
    "staff_message_remove": "Teachers' room message deleted", "substitute_remove": "Substitute removed", "test_paper_delete": "Test paper deleted",
    "session_cancelled": "Class cancelled", "reset_data": "Portal data cleared", "office_note_delete": "Shared office note deleted",
}
MONEY = ("invoice_void", "invoice_waive", "invoices_void_open", "payment_reverse", "expense_delete", "teacher_payment_void")
STATUS_WORDS = {"pending": "Waiting for approval", "approved": "Approved", "rejected": "Rejected", "cancelled": "Cancelled by the person who asked",
                "failed": "Could not be done", "direct": "Done by a full admin", "done": "Done"}
MAX_TRAIL = 5000
# where the person who asked sees the item (a limited admin often has no Activity log)
HOME = {"invoice": "fees", "payment": "fees", "enrollment": "fees", "expense": "finance", "teacher_payment": "finance"}


def register(app, c):
    db, rows, one, err, auth, audit = c.db, c.rows, c.one, c.err, c.auth, c.audit
    full = lambda: c.is_full_admin(g.user)

    def full_admin_ids():
        return [r["id"] for r in rows("SELECT id FROM users WHERE role='admin' AND is_active=1 AND permissions IS NULL")]

    def gate(action, entity, entity_id, summary, amount=None):
        """Called by a money route after its own checks, just before it changes anything."""
        if getattr(g, "removal_replay", None): return None          # a full admin approved it: do it
        if full(): return None                                        # a full admin: straight through (the route logs it)
        if one("SELECT id FROM removal_requests WHERE action=? AND entity=? AND entity_id=? AND status='pending'", (action, entity, entity_id)):
            return err("This is already waiting for a full admin's approval", 409)
        payload = request.get_json(silent=True)
        if payload is None and request.form: payload = request.form.to_dict()
        reason = str((payload or {}).get("reason") or "").strip()[:300] or None
        rid = db().execute("INSERT INTO removal_requests(action,entity,entity_id,summary,amount_mvr,reason,method,path,payload,status,requested_by,requested_at) "
                           "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                           (action, entity, entity_id, summary[:300], amount, reason, request.method, request.path, json.dumps(payload or {}), "pending",
                            g.user["id"], c.utc_stamp())).lastrowid
        audit("removal_requested", entity, entity_id, f"{LABELS.get(action, action)}: {summary}" + (f" · reason: {reason}" if reason else ""), new=amount)
        c.notify(full_admin_ids(), "removal", f"Approval needed: {LABELS.get(action, action)}"[:120],
                 f"{g.user['full_name']}: {summary}"[:300], f"audit:removals")
        db().commit()
        return jsonify(pending=True, request_id=rid, message="Sent to a full admin for approval. Nothing changes until it is approved."), 202
    c.removal_gate = gate

    def shape(r):
        x = dict(r)
        x["label"] = LABELS.get(r["action"], r["action"])
        x["status_text"] = STATUS_WORDS.get(r["status"], r["status"])
        x.pop("payload", None)
        return x

    REQ = ("SELECT r.*, a.full_name AS requested_by_name, d.full_name AS decided_by_name FROM removal_requests r "
           "LEFT JOIN users a ON a.id=r.requested_by LEFT JOIN users d ON d.id=r.decided_by")

    @app.get("/api/removals")
    @auth("admin")
    def rm_list():
        st = request.args.get("status") or "pending"
        w, a = [], []
        if st != "all": w.append("r.status=?"); a.append(st)
        if not full(): w.append("r.requested_by=?"); a.append(g.user["id"])
        out = rows(REQ + (" WHERE " + " AND ".join(w) if w else "") + " ORDER BY r.id DESC LIMIT 500", a)
        return jsonify(requests=[shape(r) for r in out], can_decide=full(),
                       waiting=one("SELECT COUNT(*) n FROM removal_requests WHERE status='pending'" + ("" if full() else " AND requested_by=?"),
                                   () if full() else (g.user["id"],))["n"])

    @app.get("/api/removals/pending-ids")
    @auth("admin")
    def rm_pending_ids():
        out = {}
        for r in rows("SELECT entity, entity_id, action FROM removal_requests WHERE status='pending'"):
            out.setdefault(r["entity"], []).append(r["entity_id"])
        return jsonify(out)

    def decided(rid):
        r = one("SELECT * FROM removal_requests WHERE id=?", (rid,))
        if not r: return None, err("Request not found", 404)
        if r["status"] != "pending": return None, err(f"This request is already {STATUS_WORDS.get(r['status'], r['status']).lower()}", 409)
        return r, None

    @app.post("/api/removals/<int:rid>/approve")
    @auth("admin")
    def rm_approve(rid):
        if not full(): return err("Only a full admin can approve", 403)
        r, e = decided(rid)
        if e: return e
        note = str((request.get_json(silent=True) or {}).get("note") or "").strip()[:300] or None
        before = one("SELECT COALESCE(MAX(id),0) n FROM audit_log")["n"]
        db().commit()
        # Run the original request again, now as this full admin, so every check is made again on today's data and the change is made and
        # logged exactly as the route always does.
        hdr = {"Authorization": request.headers.get("Authorization", "")}
        with app.test_request_context(r["path"], method=r["method"], json=json.loads(r["payload"] or "{}"), headers=hdr):
            g.removal_replay = rid
            try:
                ep, args = app.url_map.bind("localhost").match(r["path"], method=r["method"])
                resp = make_response(app.view_functions[ep](**args))
            finally:
                g.removal_replay = None
        now = c.utc_stamp()
        if resp.status_code >= 400:
            db().rollback()
            why = (resp.get_json(silent=True) or {}).get("error") or f"error {resp.status_code}"
            db().execute("UPDATE removal_requests SET status='failed', decided_by=?, decided_at=?, decision_note=?, result=? WHERE id=?",
                         (g.user["id"], now, note, why[:300], rid))
            audit("removal_failed", r["entity"], r["entity_id"], f"{LABELS.get(r['action'], r['action'])}: {r['summary']} · {why}")
            c.notify([r["requested_by"]], "removal", f"Could not be done: {LABELS.get(r['action'], r['action'])}"[:120], f"{r['summary']} · {why}"[:300], HOME.get(r["entity"], "home"))
            db().commit()
            return err(f"It could not be done: {why}. The request is marked as not done.", 409)
        ids = [x["id"] for x in rows("SELECT id FROM audit_log WHERE id>? ORDER BY id", (before,))]
        db().execute("UPDATE removal_requests SET status='approved', decided_by=?, decided_at=?, decision_note=?, audit_ids=? WHERE id=?",
                     (g.user["id"], now, note, ",".join(map(str, ids)), rid))
        audit("removal_approved", r["entity"], r["entity_id"], f"{LABELS.get(r['action'], r['action'])}: {r['summary']} · asked by user {r['requested_by']}" + (f" · {note}" if note else ""))
        c.notify([r["requested_by"]], "removal", f"Approved: {LABELS.get(r['action'], r['action'])}"[:120], f"{r['summary']}" + (f" · {note}" if note else ""), HOME.get(r["entity"], "home"))
        db().commit()
        return jsonify(ok=True, status="approved")

    @app.post("/api/removals/<int:rid>/reject")
    @auth("admin")
    def rm_reject(rid):
        if not full(): return err("Only a full admin can reject", 403)
        r, e = decided(rid)
        if e: return e
        note = str((request.get_json(silent=True) or {}).get("note") or "").strip()[:300]
        if not note: return err("Say why it is rejected")
        db().execute("UPDATE removal_requests SET status='rejected', decided_by=?, decided_at=?, decision_note=? WHERE id=?", (g.user["id"], c.utc_stamp(), note, rid))
        audit("removal_rejected", r["entity"], r["entity_id"], f"{LABELS.get(r['action'], r['action'])}: {r['summary']} · {note}")
        c.notify([r["requested_by"]], "removal", f"Rejected: {LABELS.get(r['action'], r['action'])}"[:120], f"{r['summary']} · {note}"[:300], HOME.get(r["entity"], "home"))
        db().commit()
        return jsonify(ok=True, status="rejected")

    @app.post("/api/removals/<int:rid>/cancel")
    @auth("admin")
    def rm_cancel(rid):
        r, e = decided(rid)
        if e: return e
        if r["requested_by"] != g.user["id"]: return err("Only the person who asked can cancel it", 403)
        db().execute("UPDATE removal_requests SET status='cancelled', decided_by=?, decided_at=? WHERE id=?", (g.user["id"], c.utc_stamp(), rid))
        audit("removal_cancelled", r["entity"], r["entity_id"], f"{LABELS.get(r['action'], r['action'])}: {r['summary']}")
        db().commit()
        return jsonify(ok=True, status="cancelled")

    # ---------- the trail ----------
    MONEY_RE = re.compile(r"(\d[\d,]*)\s*MVR")

    def amount_of(x):
        """The amount of a removal from the activity log: the old value when it is a number, else the invoice's or payment's amount."""
        ov = str(x.get("old_value") or "")
        if ov.isdigit(): return int(ov)
        m = MONEY_RE.search(x.get("detail") or "")
        if m: return int(m.group(1).replace(",", ""))
        if x["entity"] == "invoice" and x["entity_id"]:
            i = one("SELECT amount_due_mvr FROM invoices WHERE id=?", (x["entity_id"],))
            return i["amount_due_mvr"] if i else None
        return None

    def trail(a):
        w, p, e = auditview.where_of({k: a.get(k) for k in ("date_from", "date_to")})
        if e: return None, e
        kind = a.get("kind") or "all"
        acts = MONEY if kind == "money" else tuple(LABELS)
        q = (a.get("q") or "").strip().lower()[:80]
        out = []
        # 1) requests (the money removals asked for by limited admins)
        rw, rp = [], []
        if a.get("date_from"): rw.append("r.requested_at>=?"); rp.append(auditview.utc_bounds(a["date_from"]))
        if a.get("date_to"): rw.append("r.requested_at<?"); rp.append(auditview.utc_bounds(a["date_to"], end=True))
        reqs = rows(REQ + (" WHERE " + " AND ".join(rw) if rw else "") + " ORDER BY r.id DESC LIMIT ?", (*rp, MAX_TRAIL))
        linked = set()
        for r in reqs:
            linked.update(int(i) for i in (r["audit_ids"] or "").split(",") if i)
            if r["action"] not in acts: continue
            out.append({"at": r["requested_at"], "action": r["action"], "label": LABELS.get(r["action"], r["action"]), "entity": r["entity"], "entity_id": r["entity_id"],
                        "detail": r["summary"], "reason": r["reason"], "amount_mvr": r["amount_mvr"], "by": r["requested_by_name"], "status": r["status"],
                        "status_text": STATUS_WORDS.get(r["status"], r["status"]), "decided_by": r["decided_by_name"], "decided_at": r["decided_at"],
                        "note": r["decision_note"] or r["result"], "request_id": r["id"]})
        # 2) everything else that was removed, from the activity log
        w2 = (w + (" AND " if w else " WHERE ")) + "a.action IN (" + ",".join("?" * len(acts)) + ")"
        for x in rows(f"SELECT a.*, u.full_name AS user_name, u.permissions AS user_perms FROM audit_log a LEFT JOIN users u ON u.id=a.user_id{w2} ORDER BY a.id DESC LIMIT ?",
                      (*p, *acts, MAX_TRAIL)):
            if x["id"] in linked: continue
            money = x["action"] in MONEY
            st = "direct" if money else "done"
            out.append({"at": x["at"], "action": x["action"], "label": LABELS.get(x["action"], x["action"]), "entity": x["entity"], "entity_id": x["entity_id"],
                        "detail": x["detail"], "reason": None, "amount_mvr": amount_of(x) if money else None, "by": x["user_name"] or x["login_id"] or "",
                        "status": st, "status_text": STATUS_WORDS[st], "decided_by": None, "decided_at": None, "note": None, "audit_id": x["id"]})
        if q: out = [x for x in out if q in " ".join(str(x.get(k) or "") for k in ("label", "detail", "reason", "by", "decided_by", "note")).lower()]
        st = a.get("status") or ""
        if st: out = [x for x in out if x["status"] == st]
        out.sort(key=lambda x: x["at"] or "", reverse=True)
        return out[:MAX_TRAIL], None

    def totals(t_):
        done = [x for x in t_ if x["status"] in ("approved", "direct") and x["amount_mvr"]]
        by = {}
        for x in done: by[x["label"]] = by.get(x["label"], 0) + x["amount_mvr"]
        return {"entries": len(t_), "money_removed_mvr": sum(x["amount_mvr"] for x in done), "by_kind": by,
                "waiting": sum(1 for x in t_ if x["status"] == "pending"), "rejected": sum(1 for x in t_ if x["status"] == "rejected")}

    @app.get("/api/removals/trail")
    @auth("admin")
    def rm_trail():
        if not full(): return err("Only a full admin can see the deletions trail", 403)
        t_, e = trail(request.args)
        if e: return err(e)
        return jsonify(entries=t_, totals=totals(t_))

    @app.get("/api/removals/trail.pdf")
    @auth("admin")
    def rm_trail_pdf():
        if not full(): return err("Only a full admin can download the void report", 403)
        a = request.args
        t_, e = trail(a)
        if e: return err(e)
        tt = totals(t_)
        mvt = lambda s: auditview_time(s)
        blocks = [("stats", [("Entries", tt["entries"]), ("Money voided, waived, reversed or deleted (MVR)", tt["money_removed_mvr"]),
                             ("Waiting for approval", tt["waiting"]), ("Rejected", tt["rejected"])])]
        if tt["by_kind"]:
            blocks.append(("table", ["Money removed", "MVR"], [[k, f"{v:,}"] for k, v in sorted(tt["by_kind"].items())]))
        blocks.append(("table", ["When (Maldives)", "What", "Item", "MVR", "Details and reason", "Done or asked by", "Status", "Approved / rejected by"],
                       [[mvt(x["at"]), x["label"], f"{x['entity'] or ''} {x['entity_id'] or ''}".strip(), f"{x['amount_mvr']:,}" if x["amount_mvr"] else "",
                         "; ".join(s for s in (x["detail"], ("reason: " + x["reason"]) if x["reason"] else "", ("note: " + x["note"]) if x["note"] else "") if s)[:300],
                         x["by"] or "", x["status_text"], (f"{x['decided_by']} · {mvt(x['decided_at'])}" if x["decided_by"] else "")] for x in t_]))
        if not t_: blocks.append(("note", "Nothing was deleted, voided or cancelled in this period."))
        sub = " · ".join(s for s in (f"from {a['date_from']}" if a.get("date_from") else "", f"to {a['date_to']}" if a.get("date_to") else "",
                                      "money only" if a.get("kind") == "money" else "everything", f"search: {a['q']}" if a.get("q") else "") if s)
        audit("export_void_report_pdf", "report", None, sub); db().commit()
        return app.extensions["pdf"]("Void and deletion report", blocks, "void-report", subtitle=sub)


def auditview_time(s):
    """UTC 'YYYY-MM-DD HH:MM:SS' -> Maldives 'YYYY-MM-DD HH:MM'."""
    import datetime as dt
    if not s: return ""
    try: return (dt.datetime.strptime(str(s)[:19], "%Y-%m-%d %H:%M:%S") + dt.timedelta(hours=auditview.MVT_HOURS)).strftime("%Y-%m-%d %H:%M")
    except ValueError: return str(s)[:16]
