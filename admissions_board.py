"""v0.8.65: Admissions by course and batch.

  GET  /api/applications/board        admin (admissions)  ?status=open (pending + waitlist, default) | all | pending | waitlist | approved | rejected
                                      &course_id=. Courses -> batches (and "no batch chosen yet") -> applicants, with counts per status, the seats
                                      (capacity, students enrolled, seats left), the fees, and for each pending or waitlisted applicant a WhatsApp
                                      link with the seat-offer message (Settings -> Admissions -> waitlist_message_template, or the standard one).
  GET  /api/applications/board.xlsx   the same rows as Excel (course, batch, status, applicant, phone, dates, last contacted).
  POST /api/applications/<id>/contacted   records that the office opened WhatsApp to the applicant (contacted_at / _by / contact_count,
                                      activity log "application_contacted"). The message itself is sent by the person from WhatsApp.

A waitlisted (or pending) applicant's batch is changed with the existing PATCH /api/applications/<id> {course_id, batch_id}: the board's batch
picker sends both, so moving to another course's batch works too, with the same checks and activity-log line as the edit form.
"""
import io, re
from urllib.parse import quote
from flask import g, jsonify, request
import common, excelio as X

STATUSES = ("pending", "waitlist", "approved", "rejected")
DAY_ORDER = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]


def hm12(t):
    m = re.match(r"^(\d{1,2}):(\d{2})", t or "")
    if not m: return ""
    h, mi = int(m.group(1)), m.group(2)
    return f"{(h % 12) or 12}:{mi} {'am' if h < 12 else 'pm'}"


def days_text(d):
    parts = [x.strip()[:3].title() for x in (d or "").split(",") if x.strip()]
    parts.sort(key=lambda x: DAY_ORDER.index(x) if x in DAY_ORDER else 9)
    return ", ".join(parts)


def date_text(iso):
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", iso or "")
    if not m: return ""
    months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
    return f"{int(m.group(3))} {months[int(m.group(2)) - 1]} {m.group(1)}"


def register(app, c, now):
    db, rows, one, err, auth, audit = c.db, c.rows, c.one, c.err, c.auth, c.audit
    stamp = lambda: now().isoformat(timespec="seconds")
    fill = lambda tpl, vals: re.sub(r"\{(\w+)\}", lambda m: str(vals.get(m.group(1), m.group(0))), tpl)

    def message(a, course, batch, seats_left, s):
        """The seat-offer message for one applicant: the template from Settings, or the standard text built from what is known."""
        reg, mon = int(course["registration_fee_mvr"] or 0), int(course["monthly_fee_mvr"] or 0)
        time_ = hm12(batch["start_time"]) + (f" to {hm12(batch['end_time'])}" if batch and batch["end_time"] else "") if batch and batch["start_time"] else ""
        vals = {"name": a["full_name"], "ref": a["ref"], "academy": s.get("academy_name") or "Baleegh Academy", "course": course["name"] + (f" {course['level']}" if course["level"] else ""),
                "batch": batch["code"] if batch else "", "days": days_text(batch["days"]) if batch else "", "time": time_, "start_date": date_text(batch["start_date"]) if batch else "",
                "registration_fee": reg, "monthly_fee": mon, "total": reg + mon, "bank_name": s.get("bank_name") or "", "account_name": s.get("bank_account_name") or "",
                "account_number": s.get("bank_account_number") or "", "seats_left": seats_left if seats_left is not None else ""}
        tpl = (s.get("waitlist_message_template") or "").strip()
        if tpl: return fill(tpl, vals)[:1500]
        when = ", ".join(x for x in (vals["days"], vals["time"]) if x)
        lines = [f"Assalaamu alaikum {vals['name']},",
                 f"Thank you for applying to {vals['academy']} (ref {vals['ref']}). A seat is now available for you in {vals['course']}"
                 + (f", batch {vals['batch']}" if vals["batch"] else "") + (f" ({when})" if when else "")
                 + (f", starting {vals['start_date']}" if vals["start_date"] else "") + "."]
        fees = []
        if reg: fees.append(f"the registration fee of MVR {reg}")
        if mon: fees.append(f"the first month's course fee of MVR {mon}")
        if fees:
            lines.append("To confirm your seat, please pay " + " and ".join(fees) + (f" (MVR {reg + mon} in all)" if reg and mon else "") + ".")
            bank = " · ".join(x for x in (vals["bank_name"], vals["account_name"], vals["account_number"]) if x)
            if bank: lines.append(f"Bank transfer: {bank}")
            lines.append("Please send the transfer slip here, and we will confirm your seat.")
        else:
            lines.append("Please reply to confirm that you would like the seat.")
        lines.append("If you have any questions, reply to this message.")
        return "\n".join(lines)[:1500]

    def board_data(a):
        st = a.get("status") or "open"
        if st not in ("open", "all") + STATUSES: raise ValueError("Status must be open, all, pending, waitlist, approved or rejected")
        want = ("pending", "waitlist") if st == "open" else STATUSES if st == "all" else (st,)
        where, args = ["a.status IN (" + ",".join("?" * len(want)) + ")"], list(want)
        cid = a.get("course_id")
        if cid:
            try: cid = int(cid)
            except ValueError: raise ValueError("course_id must be a number")
            where.append("a.course_id=?"); args.append(cid)
        apps = rows("SELECT a.id, a.ref, a.full_name, a.phone, a.email, a.is_minor, a.guardian_name, a.guardian_phone, a.status, a.course_id, a.batch_id, a.created_at, "
                    "a.decided_at, a.reject_reason, a.contacted_at, a.contact_count, u.full_name AS contacted_by_name FROM applications a "
                    "LEFT JOIN users u ON u.id=a.contacted_by WHERE " + " AND ".join(where) + " ORDER BY a.created_at, a.id", tuple(args))
        # counts of every status, whatever the filter, so the headings always show the whole picture
        allc = rows("SELECT course_id, batch_id, status, COUNT(*) AS n FROM applications" + (" WHERE course_id=?" if cid else "") + " GROUP BY course_id, batch_id, status",
                    (cid,) if cid else ())
        courses = {r["id"]: dict(r) for r in rows("SELECT id, name, level, code, status, is_active, monthly_fee_mvr, registration_fee_mvr FROM courses ORDER BY name")}
        batches = {r["id"]: dict(r) for r in rows(
            "SELECT b.id, b.course_id, b.code, b.days, b.start_time, b.end_time, b.start_date, b.capacity, b.status, "
            "(SELECT COUNT(*) FROM enrollments e WHERE e.batch_id=b.id AND e.status='active') AS enrolled, "
            "(SELECT COUNT(*) FROM enrollments e WHERE e.batch_id=b.id AND e.status='waitlist') AS enrol_waitlist FROM batches b ORDER BY b.code")}
        s = {r["key"]: r["value"] for r in rows("SELECT key, value FROM settings")}
        zero = lambda: {k: 0 for k in STATUSES} | {"total": 0}
        out = {}
        def course_node(cid_):
            if cid_ not in out:
                co = courses[cid_]
                out[cid_] = {"course_id": cid_, "name": co["name"], "level": co["level"], "code": co["code"], "status": co["status"],
                             "monthly_fee_mvr": co["monthly_fee_mvr"], "registration_fee_mvr": co["registration_fee_mvr"], "counts": zero(), "groups": {}}
            return out[cid_]
        def group_node(cn, bid):
            if bid not in cn["groups"]:
                b = batches.get(bid) if bid else None
                left = max(0, b["capacity"] - b["enrolled"]) if b else None
                cn["groups"][bid] = {"batch_id": bid, "code": b["code"] if b else None, "days": days_text(b["days"]) if b else "",
                                     "time": (hm12(b["start_time"]) + (f"–{hm12(b['end_time'])}" if b["end_time"] else "")) if b and b["start_time"] else "",
                                     "start_date": b["start_date"] if b else None, "status": b["status"] if b else None,
                                     "capacity": b["capacity"] if b else None, "enrolled": b["enrolled"] if b else None,
                                     "enrol_waitlist": b["enrol_waitlist"] if b else None, "seats_left": left, "counts": zero(), "applicants": []}
            return cn["groups"][bid]
        for r in allc:
            if r["course_id"] not in courses: continue
            bid = r["batch_id"] if r["batch_id"] in batches and batches[r["batch_id"]]["course_id"] == r["course_id"] else None
            cn = course_node(r["course_id"]); gn = group_node(cn, bid)
            for node in (cn, gn): node["counts"][r["status"]] += r["n"]; node["counts"]["total"] += r["n"]
        for r in apps:
            if r["course_id"] not in courses: continue
            bid = r["batch_id"] if r["batch_id"] in batches and batches[r["batch_id"]]["course_id"] == r["course_id"] else None
            cn = course_node(r["course_id"]); gn = group_node(cn, bid)
            x = dict(r)
            if r["status"] in ("pending", "waitlist"):
                msg = message(r, courses[r["course_id"]], batches.get(bid) if bid else None, gn["seats_left"], s)
                x["message"] = msg
                ph = common.digits_intl(r["phone"] or "")
                x["wa_url"] = f"https://wa.me/{ph}?text={quote(msg)}" if 8 <= len(ph) <= 15 else None
                gp = common.digits_intl(r["guardian_phone"] or "") if r["is_minor"] else ""
                x["wa_guardian_url"] = f"https://wa.me/{gp}?text={quote(msg)}" if gp and 8 <= len(gp) <= 15 and gp != ph else None
            gn["applicants"].append(x)
        # every open batch of a listed course shows, even with no applicants (so a waitlisted person can be seen next to its free seats)
        for b in batches.values():
            if b["course_id"] in out and b["status"] != "closed": group_node(out[b["course_id"]], b["id"])
        res = []
        for cn in sorted(out.values(), key=lambda x: x["name"].lower()):
            gs = sorted(cn["groups"].values(), key=lambda x: (x["batch_id"] is None, x["code"] or ""))
            cn["groups"] = gs
            if st != "all" and not any(gp_["applicants"] for gp_ in gs): continue
            res.append(cn)
        choices = [{"id": b["id"], "course_id": b["course_id"], "code": b["code"], "course": courses[b["course_id"]]["name"],
                    "label": f"{courses[b['course_id']]['name']} · {b['code']}", "status": b["status"],
                    "seats_left": max(0, b["capacity"] - b["enrolled"])} for b in sorted(batches.values(), key=lambda x: (courses[x["course_id"]]["name"].lower(), x["code"]))
                   if b["course_id"] in courses and b["status"] != "closed"]
        totals = zero()
        for cn in res:
            for k in totals: totals[k] += cn["counts"][k]
        return {"status": st, "courses": res, "totals": totals, "batch_choices": choices, "template_set": bool((s.get("waitlist_message_template") or "").strip())}

    @app.get("/api/applications/board")
    @auth("admin", perm="admissions")
    def ap_board():
        try: return jsonify(board_data(request.args))
        except ValueError as x: return err(str(x))

    @app.get("/api/applications/board.xlsx")
    @auth("admin", perm="admissions")
    def ap_board_xlsx():
        try: d = board_data(request.args)
        except ValueError as x: return err(str(x))
        head = ["course", "batch", "batch_days", "batch_time", "seats_left", "status", "ref", "full_name", "phone", "guardian_phone", "applied", "decided", "contacted", "times_contacted"]
        table = []
        for cn in d["courses"]:
            for gp_ in cn["groups"]:
                for a in gp_["applicants"]:
                    table.append([cn["name"] + (f" {cn['level']}" if cn["level"] else ""), gp_["code"] or "(no batch chosen)", gp_["days"], gp_["time"],
                                  gp_["seats_left"] if gp_["seats_left"] is not None else "", a["status"], a["ref"], a["full_name"], a["phone"] or "",
                                  a["guardian_phone"] or "" if a["is_minor"] else "", (a["created_at"] or "")[:10], (a["decided_at"] or "")[:10],
                                  (a["contacted_at"] or "")[:10], a["contact_count"] or 0])
        audit("export_applications_board", "report", None, f"{d['status']}: {len(table)} applications"); db().commit()
        return X.send_xlsx(X.xlsx_bytes(head, table, sheet="Admissions", text_cols=("phone", "guardian_phone", "ref")), f"admissions-by-batch-{d['status']}")

    @app.post("/api/applications/<int:aid>/contacted")
    @auth("admin", perm="admissions")
    def ap_contacted(aid):
        a = one("SELECT id, status, contact_count FROM applications WHERE id=?", (aid,))
        if not a: return err("Application not found", 404)
        at = stamp()
        db().execute("UPDATE applications SET contacted_at=?, contacted_by=?, contact_count=COALESCE(contact_count,0)+1 WHERE id=?", (at, g.user["id"], aid))
        to = "guardian" if (request.get_json(silent=True) or {}).get("to") == "guardian" else "applicant"
        audit("application_contacted", "application", aid, f"WhatsApp to the {to} ({a['status']})"); db().commit()
        return jsonify(ok=True, contacted_at=at, contact_count=(a["contact_count"] or 0) + 1)
