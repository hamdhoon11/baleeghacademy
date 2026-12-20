"""Phase 4 - fees and payments (all amounts are whole MVR integers; "today" is the Maldives date from app.config["NOW"] when injected).

Registered from app.create_app() like learning.py. Access rules, all enforced here on the server:
  admin   -> everything
  student -> only their own invoices, slips, payments and receipts (someone else's id answers 404, never data)
  teacher -> nothing at all (every route below uses @auth("admin", perm="fees") or @auth("admin","student"))

Pieces: invoices (one per active enrollment per month), discounts and family concessions, bank-transfer slips with admin
verification, manual payments, PDF receipts, overdue reminders (WhatsApp/Viber links, optional SMTP email), monthly report.
Every money-changing action is written to the audit log. The payment layer itself lives in payments.py.
"""
import csv, datetime as dt, io, os, re, smtplib, time
from email.message import EmailMessage
from urllib.parse import quote
from flask import Response, g, jsonify, request, send_from_directory

import common, payments as pay, receipts, ratelimit

MVT = dt.timezone(dt.timedelta(hours=5))
PERIOD = re.compile(r"^(20\d\d)-(0[1-9]|1[0-2])$")
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
OPEN = ("unpaid", "slip_submitted")

DEFAULT_REMINDER_EN = ("Assalaamu alaikum. A reminder from {academy}: the fee for {name} ({course}), invoice {invoice}, "
                       "MVR {amount}, was due on {due_date}. Please pay by bank transfer and upload the slip in the portal. Thank you.")

# setting key -> (default shown/used when empty). Validation is in validate_setting().
SETTING_DEFAULTS = {"invoice_due_day": "10", "first_invoice_mode": "full", "first_invoice_grace_days": "7", "receipt_prefix": "BA-R-"}


def validate_setting(k, v):
    """Returns an error message, or None when the value is fine (empty means 'use the default')."""
    v = str(v).strip()
    if k == "invoice_due_day" and v:
        if not (v.isdigit() and 1 <= int(v) <= 28): return "Invoice due day must be a number from 1 to 28"
    if k == "first_invoice_mode" and v and v not in ("full", "skip"):
        return "First invoice mode must be 'full' or 'skip'"
    if k == "first_invoice_grace_days" and v:
        if not (v.isdigit() and 0 <= int(v) <= 60): return "Grace days must be a number from 0 to 60"
    if k == "receipt_prefix" and v:
        if len(v) > 12 or not re.match(r"^[A-Za-z0-9_\-/]+$", v): return "Receipt prefix: up to 12 letters, digits, - _ or /"
    if k.startswith("reminder_template") and len(v) > 1000: return "Message templates can be up to 1000 characters"
    if k == "usd_rate" and v:   # v0.8.64
        try: r = float(v)
        except ValueError: return "US dollar rate must be a number, like 15.42"
        if not 1 <= r <= 100: return "US dollar rate must be between 1 and 100"
    return None


def fill(template, vals):
    """Replace {placeholders} using a plain lookup (no str.format, so nothing in the template can reach into objects)."""
    return re.sub(r"\{(\w+)\}", lambda m: str(vals.get(m.group(1), m.group(0))), template)


def csv_safe(v):
    """Stop spreadsheet formula injection: a text cell starting with = + - @ gets a leading apostrophe."""
    s = "" if v is None else str(v)
    return "'" + s if isinstance(v, str) and s[:1] in ("=", "+", "-", "@", "\t", "\r") else v if v is not None else ""


def inv_no(i):
    return f"INV-{i['period'].replace('-', '')}-{i['id']:04d}"


def register(app, c):
    db, rows, one, audit, err, auth, need = c.db, c.rows, c.one, c.audit, c.err, c.auth, c.need
    store = c.store
    app.config.setdefault("SLIP_LIMIT", int(os.environ.get("SLIP_LIMIT", "10")))          # slip uploads per student per hour
    app.config.setdefault("EMAIL_ENABLED", os.environ.get("EMAIL_ENABLED", "0").lower() in ("1", "true", "yes"))
    for k, d in (("SMTP_HOST", ""), ("SMTP_PORT", "587"), ("SMTP_USER", ""), ("SMTP_PASSWORD", ""), ("SMTP_FROM", ""), ("SMTP_STARTTLS", "1")):
        app.config.setdefault(k, os.environ.get(k, d))

    # ---------- small helpers ----------
    def now():
        fn = app.config.get("NOW")
        return fn() if fn else dt.datetime.now(MVT)

    def today():
        return now().date()

    def stamp():
        return now().isoformat(timespec="seconds")

    def body():
        return request.get_json(silent=True) or {}

    def setting(key, default=""):
        v = (c.raw_setting(key) or "").strip()
        return v or SETTING_DEFAULTS.get(key, default) or default

    P = pay.Payments(c, now, setting)

    def month_of(d):
        return f"{d.year:04d}-{d.month:02d}"

    def parse_period(p, allow_future=1):
        """'YYYY-MM' -> normalised string, or None. Allows up to `allow_future` months after the current one."""
        p = str(p or "").strip()
        m = PERIOD.match(p)
        if not m: return None
        t = today()
        if (int(m.group(1)), int(m.group(2))) > (t.year + (t.month + allow_future - 1) // 12, (t.month + allow_future - 1) % 12 + 1): return None
        return p

    def next_month_start(period):
        y, m = int(period[:4]), int(period[5:])
        return dt.date(y + (m == 12), m % 12 + 1, 1)

    def due_day():
        v = setting("invoice_due_day", "10")
        return int(v) if v.isdigit() and 1 <= int(v) <= 28 else 10

    def due_date_for(period, first):
        d = dt.date(int(period[:4]), int(period[5:]), due_day())
        if first:  # a student who joins after the due day should not be overdue on day one
            g_ = setting("first_invoice_grace_days", "7")
            d = max(d, today() + dt.timedelta(days=int(g_) if g_.isdigit() else 7))
        return d.isoformat()

    def describe(course_name, level, code, period):
        return f"{course_name}{' ' + level if level else ''} · Batch {code} · {MONTHS[int(period[5:]) - 1]} {period[:4]}"

    def audit_c(action, entity, entity_id, detail=None, **kw):
        audit(action, entity, entity_id, detail, **kw)

    def money_err(e):
        return jsonify(error=e.msg, **e.extra), e.code

    # ---------- invoice shapes ----------
    # v0.8.45: LEFT JOINs. A manual invoice may have no enrolment/course/batch, and no portal account at all (customer_name instead).
    RT_JOIN = " LEFT JOIN revenue_types rt ON rt.id=COALESCE(i.revenue_type_id, (SELECT r2.id FROM revenue_types r2 WHERE r2.code=i.kind))"
    INV_SQL = ("SELECT i.*, COALESCE(u.full_name, i.customer_name) AS student_name, COALESCE(u.phone, i.customer_phone) AS student_phone, u.email AS student_email, "
               "c.name AS course_name, b.code AS batch_code, e.status AS enrollment_status, rt.id AS revenue_type, rt.name AS revenue_type_name "
               "FROM invoices i LEFT JOIN users u ON u.id=i.student_id LEFT JOIN courses c ON c.id=i.course_id "
               "LEFT JOIN batches b ON b.id=i.batch_id LEFT JOIN enrollments e ON e.id=i.enrollment_id" + RT_JOIN)

    def shape(i, t=None):
        t = t or today()
        d = dict(i)
        d["number"] = inv_no(i)
        d["balance"] = P.balance(i)
        is_open = i["status"] in OPEN and d["balance"] > 0
        d["overdue"] = bool(is_open and i["due_date"] < t.isoformat())
        d["days_overdue"] = (t - dt.date.fromisoformat(i["due_date"])).days if d["overdue"] else 0
        d["partly_paid"] = bool(is_open and i["paid_mvr"] > 0)
        d["walk_in"] = i["student_id"] is None   # v0.8.45: a customer who is not in the portal
        return d

    def get_invoice(iid):
        r = one(INV_SQL + " WHERE i.id=?", (iid,))
        return shape(r) if r else None

    def mine_or_admin(iid):
        """(invoice, None) when the caller may see it, else (None, error). Another student's invoice looks like a missing one."""
        inv = get_invoice(iid)
        if not inv or (g.user["role"] == "student" and inv["student_id"] != g.user["id"]):
            return None, err("Invoice not found", 404)
        return inv, None

    # ---------- discounts ----------
    def calc(kind, value, fee):
        return value if kind == "fixed" else (fee * value + 50) // 100   # whole MVR, half rounds up

    def discount_for(enrollment_id, student_id, fee):
        """Recurring enrollment discounts plus the student's family concession, each worked out on the fee and added up; never more than the fee."""
        parts = []
        for d in rows("SELECT * FROM discounts WHERE scope='enrollment' AND enrollment_id=? AND active=1 ORDER BY id", (enrollment_id,)):
            parts.append((calc(d["kind"], d["value"], fee), d["reason"]))
        fam = one("SELECT f.name, f.concession_kind, f.concession_value, f.concession_reason, m.concession_applies FROM family_members m "
                  "JOIN families f ON f.id=m.family_id WHERE m.student_id=?", (student_id,))
        if fam and fam["concession_applies"] and fam["concession_value"] > 0 and fam["concession_kind"]:
            parts.append((calc(fam["concession_kind"], fam["concession_value"], fee), "Family: " + (fam["concession_reason"] or fam["name"])))
        total = min(sum(a for a, _ in parts), fee)
        note = "; ".join(f"-{a} {r}" for a, r in parts if a) or None
        return total, note

    # ---------- invoice creation ----------
    def tell_invoice(iid):
        """v0.8.63: the student hears about a new invoice they have to pay (not a waived one, not a walk-in customer's). Once per invoice."""
        i = one("SELECT student_id,description,amount_due_mvr,due_date,status FROM invoices WHERE id=?", (iid,))
        if i and i["student_id"] and i["status"] == "unpaid" and int(i["amount_due_mvr"] or 0) > 0:
            c.notify([i["student_id"]], "invoice_new", "New invoice", f"{i['description']}: {i['amount_due_mvr']} MVR, due {i['due_date']}", f"fees:{iid}", f"invoice:{iid}")

    def make_invoice(e, period, first, user_id, tell=True):
        """e: row with eid, student_id, bid, code, cid, cname, level, fee. Returns the new invoice id, or None when one already exists.
        v0.8.67: tell=False for an invoice made to be paid at once (Pay for months, Move payment): no "new invoice to pay" message."""
        disc, note = discount_for(e["eid"], e["student_id"], e["fee"])
        cur = db().execute(
            "INSERT INTO invoices(enrollment_id,student_id,course_id,batch_id,period,description,amount_mvr,discount_mvr,amount_due_mvr,due_date,status,discount_note,created_by,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,'unpaid',?,?,?) ON CONFLICT (enrollment_id, period) DO NOTHING",
            (e["eid"], e["student_id"], e["cid"], e["bid"], period, describe(e["cname"], e["level"], e["code"], period), e["fee"], disc, e["fee"] - disc,
             due_date_for(period, first), note, user_id, stamp()))
        if not cur.rowcount: return None
        P.recompute(cur.lastrowid)   # a fully discounted invoice becomes 'waived' here
        if tell: tell_invoice(cur.lastrowid)
        return cur.lastrowid

    ENR_SQL = ("SELECT e.id AS eid, e.student_id, e.enrolled_at, e.status AS estatus, b.id AS bid, b.code, b.last_class_date, c.id AS cid, c.name AS cname, c.level, "
               "c.monthly_fee_mvr AS fee, c.is_active AS cactive, u.is_active, u.full_name AS sname FROM enrollments e JOIN batches b ON b.id=e.batch_id JOIN courses c ON c.id=b.course_id "
               "JOIN users u ON u.id=e.student_id")

    def enrolled_month(enrolled_at):
        """enrolled_at is stored as UTC 'YYYY-MM-DD HH:MM:SS'; the academy's month is Maldives time (UTC+5)."""
        try:
            d = dt.datetime.strptime(enrolled_at[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=dt.timezone.utc).astimezone(MVT)
        except ValueError:
            return "0000-00"
        return month_of(d)

    def after_end(e, period):
        """v0.8.82: True when the batch's last class was before this fee month (no monthly invoice is made for it). The month of the last class is billed."""
        return bool(e and e.get("last_class_date") and period > e["last_class_date"][:7])

    SKIP_MSG = {"course_inactive": "Course or tuition class is inactive (no new invoices)",
                "batch_ended": "The batch's last class was before this month (no invoices after the last class)",
                "fee_zero": "Course fee is 0 - set a monthly fee on the course",
                "inactive_student": "Student account is deactivated",
                "not_enrolled_yet": "Student enrolled after this billing month",
                "first_month_skipped": "First month is not billed (setting first_invoice_mode = skip)",
                "already_invoiced": "Invoice for this month already exists",
                "not_active": "Enrolment is not active (waitlist or dropped); invoiced when it becomes active",
                "not_found": "Enrolment not found"}

    def registration_invoice(e, user_id):
        """Session 31: the one-time registration fee, once per student and course (a transfer to another batch of the same course, or a later
        re-enrolment, is not charged again). Not discounted (family concessions and discounts apply to the monthly fee only). Returns the invoice id or None."""
        fee = int(one("SELECT registration_fee_mvr AS r FROM courses WHERE id=?", (e["cid"],))["r"] or 0)
        if fee <= 0 or one("SELECT 1 x FROM invoices WHERE student_id=? AND course_id=? AND kind='registration'", (e["student_id"], e["cid"])): return None
        try: grace = int(setting("first_invoice_grace_days", "7"))
        except ValueError: grace = 7
        cur = db().execute(
            "INSERT INTO invoices(enrollment_id,student_id,course_id,batch_id,period,description,kind,amount_mvr,discount_mvr,amount_due_mvr,due_date,status,created_by,created_at) "
            "VALUES(?,?,?,?,'REG-FEE',?,'registration',?,0,?,?,'unpaid',?,?) ON CONFLICT (enrollment_id, period) DO NOTHING",
            (e["eid"], e["student_id"], e["cid"], e["bid"], f"Registration fee · {e['cname']}{' ' + e['level'] if e['level'] else ''} · Batch {e['code']}", fee, fee,
             (today() + dt.timedelta(days=grace)).isoformat(), user_id, stamp()))
        if cur.rowcount: tell_invoice(cur.lastrowid)
        return cur.lastrowid if cur.rowcount else None

    def first_invoice_result(eid, user_id=None):
        """Bills the current month in full (first_invoice_mode='skip' starts next month). Returns {invoice_id, reason, message}; reason is None when an invoice was created."""
        e = one(ENR_SQL + " WHERE e.id=?", (eid,))
        reason = ("not_found" if not e else "not_active" if e["estatus"] != "active" else "course_inactive" if not e["cactive"] else "fee_zero" if e["fee"] <= 0
                  else "first_month_skipped" if setting("first_invoice_mode", "full") == "skip"
                  else "batch_ended" if after_end(e, month_of(today())) else None)
        iid = None
        if e and e["estatus"] == "active" and e["cactive"]:
            registration_invoice(e, user_id if user_id is not None else (getattr(g, "user", None) or {}).get("id"))
        if not reason:
            if user_id is None: user_id = (getattr(g, "user", None) or {}).get("id")
            iid = make_invoice(e, month_of(today()), True, user_id)
            if not iid: reason = "already_invoiced"
        return {"invoice_id": iid, "reason": reason, "message": SKIP_MSG.get(reason)}

    def first_invoice(eid, user_id=None):
        return first_invoice_result(eid, user_id)["invoice_id"]

    def on_transfer(old_eid, new_eid):
        """Moved to another batch: open invoices for this month onward follow the student when the course is the same (no double billing)."""
        o, n = one(ENR_SQL + " WHERE e.id=?", (old_eid,)), one(ENR_SQL + " WHERE e.id=?", (new_eid,))
        if o and n and o["cid"] == n["cid"]:
            for i in rows("SELECT * FROM invoices WHERE enrollment_id=? AND kind='monthly' AND period>=? AND status!='void'", (old_eid, month_of(today()))):
                if not one("SELECT 1 x FROM invoices WHERE enrollment_id=? AND period=?", (new_eid, i["period"])):
                    db().execute("UPDATE invoices SET enrollment_id=?, batch_id=?, description=? WHERE id=?",
                                 (new_eid, n["bid"], describe(n["cname"], n["level"], n["code"], i["period"]), i["id"]))
        return first_invoice(new_eid)

    def generate(period, user_id):
        """Creates the missing invoices for a month. `skipped` counts each reason; `details` names every enrolment that got no new invoice and why (first 500)."""
        out = {"period": period, "created": 0, "skipped": {}, "details": []}
        sk = out["skipped"]
        def bump(k, e):
            sk[k] = sk.get(k, 0) + 1
            if len(out["details"]) < 500:
                out["details"].append({"enrollment_id": e["eid"], "student": e["sname"], "course": e["cname"], "batch": e["code"], "reason": k, "message": SKIP_MSG[k]})
        for e in rows(ENR_SQL + " WHERE e.status='active' ORDER BY e.id"):
            if not e["cactive"]: bump("course_inactive", e); continue   # Session 12: inactive courses get no new invoices (old ones stay in reports)
            if e["fee"] <= 0: bump("fee_zero", e); continue
            if not e["is_active"]: bump("inactive_student", e); continue
            if after_end(e, period): bump("batch_ended", e); continue   # v0.8.82
            em = enrolled_month(e["enrolled_at"])
            if em > period: bump("not_enrolled_yet", e); continue
            if em == period and setting("first_invoice_mode", "full") == "skip": bump("first_month_skipped", e); continue
            if make_invoice(e, period, False, user_id): out["created"] += 1
            else: bump("already_invoiced", e)
        out["skipped_total"] = sum(sk.values())
        out["details_truncated"] = out["skipped_total"] > len(out["details"])
        return out

    def catch_up(user_id=None, how="catch-up"):
        """Creates whatever is missing for the current month. Safe to repeat (UNIQUE enrollment_id, period). Logged only when something was created."""
        r = generate(month_of(today()), user_id)
        if r["created"]:
            audit_c("generate_invoices", "invoice", None, f"{r['period']}: created {r['created']}, skipped {r['skipped_total']} ({how})", **({"role": "system"} if user_id is None else {}))
        db().commit()
        return r

    def back_bill(eid, user_id=None):
        """v0.8.43: a student added now who started earlier (start date in the past) is billed every month from the start month up to
        last month. The current month is billed by first_invoice as before. Returns how many invoices were made."""
        e = one(ENR_SQL + " WHERE e.id=?", (eid,))
        if not e or e["estatus"] != "active" or not e["cactive"] or e["fee"] <= 0 or not e["is_active"]: return 0
        if user_id is None: user_id = (getattr(g, "user", None) or {}).get("id")
        p, cur, n = enrolled_month(e["enrolled_at"]), month_of(today()), 0
        if p == "0000-00": return 0
        if setting("first_invoice_mode", "full") == "skip": p = next_month_start(p).isoformat()[:7]
        while p < cur and not after_end(e, p):   # v0.8.82: never past the batch's last class
            if make_invoice(e, p, False, user_id): n += 1
            p = next_month_start(p).isoformat()[:7]
        return n

    # ---------- admin: generate, list, detail ----------
    @app.post("/api/invoices/generate")
    @auth("admin", perm="fees")
    def inv_generate():
        period = parse_period(body().get("month"))
        if not period: return err("Choose a month like 2026-03 (not further ahead than next month)")
        start = body().get("from_month")
        if not start:
            r = generate(period, g.user["id"])
            audit_c("generate_invoices", "invoice", None, f"{period}: created {r['created']}, skipped {r['skipped_total']}"); db().commit()
            return jsonify(r)
        # v0.8.43: a range of months at once (catching up on months before the portal was used)
        start = parse_period(start)
        if not start or start > period: return err("'From' must be a month like 2026-04, not after the last month")
        months = []
        while start <= period:
            months.append(start); start = next_month_start(start).isoformat()[:7]
        if len(months) > 24: return err("Generate at most 24 months at a time")
        out = {"period": period, "from_month": months[0], "months": [], "created": 0, "skipped": {}, "details": [], "skipped_total": 0}
        for m in months:
            r = generate(m, g.user["id"])
            out["months"].append({"period": m, "created": r["created"]})
            out["created"] += r["created"]; out["skipped_total"] += r["skipped_total"]
            for k, v in r["skipped"].items(): out["skipped"][k] = out["skipped"].get(k, 0) + v
            for x in r["details"]:
                if x["reason"] not in ("already_invoiced", "not_enrolled_yet") and len(out["details"]) < 500: out["details"].append({**x, "period": m})
        out["details_truncated"] = False
        audit_c("generate_invoices", "invoice", None, f"{months[0]} to {period}: created {out['created']}, skipped {out['skipped_total']}"); db().commit()
        return jsonify(out)

    @app.post("/api/invoices/catch-up")
    @auth("admin", perm="fees")
    def inv_catch_up():
        r = catch_up(g.user["id"], "catch-up on opening Fees")
        return jsonify(period=r["period"], created=r["created"])

    @app.get("/api/invoices/<int:iid>/invoice.pdf")
    @auth("admin", perm="fees")
    def invoice_pdf(iid):
        i = get_invoice(iid)
        if not i: return err("Invoice not found", 404)
        c_ = one("SELECT level FROM courses WHERE id=?", (i["course_id"],))
        data = receipts.build_invoice({"academy": setting("academy_name", "Baleegh Academy"), "phone": setting("contact_phone"), "logo": app.extensions["branding"]["logo_bytes"](), "invoice_no": i["number"],
                                       "student_id": i["student_id"], "student": i["student_name"], "course": (i["course_name"] + (" " + c_["level"] if c_ and c_["level"] else "")) if i["course_name"] else i["description"],
                                       "batch": i["batch_code"] or "-", "period": i["period"], "due_date": i["due_date"], "amount": i["amount_mvr"], "discount": i["discount_mvr"],
                                       "amount_due": i["amount_due_mvr"], "paid": i["paid_mvr"], "balance": i["balance"], "status": i["status"]})
        audit_c("view_invoice_pdf", "invoice", iid, None); db().commit()
        resp = Response(data, mimetype="application/pdf")
        resp.headers["Content-Disposition"] = f'attachment; filename="{i["number"]}.pdf"'
        resp.headers["Cache-Control"] = "private, no-store"
        return resp

    @app.get("/api/invoices")
    @auth("admin", perm="fees")
    def inv_list():
        w, a = [], []
        month = request.args.get("month")
        if month:
            if not PERIOD.match(month): return err("Month must look like 2026-03")
            w.append("i.period=?"); a.append(month)
        st, t = request.args.get("status"), today().isoformat()
        if st == "overdue": w.append("i.status IN ('unpaid','slip_submitted') AND i.due_date<?"); a.append(t)
        elif st == "open": w.append("i.status IN ('unpaid','slip_submitted')")
        elif st in ("unpaid", "slip_submitted", "paid", "void", "waived"): w.append("i.status=?"); a.append(st)
        elif st == "all": pass
        elif st: return err("Unknown status")
        # v0.8.35: voided invoices are left out of the normal list; find them with status=void (or all), or by their exact number
        elif not re.match(r"^INV-\d{6}-\d+$", (request.args.get("q") or "").strip().upper()): w.append("i.status<>'void'")
        if request.args.get("student_id"):
            if not request.args["student_id"].isdigit(): return err("Bad student id")
            w.append("i.student_id=?"); a.append(int(request.args["student_id"]))
        q = (request.args.get("q") or "").strip()
        if q:
            m = re.match(r"^INV-\d{6}-(\d+)$", q.upper())
            if m: w.append("i.id=?"); a.append(int(m.group(1)))
            else: w.append("(LOWER(COALESCE(u.full_name, i.customer_name)) LIKE ? OR LOWER(i.description) LIKE ?)"); a += ["%" + q.lower() + "%"] * 2
        if request.args.get("revenue_type"):   # v0.8.45
            if not request.args["revenue_type"].isdigit(): return err("Bad revenue type")
            w.append("rt.id=?"); a.append(int(request.args["revenue_type"]))
        lim = min(max(request.args.get("limit", 500, type=int), 1), 5000)   # v0.8.38: the Excel export asks for up to 5000
        sql = INV_SQL + (" WHERE " + " AND ".join(w) if w else "") + " ORDER BY i.period DESC, COALESCE(u.full_name, i.customer_name), i.id LIMIT ?"
        t0 = today()
        return jsonify([shape(r, t0) for r in rows(sql, a + [lim])])

    def slip_row(s, admin):
        d = {k: s[k] for k in ("id", "invoice_id", "amount_mvr", "transfer_date", "reference", "status", "reject_reason", "created_at", "file_name")}
        if admin:
            d.update(reviewed_at=s["reviewed_at"], file_hash=s["file_hash"])
        return d

    @app.get("/api/invoices/<int:iid>")
    @auth("admin", "student", perm="fees")
    def inv_get(iid):
        inv, e = mine_or_admin(iid)
        if e: return e
        admin = g.user["role"] == "admin"
        out = {"invoice": inv,
               "payments": rows("SELECT id,amount_mvr,method,paid_on,reference,receipt_no,reversed_at,reverse_reason,created_at FROM payments WHERE invoice_id=? ORDER BY id", (iid,)),
               "slips": [slip_row(s, admin) for s in rows("SELECT * FROM payment_slips WHERE invoice_id=? ORDER BY id", (iid,))]}
        if admin:
            out["discounts"] = rows("SELECT d.*, u.full_name AS by_name FROM discounts d LEFT JOIN users u ON u.id=d.created_by WHERE d.invoice_id=? ORDER BY d.id", (iid,))
            out["reminders"] = rows("SELECT r.*, u.full_name AS by_name FROM reminders r LEFT JOIN users u ON u.id=r.sent_by WHERE r.invoice_id=? ORDER BY r.id DESC", (iid,))
        else:
            for k in ("created_by", "notes", "student_email", "student_phone"): out["invoice"].pop(k, None)
        return jsonify(out)

    # ---------- admin: change an invoice (discount, void, waive, reopen) ----------
    def reason_of(d):
        r = str(d.get("reason", "")).strip()
        return r[:300] if r else None

    @app.post("/api/invoices/<int:iid>/discount")
    @auth("admin", perm="fees")
    def inv_discount(iid):
        d = body()
        inv = get_invoice(iid)
        if not inv: return err("Invoice not found", 404)
        reason = reason_of(d)
        if not reason: return err("Give a reason for the discount")
        if d.get("kind") not in ("fixed", "percent"): return err("Choose fixed (MVR) or percent")
        try: value = pay.as_int(d.get("value"), "Discount")
        except pay.PayError as x: return money_err(x)
        if d["kind"] == "percent" and value > 100: return err("A percent discount cannot be more than 100")
        if inv["status"] in ("void", "waived"): return err(f"This invoice is {inv['status']}", 409)
        room = inv["amount_mvr"] - inv["discount_mvr"]
        applied = min(calc(d["kind"], value, inv["amount_mvr"]), room)   # never below 0
        if applied <= 0: return err("There is nothing left to discount on this invoice", 409)
        new_disc = inv["discount_mvr"] + applied
        if inv["amount_mvr"] - new_disc < inv["paid_mvr"]:
            return err(f"That would take the amount due below the MVR {inv['paid_mvr']} already paid", 409)
        note = ((inv["discount_note"] + "; ") if inv["discount_note"] else "") + f"-{applied} {reason}"
        db().execute("UPDATE invoices SET discount_mvr=?, amount_due_mvr=?, discount_note=? WHERE id=?", (new_disc, inv["amount_mvr"] - new_disc, note, iid))
        db().execute("INSERT INTO discounts(scope,invoice_id,kind,value,amount_mvr,reason,created_by,created_at) VALUES('invoice',?,?,?,?,?,?,?)",
                     (iid, d["kind"], value, applied, reason, g.user["id"], stamp()))
        P.recompute(iid)
        audit_c("invoice_discount", "invoice", iid, f"-{applied} MVR ({d['kind']} {value}): {reason}"); db().commit()
        return jsonify(applied=applied, invoice=get_invoice(iid))

    # ---------- v0.8.45: revenue types ----------
    def revenue_type(rid, active_only=True):
        try: rid = int(rid)
        except (TypeError, ValueError): return None
        r = one("SELECT * FROM revenue_types WHERE id=?", (rid,))
        return r if r and (r["is_active"] or not active_only) else None

    @app.get("/api/revenue-types")
    @auth("admin", perm="fees")
    def rt_list():
        out = rows("SELECT rt.*, (SELECT COUNT(*) FROM invoices i WHERE i.revenue_type_id=rt.id OR (i.revenue_type_id IS NULL AND i.kind=rt.code)) AS invoices "
                   "FROM revenue_types rt ORDER BY rt.is_active DESC, rt.code IS NULL, rt.name")
        for r in out: r["built_in"] = bool(r["code"])
        return jsonify(out)

    def rt_name(d):
        name = re.sub(r"\s+", " ", str(d.get("name") or "")).strip()
        if not name: return None, err("Give the revenue type a name")
        if len(name) > 60: return None, err("Keep the name under 60 characters")
        return name, None

    def rt_code(d, rid=None):
        """v0.8.64: the registry's Revenue Code (1001, 1002, ...). Optional, unique. Returns (code or None, error response or None)."""
        v = str(d.get("ledger_code") or "").strip()
        if not v: return None, None
        if len(v) > 12 or not re.match(r"^[A-Za-z0-9/\-]+$", v): return None, err("Code: up to 12 letters or digits (like 1003)")
        if one("SELECT 1 x FROM revenue_types WHERE UPPER(ledger_code)=UPPER(?)" + (" AND id<>?" if rid else ""), (v, rid) if rid else (v,)):
            return None, err(f"Another revenue type already has the code {v}", 409)
        return v, None

    @app.post("/api/revenue-types")
    @auth("admin", perm="fees")
    def rt_create():
        name, e_ = rt_name(body())
        if e_: return e_
        code, e_ = rt_code(body())
        if e_: return e_
        if one("SELECT 1 x FROM revenue_types WHERE LOWER(name)=?", (name.lower(),)): return err("There is already a revenue type with that name", 409)
        rid = db().execute("INSERT INTO revenue_types(name,is_active,created_at,ledger_code) VALUES(?,1,?,?)", (name, stamp(), code)).lastrowid
        audit_c("revenue_type_create", "revenue_type", rid, name + (f" ({code})" if code else "")); db().commit()
        return jsonify(id=rid, name=name, ledger_code=code), 201

    @app.patch("/api/revenue-types/<int:rid>")
    @auth("admin", perm="fees")
    def rt_update(rid):
        d, r = body(), revenue_type(rid, active_only=False)
        if not r: return err("Revenue type not found", 404)
        if "name" in d:
            name, e_ = rt_name(d)
            if e_: return e_
            if one("SELECT 1 x FROM revenue_types WHERE LOWER(name)=? AND id<>?", (name.lower(), rid)): return err("There is already a revenue type with that name", 409)
            db().execute("UPDATE revenue_types SET name=? WHERE id=?", (name, rid))
            audit_c("revenue_type_rename", "revenue_type", rid, f"{r['name']} -> {name}")
        if "ledger_code" in d:   # v0.8.64
            code, e_ = rt_code(d, rid)
            if e_: return e_
            db().execute("UPDATE revenue_types SET ledger_code=? WHERE id=?", (code, rid))
            audit_c("revenue_type_code", "revenue_type", rid, f"{r['name']}: code {r['ledger_code'] or '-'} -> {code or '-'}")
        if "is_active" in d:
            on = 1 if d["is_active"] in (True, 1, "1", "true") else 0
            if not on and r["code"]: return err("The built-in types (monthly and registration fees) are used by the portal and cannot be turned off", 409)
            db().execute("UPDATE revenue_types SET is_active=? WHERE id=?", (on, rid))
            audit_c("revenue_type_" + ("on" if on else "off"), "revenue_type", rid, r["name"])
        db().commit()
        return jsonify(ok=True)

    # ---------- v0.8.45: manual invoices (a student, or a customer who is not in the portal) ----------
    @app.post("/api/invoices/manual")
    @auth("admin", perm="fees")
    def inv_manual():
        """Multipart (when a slip is attached) or JSON. Who: student_id, or customer_name (+ customer_phone). What: revenue_type_id, amount_mvr,
        description, invoice_date (its month is the invoice's period), due_date, batch_id (optional, one of the student's batches: then the
        invoice counts for that course/batch in reports, and for the teacher's earnings when the type is Monthly fees), note.
        paid=1 records the payment in the same step (method, paid_on, reference, file, notify), for money already received."""
        d = request.form.to_dict() if request.form else body()
        sid = str(d.get("student_id") or "").strip()
        cname = re.sub(r"\s+", " ", str(d.get("customer_name") or "")).strip()
        cphone = str(d.get("customer_phone") or "").strip()[:30] or None
        if sid and cname: return err("Choose a student or type a customer name, not both")
        if not sid and not cname: return err("Choose a student, or type the customer's name")
        if len(cname) > 100: return err("Keep the customer name under 100 characters")
        st = None
        if sid:
            st = one("SELECT id, full_name FROM users WHERE id=? AND role='student'", (int(sid) if sid.isdigit() else -1,))
            if not st: return err("Student not found", 404)
        rt = revenue_type(d.get("revenue_type_id"))
        if not rt: return err("Choose the revenue type")
        try: amount = pay.as_int(d.get("amount_mvr"))
        except pay.PayError as x: return money_err(x)
        try: idate = dt.date.fromisoformat((d.get("invoice_date") or "").strip() or today().isoformat())
        except ValueError: return err("Enter a real invoice date")
        if idate > today() + dt.timedelta(days=62): return err("The invoice date is too far ahead")
        try: due = dt.date.fromisoformat((d.get("due_date") or "").strip() or idate.isoformat())
        except ValueError: return err("Enter a real due date")
        if due < idate: return err("The due date cannot be before the invoice date")
        course_id = batch_id = None
        if str(d.get("batch_id") or "").strip():
            if not st: return err("A course or batch can only be linked for a student in the portal")
            b = one("SELECT b.id, b.course_id FROM batches b JOIN enrollments e ON e.batch_id=b.id WHERE b.id=? AND e.student_id=?",
                    (int(d["batch_id"]) if str(d["batch_id"]).isdigit() else -1, st["id"]))
            if not b: return err("That student is not in that batch")
            course_id, batch_id = b["course_id"], b["id"]
        desc = re.sub(r"\s+", " ", str(d.get("description") or "")).strip()[:200] or rt["name"]
        paid = str(d.get("paid", "")).lower() in ("1", "true", "on", "yes")
        method, pd, slip = d.get("method") or "bank_transfer", None, None
        if paid:
            if method not in ("bank_transfer", "cash", "other"): return err("Choose how it was paid: bank transfer, cash or other")
            pd, e_ = paid_date(d)
            if e_: return e_
            pamt = str(d.get("paid_amount_mvr") or "").strip() or None
            if pamt:
                try:
                    if pay.as_int(pamt) > amount: return err("The amount paid is more than the invoice")
                except pay.PayError as x: return money_err(x)
            slip, e_ = take_slip()
            if e_: return e_
        try:
            iid = db().execute("INSERT INTO invoices(enrollment_id,student_id,course_id,batch_id,period,description,kind,amount_mvr,discount_mvr,amount_due_mvr,due_date,status,"
                               "notes,created_by,created_at,customer_name,customer_phone,revenue_type_id) VALUES(NULL,?,?,?,?,?,'manual',?,0,?,?,'unpaid',?,?,?,?,?,?)",
                               (st["id"] if st else None, course_id, batch_id, idate.isoformat()[:7], desc, amount, amount, due.isoformat(),
                                (d.get("note") or "").strip()[:300] or None, g.user["id"], stamp(), None if st else cname, None if st else cphone, rt["id"])).lastrowid
            who = st["full_name"] if st else cname + " (not in the portal)"
            audit_c("invoice_manual", "invoice", iid, f"{who}: {rt['name']}, {amount} MVR, {desc}")
            if not paid: tell_invoice(iid)   # v0.8.63
            out, warn = record_paid([get_invoice(iid)], pamt, method, pd, d, slip) if paid else ([], [])
            db().commit()
        except pay.PayError as x:
            db().rollback(); drop_slip(slip)
            return money_err(x)
        except Exception:
            db().rollback(); drop_slip(slip)
            raise
        return jsonify(invoice=get_invoice(iid), payments=out, warnings=warn), 201

    # ---------- v0.8.45: edit an invoice (amount, description, due date, revenue type; name and phone of a customer not in the portal) ----------
    @app.patch("/api/invoices/<int:iid>")
    @auth("admin", perm="fees")
    def inv_edit(iid):
        d = body()
        inv = get_invoice(iid)
        if not inv: return err("Invoice not found", 404)
        if inv["status"] == "void": return err("This invoice is void; reopen it first", 409)
        sets, args, notes = [], [], []
        if "amount_mvr" in d and str(d["amount_mvr"]).strip() != str(inv["amount_mvr"]):
            if inv["status"] == "waived": return err("This invoice is waived; reopen it before changing the amount", 409)
            try: amount = pay.as_int(d["amount_mvr"])
            except pay.PayError as x: return money_err(x)
            if amount < inv["discount_mvr"]: return err(f"The amount cannot be less than the MVR {inv['discount_mvr']} discount on it", 409)
            if amount - inv["discount_mvr"] < inv["paid_mvr"] + inv["waived_mvr"]:
                return err(f"MVR {inv['paid_mvr']} is already paid on this invoice; reverse a payment first to bring it lower", 409)
            if not reason_of(d): return err("Give a reason for changing the amount")
            sets += ["amount_mvr=?", "amount_due_mvr=?"]; args += [amount, amount - inv["discount_mvr"]]
            notes.append(f"amount {inv['amount_mvr']} -> {amount} MVR ({reason_of(d)})")
        if "description" in d:
            desc = re.sub(r"\s+", " ", str(d["description"] or "")).strip()[:200]
            if not desc: return err("The description cannot be empty")
            if desc != inv["description"]: sets.append("description=?"); args.append(desc); notes.append("description")
        if "due_date" in d and d["due_date"] != inv["due_date"]:
            try: due = dt.date.fromisoformat(str(d["due_date"]).strip())
            except ValueError: return err("Enter a real due date")
            sets.append("due_date=?"); args.append(due.isoformat()); notes.append(f"due {inv['due_date']} -> {due.isoformat()}")
        if "revenue_type_id" in d and str(d["revenue_type_id"]) != str(inv["revenue_type"]):
            rt = revenue_type(d["revenue_type_id"])
            if not rt: return err("Choose the revenue type")
            sets.append("revenue_type_id=?"); args.append(rt["id"]); notes.append(f"type {inv['revenue_type_name']} -> {rt['name']}")
        for k, lim in (("customer_name", 100), ("customer_phone", 30)):
            if k in d:
                if not inv["walk_in"]: return err("Name and phone can be changed only for a customer who is not in the portal")
                v = re.sub(r"\s+", " ", str(d[k] or "")).strip()[:lim]
                if k == "customer_name" and not v: return err("The customer name cannot be empty")
                sets.append(f"{k}=?"); args.append(v or None); notes.append(k.replace("_", " "))
        if not sets: return jsonify(invoice=inv, changed=False)
        db().execute(f"UPDATE invoices SET {', '.join(sets)} WHERE id=?", tuple(args) + (iid,))
        P.recompute(iid)
        audit_c("invoice_edit", "invoice", iid, "; ".join(notes)); db().commit()
        return jsonify(invoice=get_invoice(iid), changed=True)

    def invoice_state_change(iid, new_status):
        d = body()
        inv = get_invoice(iid)
        if not inv: return None, None, err("Invoice not found", 404)
        reason = reason_of(d)
        if not reason: return None, None, err("Give a reason")
        return inv, reason, None

    @app.post("/api/invoices/<int:iid>/void")
    @auth("admin", perm="fees")
    def inv_void(iid):
        inv, reason, e = invoice_state_change(iid, "void")
        if e: return e
        if inv["status"] == "void": return err("Already void", 409)
        if inv["paid_mvr"] > 0: return err("This invoice has payments. Reverse them first, or waive the balance instead.", 409)
        if one("SELECT 1 x FROM payment_slips WHERE invoice_id=? AND status='pending'", (iid,)): return err("A slip is waiting for review. Verify or reject it first.", 409)
        held = c.removal_gate("invoice_void", "invoice", iid, f"{inv['number']} · {inv.get('student_name') or ''} · MVR {inv['amount_due_mvr']}", inv["amount_due_mvr"])   # v0.8.77
        if held: return held
        db().execute("UPDATE invoices SET status='void', status_reason=? WHERE id=?", (reason, iid))
        audit_c("invoice_void", "invoice", iid, reason); db().commit()
        return jsonify(invoice=get_invoice(iid))

    @app.post("/api/invoices/<int:iid>/waive")
    @auth("admin", perm="fees")
    def inv_waive(iid):
        inv, reason, e = invoice_state_change(iid, "waived")
        if e: return e
        if inv["status"] not in OPEN or inv["balance"] <= 0: return err("Only an invoice with a balance can be waived", 409)
        if one("SELECT 1 x FROM payment_slips WHERE invoice_id=? AND status='pending'", (iid,)): return err("A slip is waiting for review. Verify or reject it first.", 409)
        held = c.removal_gate("invoice_waive", "invoice", iid, f"{inv['number']} · {inv.get('student_name') or ''} · MVR {inv['balance']} waived", inv["balance"])   # v0.8.77
        if held: return held
        db().execute("UPDATE invoices SET status='waived', waived_mvr=?, status_reason=? WHERE id=?", (inv["balance"], reason, iid))
        audit_c("invoice_waive", "invoice", iid, f"{inv['balance']} MVR: {reason}"); db().commit()
        return jsonify(invoice=get_invoice(iid))

    @app.post("/api/invoices/<int:iid>/reopen")
    @auth("admin", perm="fees")
    def inv_reopen(iid):
        inv, reason, e = invoice_state_change(iid, "unpaid")
        if e: return e
        if inv["status"] not in ("void", "waived"): return err("Only a void or waived invoice can be reopened", 409)
        db().execute("UPDATE invoices SET status='unpaid', waived_mvr=0, status_reason=NULL WHERE id=?", (iid,))
        P.recompute(iid)
        audit_c("invoice_reopen", "invoice", iid, reason); db().commit()
        return jsonify(invoice=get_invoice(iid))

    @app.post("/api/enrollments/<int:eid>/void-open-invoices")
    @auth("admin", perm="fees")
    def void_open(eid):
        """After a student drops: void their unpaid invoices from `from_month` (default: this month) on. Invoices with payments or a waiting slip are left alone."""
        d = body()
        reason = reason_of(d)
        if not reason: return err("Give a reason")
        en = one("SELECT status FROM enrollments WHERE id=?", (eid,))
        if not en: return err("Enrollment not found", 404)
        if en["status"] == "active": return err("This enrollment is still active", 409)
        start = d.get("from_month") or month_of(today())
        if not PERIOD.match(str(start)): return err("From month must look like 2026-03")
        n = 0
        todo = rows("SELECT id, amount_due_mvr FROM invoices WHERE enrollment_id=? AND kind='monthly' AND period>=? AND status='unpaid' AND paid_mvr=0", (eid, start))
        if todo:   # v0.8.77
            who = one("SELECT u.full_name FROM enrollments e JOIN users u ON u.id=e.student_id WHERE e.id=?", (eid,))
            held = c.removal_gate("invoices_void_open", "enrollment", eid, f"{who['full_name'] if who else ''} · {len(todo)} open invoice(s) from {start} · MVR {sum(i['amount_due_mvr'] for i in todo)}",
                                  sum(i["amount_due_mvr"] for i in todo))
            if held: return held
        for i in todo:
            db().execute("UPDATE invoices SET status='void', status_reason=? WHERE id=?", (reason, i["id"]))
            audit_c("invoice_void", "invoice", i["id"], "enrollment dropped: " + reason); n += 1
        db().commit()
        return jsonify(voided=n)

    # ---------- recurring discounts and families ----------
    @app.get("/api/discounts")
    @auth("admin", perm="fees")
    def disc_list():
        return jsonify(rows("SELECT d.*, u.full_name AS student_name, c.name AS course_name, b.code AS batch_code FROM discounts d "
                            "JOIN enrollments e ON e.id=d.enrollment_id JOIN users u ON u.id=e.student_id JOIN batches b ON b.id=e.batch_id "
                            "JOIN courses c ON c.id=b.course_id WHERE d.scope='enrollment' AND d.active=1 ORDER BY d.id DESC"))

    @app.post("/api/discounts")
    @auth("admin", perm="fees")
    def disc_create():
        d = body()
        reason = reason_of(d)
        if not reason: return err("Give a reason for the discount")
        if d.get("kind") not in ("fixed", "percent"): return err("Choose fixed (MVR) or percent")
        try: value = pay.as_int(d.get("value"), "Discount")
        except pay.PayError as x: return money_err(x)
        if d["kind"] == "percent" and value > 100: return err("A percent discount cannot be more than 100")
        if not str(d.get("enrollment_id", "")).isdigit() or not one("SELECT id FROM enrollments WHERE id=?", (d["enrollment_id"],)): return err("Enrollment not found", 404)
        cur = db().execute("INSERT INTO discounts(scope,enrollment_id,kind,value,reason,created_by,created_at) VALUES('enrollment',?,?,?,?,?,?)",
                           (int(d["enrollment_id"]), d["kind"], value, reason, g.user["id"], stamp()))
        audit_c("discount_add", "enrollment", int(d["enrollment_id"]), f"{d['kind']} {value}: {reason}"); db().commit()
        return jsonify(id=cur.lastrowid), 201

    @app.delete("/api/discounts/<int:did>")
    @auth("admin", perm="fees")
    def disc_end(did):
        cur = db().execute("UPDATE discounts SET active=0, ended_by=?, ended_at=? WHERE id=? AND active=1 AND scope='enrollment'", (g.user["id"], stamp(), did))
        if not cur.rowcount: return err("Discount not found", 404)
        audit_c("discount_end", "discount", did); db().commit()
        return jsonify(ok=True)

    def family_full(fid):
        f = one("SELECT * FROM families WHERE id=?", (fid,))
        if f: f["members"] = rows("SELECT m.student_id, m.concession_applies, u.full_name FROM family_members m JOIN users u ON u.id=m.student_id WHERE m.family_id=? ORDER BY u.full_name", (fid,))
        return f

    @app.get("/api/families")
    @auth("admin", perm="fees")
    def fam_list():
        return jsonify([family_full(f["id"]) for f in rows("SELECT id FROM families ORDER BY id DESC")])

    def fam_fields(d, partial=False):
        out = {}
        if "name" in d or not partial:
            if not str(d.get("name", "")).strip(): return None, "Give the family a name"
            out["name"] = str(d["name"]).strip()[:80]
        if "concession_kind" in d or "concession_value" in d or not partial:
            kind, val = d.get("concession_kind") or None, d.get("concession_value", 0) or 0
            try: val = int(val)
            except (TypeError, ValueError): return None, "Concession must be a whole number"
            if val < 0: return None, "Concession cannot be negative"
            if val and kind not in ("fixed", "percent"): return None, "Choose fixed (MVR) or percent for the concession"
            if kind == "percent" and val > 100: return None, "A percent concession cannot be more than 100"
            out.update(concession_kind=kind if val else None, concession_value=val)
        if "concession_reason" in d or not partial: out["concession_reason"] = str(d.get("concession_reason", "") or "").strip()[:200] or None
        return out, None

    @app.post("/api/families")
    @auth("admin", perm="fees")
    def fam_create():
        f, e = fam_fields(body())
        if e: return err(e)
        cur = db().execute("INSERT INTO families(name,concession_kind,concession_value,concession_reason,created_at) VALUES(?,?,?,?,?)",
                           (f["name"], f["concession_kind"], f["concession_value"], f["concession_reason"], stamp()))
        audit_c("family_create", "family", cur.lastrowid, f["name"]); db().commit()
        return jsonify(id=cur.lastrowid), 201

    @app.patch("/api/families/<int:fid>")
    @auth("admin", perm="fees")
    def fam_update(fid):
        if not one("SELECT id FROM families WHERE id=?", (fid,)): return err("Family not found", 404)
        f, e = fam_fields(body(), partial=True)
        if e: return err(e)
        if not f: return err("Nothing to update")
        db().execute(f"UPDATE families SET {','.join(k + '=?' for k in f)} WHERE id=?", (*f.values(), fid))
        audit_c("family_update", "family", fid, ", ".join(f"{k}={v}" for k, v in f.items())); db().commit()
        return jsonify(ok=True)

    @app.post("/api/families/<int:fid>/members")
    @auth("admin", perm="fees")
    def fam_add(fid):
        d = body()
        if not one("SELECT id FROM families WHERE id=?", (fid,)): return err("Family not found", 404)
        if not str(d.get("student_id", "")).isdigit() or not one("SELECT id FROM users WHERE id=? AND role='student'", (d["student_id"],)): return err("Student not found", 404)
        sid = int(d["student_id"])
        if one("SELECT 1 x FROM family_members WHERE student_id=?", (sid,)): return err("This student is already in a family", 409)
        db().execute("INSERT INTO family_members(student_id,family_id,concession_applies) VALUES(?,?,?)", (sid, fid, 0 if d.get("concession_applies") in (0, False) else 1))
        audit_c("family_add_member", "family", fid, f"student {sid}"); db().commit()
        return jsonify(ok=True), 201

    @app.patch("/api/families/<int:fid>/members/<int:sid>")
    @auth("admin", perm="fees")
    def fam_member(fid, sid):
        cur = db().execute("UPDATE family_members SET concession_applies=? WHERE family_id=? AND student_id=?", (0 if body().get("concession_applies") in (0, False) else 1, fid, sid))
        if not cur.rowcount: return err("Member not found", 404)
        audit_c("family_member_concession", "family", fid, f"student {sid}: {body().get('concession_applies')}"); db().commit()
        return jsonify(ok=True)

    @app.delete("/api/families/<int:fid>/members/<int:sid>")
    @auth("admin", perm="fees")
    def fam_remove(fid, sid):
        cur = db().execute("DELETE FROM family_members WHERE family_id=? AND student_id=?", (fid, sid))
        if not cur.rowcount: return err("Member not found", 404)
        audit_c("family_remove_member", "family", fid, f"student {sid}"); db().commit()
        return jsonify(ok=True)

    # ---------- student: my fees ----------
    def bank():
        s = {k: setting(k) for k in ("bank_name", "bank_account_name", "bank_account_number")}
        return {**s, "configured": all(s.values())}

    def open_totals(student_id):
        t = today().isoformat()
        r = one("SELECT COALESCE(SUM(amount_due_mvr-waived_mvr-paid_mvr),0) AS bal, COUNT(*) AS n, MIN(due_date) AS first_due FROM invoices "
                "WHERE student_id=? AND status IN ('unpaid','slip_submitted') AND amount_due_mvr-waived_mvr-paid_mvr>0", (student_id,))
        od = one("SELECT COUNT(*) n FROM invoices WHERE student_id=? AND status IN ('unpaid','slip_submitted') AND amount_due_mvr-waived_mvr-paid_mvr>0 AND due_date<?", (student_id, t))["n"]
        return {"balance_due": r["bal"], "open_count": r["n"], "overdue_count": od, "next_due": r["first_due"]}

    @app.get("/api/my/fees/summary")
    @auth("student", perm="fees")
    def my_fees_summary():
        out = open_totals(g.user["id"])
        fd = app.extensions.get("feedue")   # v0.8.48: what is overdue (total and months) and what falls due in the next few days
        if fd:
            p = fd["dues"](today(), g.user["id"]).get(f"s{g.user['id']}") or {}
            pick = lambda b, kind: b and {k: b[k] for k in ("total", "count", "months", "months_text", "first_due", "days_overdue", "days_left")} | {"text": fd["notice"](b, kind)}
            out["reminder"] = {"window_days": fd["window"](), "overdue": pick(p.get("overdue"), "overdue"), "due_soon": pick(p.get("due_soon"), "due_soon"),
                               "slips_waiting": p.get("slips_waiting", 0)}
        return jsonify(out)

    @app.get("/api/my/fees")
    @auth("student", perm="fees")
    def my_fees():
        uid, t = g.user["id"], today()
        invs = [shape(r, t) for r in rows(INV_SQL + " WHERE i.student_id=? AND i.status!='void' ORDER BY i.period DESC, i.id DESC", (uid,))]
        slips = {}
        for s in rows("SELECT * FROM payment_slips WHERE student_id=? ORDER BY id", (uid,)):
            slips.setdefault(s["invoice_id"], []).append(s)
        for i in invs:
            ss = slips.get(i["id"], [])
            pend = next((s for s in reversed(ss) if s["status"] == "pending"), None)
            last = ss[-1] if ss else None
            i["pending_slip"] = slip_row(pend, False) if pend else None
            i["last_rejection"] = ({"reason": last["reject_reason"], "at": last["reviewed_at"], "amount_mvr": last["amount_mvr"]} if last and last["status"] == "rejected" and not pend else None)
            i["can_upload"] = bool(i["status"] == "unpaid" and i["balance"] > 0)
            for k in ("created_by", "notes", "student_email", "student_phone"): i.pop(k, None)
        pays = rows("SELECT p.id,p.invoice_id,p.amount_mvr,p.method,p.paid_on,p.receipt_no,p.reversed_at,i.period FROM payments p JOIN invoices i ON i.id=p.invoice_id "
                    "WHERE p.student_id=? ORDER BY p.id DESC", (uid,))
        return jsonify(bank=bank(), invoices=invs, payments=pays, summary=open_totals(uid))

    # ---------- slips: upload (student) ----------
    @app.post("/api/invoices/<int:iid>/slips")
    @auth("student", perm="fees")
    def slip_upload(iid):
        inv = get_invoice(iid)
        if not inv or inv["student_id"] != g.user["id"]: return err("Invoice not found", 404)
        n, who = int(now().timestamp()), str(g.user["id"])   # v0.8.57: counted in the database (ratelimit.py)
        if ratelimit.over(db(), "slip", who, app.config["SLIP_LIMIT"], 3600, n): return err("Too many uploads. Please try again in a while or contact the academy.", 429)
        ratelimit.hit(db(), "slip", who, n); db().commit()
        if inv["status"] in ("paid", "void", "waived") or inv["balance"] <= 0: return err("This invoice does not need a payment", 409)
        if one("SELECT 1 x FROM payment_slips WHERE invoice_id=? AND status='pending'", (iid,)): return err("Your earlier slip for this invoice is still waiting to be checked", 409)
        f = request.form
        try: amount = pay.as_int(f.get("amount_mvr"), "The amount you transferred")
        except pay.PayError as x: return money_err(x)
        try: tdate = dt.date.fromisoformat(f.get("transfer_date", ""))
        except ValueError: return err("Enter the date you made the transfer")
        if tdate > today(): return err("The transfer date cannot be in the future")
        if tdate < today() - dt.timedelta(days=365): return err("That transfer date is too old. Contact the academy.")
        try: name, digest, shown = common.save_private(request.files.get("file"), store, "slips")
        except ValueError as x: return err(str(x))
        try:
            cur = db().execute("INSERT INTO payment_slips(invoice_id,student_id,file,file_name,file_hash,amount_mvr,transfer_date,reference,status,created_at) VALUES(?,?,?,?,?,?,?,?,'pending',?)",
                               (iid, g.user["id"], name, shown, digest, amount, tdate.isoformat(), (f.get("reference") or "").strip()[:80] or None, stamp()))
            P.recompute(iid)
            audit_c("slip_upload", "invoice", iid, f"slip {cur.lastrowid}, claimed {amount} MVR")
            c.notify(c.notify_admins_with("fees"), "slip_uploaded", "New payment slip", f"{g.user['full_name']} sent a slip for {amount} MVR.", f"fees:{iid}")   # Session 28
            db().commit()
        except Exception:
            db().rollback()
            store.delete("slips", name)
            raise
        return jsonify(id=cur.lastrowid, invoice=get_invoice(iid)), 201

    @app.get("/api/slips/<int:sid>/file")
    @auth("admin", "student", perm="fees")
    def slip_file(sid):
        s = one("SELECT * FROM payment_slips WHERE id=?", (sid,))
        if not s or (g.user["role"] == "student" and s["student_id"] != g.user["id"]): return err("Slip not found", 404)
        audit_c("view_slip", "slip", sid, g.user["role"]); db().commit()
        return common.file_headers(store.send("slips", s["file"], s["file_name"] or s["file"], as_attachment=True), s["file_name"] or s["file"], attachment=True)

    # ---------- slips: admin queue, verify, reject ----------
    def with_dupes(s):
        s = dict(s)
        s["duplicates"] = [{"slip_id": d["id"], "invoice_number": inv_no({"period": d["period"], "id": d["invoice_id"]}), "student_name": d["student_name"], "status": d["status"]}
                           for d in rows("SELECT s.id, s.invoice_id, s.status, i.period, COALESCE(u.full_name, i.customer_name) AS student_name FROM payment_slips s JOIN invoices i ON i.id=s.invoice_id "
                                         "LEFT JOIN users u ON u.id=s.student_id WHERE s.file_hash=? AND s.id!=? ORDER BY s.id", (s["file_hash"], s["id"]))]
        s["duplicate_verified"] = any(d["status"] == "verified" for d in s["duplicates"])
        return s

    @app.get("/api/slips")
    @auth("admin", perm="fees")
    def slips_list():
        st = request.args.get("status", "pending")
        if st not in ("pending", "verified", "rejected", "reversed", "all"): return err("Unknown status")
        sql = ("SELECT s.*, i.period, i.amount_due_mvr, i.waived_mvr, i.paid_mvr, i.status AS invoice_status, COALESCE(u.full_name, i.customer_name) AS student_name, COALESCE(c.name, i.description) AS course_name, b.code AS batch_code "
               "FROM payment_slips s JOIN invoices i ON i.id=s.invoice_id LEFT JOIN users u ON u.id=s.student_id LEFT JOIN courses c ON c.id=i.course_id LEFT JOIN batches b ON b.id=i.batch_id")
        data = rows(sql + ("" if st == "all" else " WHERE s.status=?") + " ORDER BY s.id DESC LIMIT 300", () if st == "all" else (st,))
        out = []
        for s in data:
            s = with_dupes(s)
            s["invoice_number"] = inv_no({"period": s["period"], "id": s["invoice_id"]})
            s["balance"] = max(s["amount_due_mvr"] - s["waived_mvr"] - s["paid_mvr"], 0)
            s.pop("file", None)
            out.append(s)
        return jsonify(out)

    @app.post("/api/slips/<int:sid>/verify")
    @auth("admin", perm="fees")
    def slip_verify(sid):
        d = body()
        s = one("SELECT * FROM payment_slips WHERE id=?", (sid,))
        if not s: return err("Slip not found", 404)
        if s["status"] != "pending": return err(f"This slip was already {s['status']}", 409)
        dup = with_dupes(s)
        if dup["duplicate_verified"] and not d.get("confirm_duplicate"):
            return jsonify(error="The same file was already accepted on another payment. Check before accepting it again.", needs_confirm=True, duplicates=dup["duplicates"]), 409
        amount = d.get("amount_mvr", s["amount_mvr"])
        cur = db().execute("UPDATE payment_slips SET status='verified', reviewed_by=?, reviewed_at=? WHERE id=? AND status='pending'", (g.user["id"], stamp(), sid))
        if not cur.rowcount: db().rollback(); return err("This slip was already checked", 409)
        try:
            p = P.record(s["invoice_id"], amount, "bank_transfer", d.get("paid_on") or s["transfer_date"], s["reference"], None, sid, g.user["id"])
        except pay.PayError as x:
            db().rollback()
            return money_err(x)
        audit_c("slip_verify", "payment", p["id"], f"slip {sid}, invoice {s['invoice_id']}, {p['amount_mvr']} MVR, {p['receipt_no']}" + (", duplicate confirmed" if dup["duplicates"] else ""))
        c.notify([s["student_id"]], "slip_verified", "Payment received", f"We received {p['amount_mvr']} MVR. Receipt {p['receipt_no']}.", f"fees:{s['invoice_id']}")   # Session 28
        db().commit()
        return jsonify(payment_id=p["id"], receipt_no=p["receipt_no"], invoice=get_invoice(s["invoice_id"]), warnings=[{"duplicate_of": dup["duplicates"]}] if dup["duplicates"] else [])

    @app.post("/api/slips/<int:sid>/reject")
    @auth("admin", perm="fees")
    def slip_reject(sid):
        reason = reason_of(body())
        if not reason: return err("Give a reason so the student knows what to fix")
        cur = db().execute("UPDATE payment_slips SET status='rejected', reject_reason=?, reviewed_by=?, reviewed_at=? WHERE id=? AND status='pending'", (reason, g.user["id"], stamp(), sid))
        if not cur.rowcount:
            s = one("SELECT status FROM payment_slips WHERE id=?", (sid,))
            return err("Slip not found", 404) if not s else err(f"This slip was already {s['status']}", 409)
        P.recompute(one("SELECT invoice_id FROM payment_slips WHERE id=?", (sid,))["invoice_id"])
        audit_c("slip_reject", "slip", sid, reason)
        sl = one("SELECT student_id,invoice_id FROM payment_slips WHERE id=?", (sid,))
        c.notify([sl["student_id"]], "slip_rejected", "Payment slip not accepted", f"Reason: {reason}. Please send a new slip.", f"fees:{sl['invoice_id']}")   # Session 28; link: Session 16
        db().commit()
        return jsonify(ok=True)

    # ---------- payments: manual, list, reverse, receipts ----------
    @app.post("/api/payments")
    @auth("admin", perm="fees")
    def pay_manual():
        d = body()
        if not str(d.get("invoice_id", "")).isdigit(): return err("Choose an invoice")
        if d.get("method") not in ("bank_transfer", "cash", "other"): return err("Choose how it was paid: bank transfer, cash or other")   # 'gateway' is reserved for a future online gateway
        try: p = P.record(int(d["invoice_id"]), d.get("amount_mvr"), d.get("method"), d.get("paid_on"), d.get("reference"), d.get("note"), None, g.user["id"])
        except pay.PayError as x:
            db().rollback()
            return money_err(x)
        audit_c("payment_record", "payment", p["id"], f"invoice {p['invoice_id']}, {p['amount_mvr']} MVR {p['method']}, {p['receipt_no']}"); db().commit()
        return jsonify(payment=p, invoice=get_invoice(p["invoice_id"])), 201

    # ---------- v0.8.43: the office marks invoices paid, with the slip the person sent (WhatsApp, Viber, in person) ----------
    def mark_paid_ids(d):
        raw = d.get("invoice_ids") if d.get("invoice_ids") not in (None, "") else d.get("invoice_id")
        parts = raw if isinstance(raw, list) else str(raw or "").split(",")
        out = []
        for x in parts:
            x = str(x).strip()
            if not x: continue
            if not x.isdigit(): return None
            if int(x) not in out: out.append(int(x))
        return out

    # v0.8.45: the parts of "mark paid" shared with the manual invoice form (which can record the payment in the same step)
    def paid_date(d):
        paid_on = (d.get("paid_on") or "").strip() or today().isoformat()
        try: pd = dt.date.fromisoformat(paid_on)
        except ValueError: return None, err("Enter a real payment date")
        if pd > today(): return None, err("The payment date cannot be in the future")
        return pd, None

    def take_slip():
        f = request.files.get("file")
        if not (f and f.filename): return None, None
        try: return common.save_private(f, store, "slips"), None
        except ValueError as x: return None, err(str(x))

    def drop_slip(slip):
        if slip: store.delete("slips", slip[0])

    def record_paid(invs, amount, method, pd, d, slip):
        """Record the payments (and the verified slip rows) without committing. Raises pay.PayError."""
        out, warn = [], []
        name, digest, shown = slip or (None, None, None)
        for inv in invs:
            amt = amount or inv["balance"]
            slip_id = None
            if name:
                claimed = pay.as_int(amt)
                slip_id = db().execute("INSERT INTO payment_slips(invoice_id,student_id,file,file_name,file_hash,amount_mvr,transfer_date,reference,status,reviewed_by,reviewed_at,created_at) "
                                       "VALUES(?,?,?,?,?,?,?,?,'verified',?,?,?)",
                                       (inv["id"], inv["student_id"], name, shown, digest, claimed, pd.isoformat(), (d.get("reference") or "").strip()[:80] or None,
                                        g.user["id"], stamp(), stamp())).lastrowid
            p = P.record(inv["id"], amt, method, pd.isoformat(), d.get("reference"), d.get("note"), slip_id, g.user["id"])
            audit_c("payment_record", "payment", p["id"], f"invoice {inv['id']}, {p['amount_mvr']} MVR {method}, {p['receipt_no']}, marked paid" + (f", slip {slip_id} attached" if slip_id else ""))
            if one("SELECT 1 x FROM payment_slips WHERE invoice_id=? AND status='pending'", (inv["id"],)):
                warn.append(f"{inv['number']}: the student also sent a slip that is waiting in Slips to check. Reject it there if it is the same payment.")
            if inv["student_id"] and str(d.get("notify", "")).lower() in ("1", "true", "on", "yes"):
                c.notify([inv["student_id"]], "slip_verified", "Payment received", f"We received {p['amount_mvr']} MVR. Receipt {p['receipt_no']}.", f"fees:{inv['id']}")
            out.append(p)
        return out, warn

    @app.post("/api/payments/mark-paid")
    @auth("admin", perm="fees")
    def pay_mark_paid():
        """One or more open invoices paid. Multipart (with an optional `file`, the slip) or JSON. One invoice: `amount_mvr` (default: the
        balance). Several invoices: each is paid in full (one transfer that covered several months). The slip is stored once and shown on
        every payment it covers. The slip rows are saved as already verified, so they never enter the Slips to check queue."""
        d = request.form.to_dict() if request.form else body()
        ids = mark_paid_ids(d)
        if not ids: return err("Choose the invoices that were paid")
        if len(ids) > 24: return err("Mark at most 24 invoices at a time")
        method = d.get("method") or "bank_transfer"
        if method not in ("bank_transfer", "cash", "other"): return err("Choose how it was paid: bank transfer, cash or other")
        amount = str(d.get("amount_mvr") or "").strip() or None
        if amount and len(ids) > 1: return err("With several invoices each is marked paid in full; leave the amount empty")
        invs = []
        for iid in ids:
            inv = get_invoice(iid)
            if not inv: return err(f"Invoice {iid} not found", 404)
            if inv["status"] not in OPEN or inv["balance"] <= 0: return err(f"{inv['number']} ({inv['student_name']}) is {inv['status']}, nothing to pay", 409)
            invs.append(inv)
        pd, e_ = paid_date(d)
        if e_: return e_
        slip, e_ = take_slip()
        if e_: return e_
        try:
            out, warn = record_paid(invs, amount, method, pd, d, slip)
            db().commit()
        except pay.PayError as x:
            db().rollback(); drop_slip(slip)
            return money_err(x)
        except Exception:
            db().rollback(); drop_slip(slip)
            raise
        return jsonify(payments=out, invoices=[get_invoice(i["id"]) for i in invs], total_mvr=sum(p["amount_mvr"] for p in out), warnings=warn), 201

    # ---------- v0.8.67: money paid now for other months (months with no invoice yet included); moving a payment to its real month ----------
    def shift_month(p, n):
        k = int(p[:4]) * 12 + int(p[5:7]) - 1 + n
        return f"{k // 12:04d}-{k % 12 + 1:02d}"

    def month_window():
        cur = month_of(today())
        return shift_month(cur, -23), shift_month(cur, 3)   # two years back, three months ahead (advance payments)

    def month_invoice(eid, month):
        return one("SELECT id, status FROM invoices WHERE enrollment_id=? AND period=? AND status<>'void' ORDER BY id LIMIT 1", (eid, month))

    def invoice_for_month(eid, month, user_id):
        """The enrolment's invoice for that fee month: the existing one, or a new one (made without a 'new invoice' message). -> (invoice, made) or raises ValueError."""
        lo, hi = month_window()
        if not PERIOD.match(month or ""): raise ValueError("Choose fee months like 2026-09")
        if not lo <= month <= hi: raise ValueError(f"{month}: choose a month between {lo} and {hi}")
        ex = month_invoice(eid, month)
        if ex: return get_invoice(ex["id"]), False
        if one("SELECT 1 x FROM invoices WHERE enrollment_id=? AND period=? AND status='void'", (eid, month)):
            raise ValueError(f"{month}: this month's invoice was voided. Record it from Fees > New invoice instead")
        e = one(ENR_SQL + " WHERE e.id=?", (eid,))
        if not e: raise ValueError("Enrolment not found")
        if e["fee"] <= 0: raise ValueError("This course has no monthly fee")
        if after_end(e, month): raise ValueError(f"{month}: the batch's last class was on {e['last_class_date']}, so there is no fee for this month")
        iid = make_invoice(e, month, False, user_id, tell=False)
        if not iid: raise ValueError(f"{month}: could not make the invoice")
        audit_c("invoice_create_for_payment", "invoice", iid, f"{month} for {e['sname']} ({e['cname']} {e['code']}), made to record a payment")
        return get_invoice(iid), True

    @app.get("/api/fees/pay-months")
    @auth("admin", perm="fees")
    def pay_months_get():
        """?student_id= -> the student's enrolments with each fee month of the last 2 years and the next 3 months: paid / waived / open
        (with its balance) / none (no invoice yet: Pay for months makes it). Months before the start date are shown as well, because many
        students attended before they were added to the portal."""
        try: sid = int(request.args.get("student_id") or 0)
        except ValueError: return err("student_id must be a number")
        st = one("SELECT u.id, u.full_name, s.student_code FROM users u LEFT JOIN students s ON s.user_id=u.id WHERE u.id=? AND u.role='student'", (sid,))
        if not st: return err("Student not found", 404)
        lo, hi = month_window(); cur = month_of(today())
        out = []
        for e in rows(ENR_SQL + " WHERE e.student_id=? AND e.status<>'waitlist' ORDER BY e.id", (sid,)):
            invs = {r["period"]: r for r in rows("SELECT id, period, status, amount_due_mvr-waived_mvr AS due, paid_mvr AS paid, amount_due_mvr-waived_mvr-paid_mvr AS balance "
                                               "FROM invoices WHERE enrollment_id=? AND kind='monthly' AND status<>'void' ORDER BY id", (e["eid"],)) if r["period"] not in ("REG-FEE",)}
            start = min([enrolled_month(e["enrolled_at"]), cur] + [p for p in invs if PERIOD.match(p)])
            due0 = max(0, e["fee"] - discount_for(e["eid"], e["student_id"], e["fee"])[0])   # what a new invoice would ask for
            m, months = max(lo, shift_month(start, -6)), []
            while m <= hi:
                r = invs.get(m)
                state = ("none" if not r else "waived" if r["status"] == "waived" else "paid" if r["balance"] <= 0 else "open")
                months.append({"month": m, "state": state, "invoice_id": r["id"] if r else None, "number": inv_no({"id": r["id"], "period": m}) if r else None,
                               "due": r["due"] if r else due0, "paid": r["paid"] if r else 0, "balance": max(0, r["balance"]) if r else due0,
                               "before_start": m < enrolled_month(e["enrolled_at"]), "future": m > cur,
                               "after_end": not r and after_end(e, m)})   # v0.8.82: no invoice can be made for it
                m = shift_month(m, 1)
            out.append({"enrollment_id": e["eid"], "course": e["cname"] + (f" {e['level']}" if e["level"] else ""), "batch": e["code"], "status": e["estatus"],
                        "fee": e["fee"], "start_month": enrolled_month(e["enrolled_at"]), "last_class_date": e["last_class_date"], "months": months})
        return jsonify(student=st, enrolments=out, this_month=cur)

    @app.post("/api/fees/pay-months")
    @auth("admin", perm="fees")
    def pay_months_post():
        """One payment that covered several fee months of one enrolment. Multipart (optional `file`, the slip) or JSON:
        enrollment_id, months ("2026-09,2026-10"), method, paid_on, reference, note, notify; amount_mvr only with a single month (a part payment).
        A month with no invoice gets one (no 'new invoice' message), then every month is paid in full, as Mark paid does, in one step:
        if any month cannot be paid, nothing is saved."""
        d = request.form.to_dict() if request.form else body()
        try: eid = int(d.get("enrollment_id") or 0)
        except (TypeError, ValueError): return err("Choose the course and batch")
        if not one("SELECT 1 x FROM enrollments WHERE id=? AND status<>'waitlist'", (eid,)): return err("Enrolment not found", 404)
        raw = d.get("months") or ""
        months = sorted({m.strip() for m in (raw if isinstance(raw, list) else str(raw).split(",")) if m.strip()})
        if not months: return err("Tick the months this payment was for")
        if len(months) > 24: return err("Choose at most 24 months at a time")
        method = d.get("method") or "bank_transfer"
        if method not in ("bank_transfer", "cash", "other"): return err("Choose how it was paid: bank transfer, cash or other")
        amount = str(d.get("amount_mvr") or "").strip() or None
        if amount and len(months) > 1: return err("With several months each is paid in full; leave the amount empty")
        pd, e_ = paid_date(d)
        if e_: return e_
        made, invs = [], []
        try:
            for m in months:
                inv, new = invoice_for_month(eid, m, g.user["id"])
                if new: made.append(m)
                if inv["status"] not in OPEN or inv["balance"] <= 0:
                    raise ValueError(f"{fxmon(m)} is already {'waived' if inv['status'] == 'waived' else 'paid'} ({inv['number']})")
                invs.append(inv)
        except ValueError as x:
            db().rollback(); return err(str(x), 409)
        slip, e_ = take_slip()
        if e_: db().rollback(); return e_
        try:
            out, warn = record_paid(invs, amount, method, pd, d, slip)
            audit_c("pay_months", "enrollment", eid, f"{', '.join(months)}: {sum(p['amount_mvr'] for p in out)} MVR {method}, paid {pd.isoformat()}"
                    + (f"; invoices made for {', '.join(made)}" if made else ""))
            db().commit()
        except pay.PayError as x:
            db().rollback(); drop_slip(slip); return money_err(x)
        except Exception:
            db().rollback(); drop_slip(slip); raise
        return jsonify(payments=out, invoices=[get_invoice(i["id"]) for i in invs], made=made, total_mvr=sum(p["amount_mvr"] for p in out), warnings=warn), 201

    @app.post("/api/payments/<int:pid>/move")
    @auth("admin", perm="fees")
    def pay_move(pid):
        """A payment recorded on the wrong fee month (for example on November, but it was for September) is moved to that month's invoice of the
        same enrolment, made if missing. The receipt number, amount and date paid stay; both invoices are worked out again. Needs a reason."""
        d = body()
        p = one("SELECT p.*, i.enrollment_id, i.period, i.kind FROM payments p JOIN invoices i ON i.id=p.invoice_id WHERE p.id=?", (pid,))
        if not p: return err("Payment not found", 404)
        if p["reversed_at"]: return err("A reversed payment cannot be moved", 409)
        if p["kind"] != "monthly" or not p["enrollment_id"]: return err("Only a monthly fee payment can be moved to another month", 409)
        reason = " ".join(str(d.get("reason") or "").split())[:200]
        if len(reason) < 3: return err("Write why it is moved (at least 3 letters)")
        month = str(d.get("month") or "").strip()
        if month == p["period"]: return err("It is already on that month")
        try: inv, new = invoice_for_month(p["enrollment_id"], month, g.user["id"])
        except ValueError as x: db().rollback(); return err(str(x), 409)
        if inv["status"] not in OPEN or inv["balance"] < p["amount_mvr"]:
            db().rollback()
            return err(f"{fxmon(month)} has only MVR {max(inv['balance'], 0)} left to pay, less than this payment (MVR {p['amount_mvr']})" if inv["status"] in OPEN
                       else f"{fxmon(month)} is already {inv['status']} ({inv['number']})", 409)
        db().execute("UPDATE payments SET invoice_id=? WHERE id=?", (inv["id"], pid))
        if p["slip_id"]: db().execute("UPDATE payment_slips SET invoice_id=? WHERE id=?", (inv["id"], p["slip_id"]))
        P.recompute(p["invoice_id"]); P.recompute(inv["id"])
        audit_c("payment_move", "payment", pid, f"{p['receipt_no']} MVR {p['amount_mvr']}: {p['period']} -> {month}" + (" (invoice made)" if new else "") + f". {reason}",
                old=p["period"], new=month)
        db().commit()
        return jsonify(ok=True, payment_id=pid, from_month=p["period"], to_month=month, invoice=get_invoice(inv["id"]), old_invoice=get_invoice(p["invoice_id"]), made=new)

    def fxmon(m):
        return f"{MONTHS[int(m[5:7]) - 1]} {m[:4]}" if PERIOD.match(m or "") else m

    @app.get("/api/fees/status-grid")
    @auth("admin", perm="fees")
    def fee_grid():
        """v0.8.53: batch by batch, each student's fee for each month: paid / part paid / slip sent / unpaid / overdue / waived.
        ?end=YYYY-MM (default: this month, or the latest month with an invoice if that is later) &months=1..24 or "all" (default 6; "all" = every
        month from the first to the last batch invoice) &batch_id= &q= (student name). Void invoices are left out. `available` lists every month
        that has a batch invoice (for the Fee month filter)."""
        r = grid_data(request.args)
        return err(r) if isinstance(r, str) else jsonify(r)

    def grid_data(a):
        """The grid as a dict, or an error message (str)."""
        # v0.8.72: which months have batch invoices at all (same batch / name filter). Invoices made ahead (January's fees made in December)
        # are included, so the grid can reach them.
        fw, fargs = ["i.batch_id IS NOT NULL", "i.status<>'void'", "i.kind<>'registration'", "i.period IS NOT NULL"], []
        if a.get("batch_id", "").isdigit(): fw.append("i.batch_id=?"); fargs.append(int(a["batch_id"]))
        if a.get("q"): fw.append("LOWER(COALESCE(u.full_name, i.customer_name, '')) LIKE ?"); fargs.append("%" + a["q"].strip().lower()[:60] + "%")
        available = sorted(r["period"] for r in rows("SELECT DISTINCT i.period FROM invoices i LEFT JOIN users u ON u.id=i.student_id WHERE "
                                                   + " AND ".join(fw), fargs) if PERIOD.match(r["period"] or ""))
        idx = lambda m: int(m[:4]) * 12 + int(m[5:7]) - 1
        mon = lambda k: f"{k // 12:04d}-{k % 12 + 1:02d}"
        if (a.get("months") or "") == "all":
            if a.get("end") and not PERIOD.match(a["end"]): return "Month must look like 2026-03"
            hi = idx(a["end"]) if a.get("end") else idx(max(available[-1], month_of(today()))) if available else idx(month_of(today()))
            lo = idx(available[0]) if available and idx(available[0]) <= hi else hi
            lo = max(lo, hi - 59)   # at most five years in one view
            months = [mon(k) for k in range(lo, hi + 1)]
        else:
            end = a.get("end") or max([month_of(today())] + available[-1:])
            if not PERIOD.match(end): return "Month must look like 2026-03"
            try: n = max(1, min(24, int(a.get("months") or 6)))
            except ValueError: return "months must be a number"
            months = [mon(k) for k in range(idx(end) - n + 1, idx(end) + 1)]
        n = len(months)
        # v0.8.75: the registration fee as well as the monthly fees. Monthly fees (and hand-made invoices of the type Monthly fees) fill the
        # month columns; after the months, each batch gets a Registration fee column. Other fee types (books...) are not on the grid; they
        # stay in "Other invoices" under it. The `extras` list leaves room for more columns later.
        bfilter = a.get("batch_id", "").isdigit()
        w = [f"(i.period IN ({','.join('?' * n)}) OR i.kind='registration' OR rt.code='registration')", "i.status<>'void'"]
        args = list(months)
        if bfilter: w.append("i.batch_id=?"); args.append(int(a["batch_id"]))
        else: w.append("i.batch_id IS NOT NULL")
        if a.get("q"): w.append("LOWER(COALESCE(u.full_name, i.customer_name, '')) LIKE ?"); args.append("%" + a["q"].strip().lower()[:60] + "%")
        rs = rows("SELECT i.id, i.period, i.kind, i.status, i.due_date, i.amount_due_mvr-i.waived_mvr AS due, i.paid_mvr AS paid, i.amount_due_mvr-i.waived_mvr-i.paid_mvr AS balance, "
                  "i.batch_id, b.code AS batch_code, c.name AS course_name, u.id AS student_id, COALESCE(u.full_name, i.customer_name) AS full_name, s.student_code, "
                  "rt.id AS rt_id, rt.code AS rt_code, rt.name AS rt_name, "
                  "(SELECT MAX(p.paid_on) FROM payments p WHERE p.invoice_id=i.id AND p.reversed_at IS NULL) AS paid_on, "
                  "(SELECT COUNT(*) FROM payments p WHERE p.invoice_id=i.id AND p.reversed_at IS NULL AND p.slip_id IS NULL AND p.no_slip_at IS NULL "
                  "AND p.method IN ('bank_transfer','other')) AS noslip "   # v0.8.81: paid without a slip
                  "FROM invoices i LEFT JOIN batches b ON b.id=i.batch_id LEFT JOIN courses c ON c.id=b.course_id LEFT JOIN users u ON u.id=i.student_id "
                  "LEFT JOIN students s ON s.user_id=i.student_id" + RT_JOIN + " WHERE " + " AND ".join(w)
                  + " ORDER BY c.name, b.code, full_name, i.period, i.id", args)
        t = today().isoformat()
        mset = set(months)
        def col(r):
            code = r["rt_code"] or r["kind"]
            if r["kind"] == "registration" or code == "registration": return "reg", "Registration fee"
            if r["kind"] == "monthly" or code == "monthly": return (r["period"], None) if r["period"] in mset else (None, None)
            return None, None   # other fee types are not on the grid
        keyed = [(r, *col(r)) for r in rs]
        # a registration fee shows when the student is already in that batch's grid, or it is still to pay, or it fell due in the months shown
        seen = {(r["batch_id"], r["student_id"] or r["full_name"]) for r, k, _ in keyed if k and k != "reg"}
        keep = lambda r, k: k and (k != "reg" or (r["batch_id"], r["student_id"] or r["full_name"]) in seen or r["balance"] > 0 or (r["due_date"] or "")[:7] in mset)
        out, order = {}, ["paid", "waived", "slip", "partial", "unpaid", "overdue"]
        for r, k, label in keyed:
            if not keep(r, k): continue
            st = ("waived" if r["status"] == "waived" else "paid" if r["balance"] <= 0 else "slip" if r["status"] == "slip_submitted"
                  else "partial" if r["paid"] > 0 else "overdue" if r["due_date"] < t else "unpaid")
            bid = r["batch_id"]
            b = out.setdefault(bid, {"batch_id": bid, "name": f"{r['course_name']} {r['batch_code']}", "students": {},
                                     "months": {m: {"due": 0, "collected": 0, "outstanding": 0} for m in months}, "extras": []})
            if label and k not in b["months"]:
                b["extras"].append({"key": k, "label": label}); b["months"][k] = {"due": 0, "collected": 0, "outstanding": 0}
            p = b["students"].setdefault(r["student_id"] or "c:" + (r["full_name"] or ""), {"student_id": r["student_id"], "name": r["full_name"] or "", "student_code": r["student_code"], "cells": {}})
            cell = p["cells"].get(k)
            if cell:   # two invoices in one column (rare): add them up, keep the worse state
                cell.update(due=cell["due"] + r["due"], paid=cell["paid"] + r["paid"], balance=cell["balance"] + max(r["balance"], 0), n=cell.get("n", 1) + 1,
                            status=max(cell["status"], st, key=order.index), id=cell["id"] if cell["balance"] > 0 else r["id"],
                            paid_on=max(filter(None, [cell["paid_on"], r["paid_on"]]), default=None), noslip=cell.get("noslip") or bool(r["noslip"]))
            else:
                p["cells"][k] = {"id": r["id"], "status": st, "due": r["due"], "paid": r["paid"], "balance": max(r["balance"], 0), "due_date": r["due_date"], "paid_on": r["paid_on"],
                                 "noslip": bool(r["noslip"])}
            mm = b["months"][k]; mm["due"] += r["due"]; mm["collected"] += r["paid"]; mm["outstanding"] += max(r["balance"], 0)
        for b in out.values():   # Registration first, then the other types by name
            b["extras"].sort(key=lambda e: (e["key"] != "reg", e["label"].lower()))
        # v0.8.64: the registry's payment-history extras: how many months each student is behind (all their overdue fees in that batch, not
        # only the months shown), the office's comment, and paid / not paid counts per month
        late = {(r["student_id"], r["batch_id"]): r for r in rows(
            "SELECT i.student_id, i.batch_id, COUNT(*) AS n, SUM(i.amount_due_mvr-i.waived_mvr-i.paid_mvr) AS owed, MIN(i.period) AS since FROM invoices i "
            "WHERE i.batch_id IS NOT NULL AND i.student_id IS NOT NULL AND i.kind<>'registration' AND i.status IN ('unpaid','slip_submitted') "
            "AND i.amount_due_mvr-i.waived_mvr-i.paid_mvr>0 AND i.due_date<? GROUP BY i.student_id, i.batch_id", (t,))}
        notes = {(r["student_id"], r["batch_id"]): r for r in rows("SELECT n.student_id, n.batch_id, n.note, n.updated_at, u.full_name AS by_name FROM fee_notes n "
                                                                  "LEFT JOIN users u ON u.id=n.updated_by")}
        batches = []
        for b in out.values():
            b["students"] = sorted(b["students"].values(), key=lambda x: x["name"].lower())
            for p in b["students"]:
                lt, nt = late.get((p["student_id"], b["batch_id"])), notes.get((p["student_id"], b["batch_id"]))
                p["months_late"], p["owed_late"], p["late_since"] = (lt["n"], int(lt["owed"]), lt["since"]) if lt else (0, 0, None)
                p["note"], p["note_at"], p["note_by"] = (nt["note"], nt["updated_at"], nt["by_name"]) if nt else (None, None, None)
            b["counts"] = {}
            for m in months + [e["key"] for e in b["extras"]]:
                cells = [p["cells"][m] for p in b["students"] if m in p["cells"]]
                b["counts"][m] = {"paid": sum(1 for x in cells if x["status"] in ("paid", "waived")), "not_paid": sum(1 for x in cells if x["status"] in ("unpaid", "overdue", "partial", "slip"))}
            batches.append(b)
        return {"months": months, "batches": batches, "available": available}

    @app.put("/api/fees/notes")
    @auth("admin", perm="fees")
    def fee_note_put():
        """v0.8.64: the office's comment on a student's fees in one batch, like the registry's Comments column. An empty note removes it."""
        d = body()
        try: sid, bid = int(d.get("student_id")), int(d.get("batch_id"))
        except (TypeError, ValueError): return err("Choose the student and the batch")
        if not one("SELECT 1 x FROM enrollments WHERE student_id=? AND batch_id=?", (sid, bid)) and not one("SELECT 1 x FROM invoices WHERE student_id=? AND batch_id=?", (sid, bid)):
            return err("That student is not in that batch", 404)
        note = re.sub(r"\s+", " ", str(d.get("note") or "")).strip()
        if len(note) > 200: return err("Keep the comment under 200 characters")
        old = one("SELECT note FROM fee_notes WHERE student_id=? AND batch_id=?", (sid, bid))
        if not note:
            db().execute("DELETE FROM fee_notes WHERE student_id=? AND batch_id=?", (sid, bid))
        elif old:
            db().execute("UPDATE fee_notes SET note=?, updated_by=?, updated_at=? WHERE student_id=? AND batch_id=?", (note, g.user["id"], stamp(), sid, bid))
        else:
            db().execute("INSERT INTO fee_notes(student_id,batch_id,note,updated_by,updated_at) VALUES(?,?,?,?,?)", (sid, bid, note, g.user["id"], stamp()))
        if (old["note"] if old else "") != note:
            audit_c("fee_note", "user", sid, f"batch {bid}: {note or '(removed)'}", old=old["note"] if old else None, new=note or None)
        db().commit()
        return jsonify(ok=True, note=note or None)

    GRID_WORDS = {"paid": "Paid", "waived": "Waived", "slip": "Slip sent", "partial": "Part paid", "unpaid": "Not paid", "overdue": "Not paid"}
    GRID_FILLS = {"paid": "D9EAD3", "waived": "E7E6E6", "slip": "FFF2CC", "partial": "FCE5CD", "unpaid": "F4CCCC", "overdue": "EA9999"}

    def grid_sheets(wb, g_):
        """v0.8.64: one sheet per batch in the registry's "Student Payment History" layout: Student ID | Name | months | Months late | Comments,
        then Total Number of Students / Total Paid / Total Not Paid."""
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter as L
        import excelio as X
        lab = lambda m: MONTHS[int(m[5:]) - 1] + ("" if len({x[:4] for x in g_["months"]}) == 1 else " " + m[:4])
        used = set()
        for b in g_["batches"]:
            name = re.sub(r"[\[\]:*?/\\]", "-", "Payments " + b["name"])[:31]
            k = 2
            while name in used: name = name[:28] + f" {k}"; k += 1
            used.add(name)
            ws = wb.create_sheet(name)
            ws["A1"] = X.csv_safe(b["name"].upper()); ws["A1"].font = Font(bold=True, size=13)
            cols = g_["months"] + [e["key"] for e in b.get("extras", [])]   # v0.8.75: then the Registration fee
            name_of = {e["key"]: e["label"] for e in b.get("extras", [])}
            head = ["Student ID", "Name"] + [name_of.get(m) or lab(m) for m in cols] + ["Months late", "Comments"]
            for j, h in enumerate(head, 1):
                c_ = ws.cell(row=2, column=j, value=h); c_.font = Font(bold=True, color="FFFFFF"); c_.fill = PatternFill("solid", fgColor=X.HEAD_FILL)
            r = 3
            for p in b["students"]:
                ws.cell(row=r, column=1, value=p["student_code"] or "").number_format = "@"
                ws.cell(row=r, column=2, value=X.csv_safe(p["name"]))
                for j, m in enumerate(cols, 3):
                    x = p["cells"].get(m)
                    if not x: continue
                    c_ = ws.cell(row=r, column=j, value=GRID_WORDS[x["status"]]); c_.fill = PatternFill("solid", fgColor=GRID_FILLS[x["status"]])
                    c_.alignment = Alignment(horizontal="center")
                ws.cell(row=r, column=len(cols) + 3, value=p.get("months_late") or "")
                ws.cell(row=r, column=len(cols) + 4, value=X.csv_safe(p.get("note") or ""))
                r += 1
            ws.cell(row=r, column=1, value="Total Number of Students").font = Font(bold=True); ws.cell(row=r, column=3, value=len(b["students"])); r += 1
            for label, src, key in (("Total Paid", "counts", "paid"), ("Total Not Paid", "counts", "not_paid"), ("Collected (MVR)", "months", "collected"), ("Still to pay (MVR)", "months", "outstanding")):
                ws.cell(row=r, column=2, value=label).font = Font(bold=True)
                for j, m in enumerate(cols, 3): ws.cell(row=r, column=j, value=b[src][m][key])
                r += 1
            ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 15, 28
            for j, m in enumerate(cols, 3): ws.column_dimensions[L(j)].width = 10 if m in g_["months"] else 16
            ws.column_dimensions[L(len(cols) + 3)].width = 11; ws.column_dimensions[L(len(cols) + 4)].width = 34
            ws.freeze_panes = "C3"

    @app.get("/api/fees/status-grid.xlsx")
    @auth("admin", perm="fees")
    def fee_grid_xlsx():   # v0.8.64: the grid as shown, as Excel, one sheet per batch (the registry's payment history sheets)
        import io as _io
        from openpyxl import Workbook
        import excelio as X
        j = grid_data(request.args)
        if isinstance(j, str): return err(j)
        wb = Workbook(); wb.remove(wb.active)
        grid_sheets(wb, j)
        if not j["batches"]: wb.create_sheet("Payments")["A1"] = "No fees for these months."
        out = _io.BytesIO(); wb.save(out)
        audit_c("export_fee_grid_xlsx", "report", None, f"{j['months'][0]} to {j['months'][-1]}"); db().commit()
        return X.send_xlsx(out.getvalue(), f"payment-history-{j['months'][-1]}")

    def registry_grid(wb, year):
        """Used by Finance -> Download the registry: the payment history of every batch for the year, January to this month."""
        t = today()
        end = f"{year}-12" if year < t.year else month_of(t)
        n = 12 if year < t.year else t.month
        if year > t.year: return
        g_ = grid_data({"end": end, "months": str(n)})
        if isinstance(g_, dict): grid_sheets(wb, g_)
    app.extensions["fee_grid_sheets"] = registry_grid

    @app.get("/api/fees/status-grid.pdf")
    @auth("admin", perm="fees")
    def fee_grid_pdf():   # v0.8.54: the same grid, as a PDF (same filters)
        import reportpdf as R
        r = fee_grid()
        if isinstance(r, tuple): return r
        j = r.get_json()
        lab = app.extensions["feedue"]["month_label"]
        months = j["months"]
        blocks = [("note", R.grid_legend())]
        # v0.8.75: the months, then the Registration fee column (each batch's `extras`)
        allc = lambda b: months + [e["key"] for e in b["extras"]]
        tot = lambda k: sum(b["months"][c_][k] for b in j["batches"] for c_ in allc(b))
        blocks.insert(0, ("stats", [("Batches", len(j["batches"])), ("Students", sum(len(b["students"]) for b in j["batches"])),
                                    ("Due (MVR)", tot("due")), ("Collected (MVR)", tot("collected")), ("Still to pay (MVR)", tot("outstanding"))]))
        for b in j["batches"]:
            name_of = {e["key"]: e["label"] for e in b["extras"]}
            cl = lambda k: name_of.get(k) or lab(k)
            people = [(p["name"], p["student_code"], {cl(k): c for k, c in p["cells"].items()}) for p in b["students"]]
            parts = [months[k:k + 12] for k in range(0, len(months), 12)]   # v0.8.72: "all months" can be long; 12 months per table fit the page
            ex = [e["key"] for e in b["extras"]]
            if ex and len(parts[-1]) + len(ex) > 14: parts.append([])        # no room left: the registration fee gets a table of its own
            for i_, ms in enumerate(parts):
                cs = ms + (ex if i_ == len(parts) - 1 else [])
                if not cs: continue
                title = b["name"] if len(parts) == 1 else f"{b['name']} · " + (f"{lab(ms[0])} to {lab(ms[-1])}" if ms else "registration fee")
                blocks.append(("grid", title, [cl(k) for k in cs], people, {cl(k): b["months"][k] for k in cs}))
        if not j["batches"]: blocks.append(("note", "No fees for these months."))
        a_ = request.args
        sub = f"{lab(months[0])} to {lab(months[-1])}" if len(months) > 1 else lab(months[0])
        if a_.get("q"): sub += f" · student: {a_['q']}"
        audit_c("export_fee_grid_pdf", "report", None, sub); db().commit()
        return app.extensions["pdf"]("Fee status by batch", blocks, f"fee-status-{months[-1]}", subtitle=sub)

    @app.get("/api/payments")
    @auth("admin", perm="fees")
    def pay_list():
        w, a = [], []
        if request.args.get("month"):
            m = request.args["month"]
            if not PERIOD.match(m): return err("Month must look like 2026-03")
            w += ["p.paid_on>=?", "p.paid_on<?"]; a += [m + "-01", next_month_start(m).isoformat()]
        if request.args.get("invoice_id", "").isdigit(): w.append("p.invoice_id=?"); a.append(int(request.args["invoice_id"]))
        # v0.8.52: by batch ("none" = invoices with no batch), by fee month (the invoice's month), by student name
        bid = request.args.get("batch_id", "")
        if bid == "none": w.append("i.batch_id IS NULL")
        elif bid.isdigit(): w.append("i.batch_id=?"); a.append(int(bid))
        if request.args.get("period"):
            if not PERIOD.match(request.args["period"]): return err("Month must look like 2026-03")
            w.append("i.period=?"); a.append(request.args["period"])
        if request.args.get("q"):
            w.append("LOWER(COALESCE(u.full_name, i.customer_name, '')) LIKE ?"); a.append("%" + request.args["q"].strip().lower()[:60] + "%")
        sql = ("SELECT p.*, i.period, i.description, i.batch_id, i.kind AS invoice_kind, i.enrollment_id, COALESCE(u.full_name, i.customer_name) AS student_name, s.file_name AS slip_file_name, rt.name AS revenue_type_name, "
               "c.name AS course_name, b.code AS batch_code, st.student_code "
               "FROM payments p JOIN invoices i ON i.id=p.invoice_id LEFT JOIN users u ON u.id=p.student_id" + RT_JOIN +
               " LEFT JOIN courses c ON c.id=i.course_id LEFT JOIN batches b ON b.id=i.batch_id LEFT JOIN students st ON st.user_id=p.student_id"
               " LEFT JOIN payment_slips s ON s.id=p.slip_id"
               + (" WHERE " + " AND ".join(w) if w else "") + " ORDER BY p.id DESC LIMIT 500")
        out = rows(sql, a)
        for p in out:
            p["invoice_number"] = inv_no({"period": p["period"], "id": p["invoice_id"]})
            p["needs_slip"] = needs_slip(p)   # v0.8.81
        return jsonify(out)

    # ---------- v0.8.81: payments recorded without a slip: listed in Record payment, a slip can be attached later ----------
    SLIP_METHODS = ("bank_transfer", "other")   # cash has no bank slip; it is listed only when asked (include_cash=1)

    def needs_slip(p, cash=False):
        return bool(not p["reversed_at"] and not p["slip_id"] and not p.get("no_slip_at") and (p["method"] in SLIP_METHODS or (cash and p["method"] == "cash")))

    @app.get("/api/payments/missing-slips")
    @auth("admin", perm="fees")
    def pay_missing_slips():
        """Payments still without a slip: not reversed, no slip attached, not marked "no slip needed". Bank transfers and "other" by default;
        include_cash=1 adds cash. &batch_id= ("none" = no batch) &q= (student name). Newest payment first."""
        a = request.args
        methods = SLIP_METHODS + (("cash",) if a.get("include_cash") in ("1", "true") else ())
        w = ["p.reversed_at IS NULL", "p.slip_id IS NULL", "p.no_slip_at IS NULL", f"p.method IN ({','.join('?' * len(methods))})"]
        args = list(methods)
        bid = a.get("batch_id", "")
        if bid == "none": w.append("i.batch_id IS NULL")
        elif bid.isdigit(): w.append("i.batch_id=?"); args.append(int(bid))
        if a.get("q"): w.append("LOWER(COALESCE(u.full_name, i.customer_name, '')) LIKE ?"); args.append("%" + a["q"].strip().lower()[:60] + "%")
        rs = rows("SELECT p.id, p.invoice_id, p.amount_mvr, p.method, p.paid_on, p.reference, p.receipt_no, p.created_at, i.period, i.kind AS invoice_kind, i.description, "
                  "COALESCE(u.full_name, i.customer_name) AS student_name, st.student_code, c.name AS course_name, b.code AS batch_code, rb.full_name AS recorded_by_name "
                  "FROM payments p JOIN invoices i ON i.id=p.invoice_id LEFT JOIN users u ON u.id=p.student_id LEFT JOIN students st ON st.user_id=p.student_id "
                  "LEFT JOIN courses c ON c.id=i.course_id LEFT JOIN batches b ON b.id=i.batch_id LEFT JOIN users rb ON rb.id=p.recorded_by "
                  "WHERE " + " AND ".join(w) + " ORDER BY p.paid_on DESC, p.id DESC LIMIT 500", args)
        for p in rs: p["invoice_number"] = inv_no({"period": p["period"], "id": p["invoice_id"]})
        cash = one("SELECT COUNT(*) AS n FROM payments WHERE reversed_at IS NULL AND slip_id IS NULL AND no_slip_at IS NULL AND method='cash'")["n"]
        return jsonify(payments=rs, total=len(rs), cash_without_slip=cash)

    @app.post("/api/payments/slip")
    @auth("admin", perm="fees")
    def pay_attach_slip():
        """Attach a slip to payments recorded without one. Multipart: `file` and `payment_ids` (one, or several that the same transfer
        covered; at most 24). The file is stored once; each payment gets its own verified slip row, as when the slip is attached while
        marking paid, so it never enters Slips to check."""
        d = request.form.to_dict() if request.form else body()
        ids = []
        for x in str(d.get("payment_ids") or d.get("payment_id") or "").split(","):
            x = x.strip()
            if not x: continue
            if not x.isdigit(): return err("Choose the payments")
            if int(x) not in ids: ids.append(int(x))
        if not ids: return err("Choose the payments")
        if len(ids) > 24: return err("Attach a slip to at most 24 payments at a time")
        ps = []
        for pid in ids:
            p = one("SELECT p.*, COALESCE(u.full_name, i.customer_name) AS student_name FROM payments p JOIN invoices i ON i.id=p.invoice_id LEFT JOIN users u ON u.id=p.student_id WHERE p.id=?", (pid,))
            if not p: return err(f"Payment {pid} not found", 404)
            if p["reversed_at"]: return err(f"{p['receipt_no']} was reversed", 409)
            if p["slip_id"]: return err(f"{p['receipt_no']} ({p['student_name']}) already has a slip", 409)
            ps.append(p)
        f = request.files.get("file")
        if not (f and f.filename): return err("Choose the slip file (PDF, JPG or PNG)")
        slip, e_ = take_slip()
        if e_: return e_
        name, digest, shown = slip
        try:
            others = rows("SELECT s.id, s.invoice_id, i.period, COALESCE(u.full_name, i.customer_name) AS student_name FROM payment_slips s JOIN invoices i ON i.id=s.invoice_id "
                          "LEFT JOIN users u ON u.id=s.student_id WHERE s.file_hash=? AND s.status='verified'", (digest,))
            out = []
            for p in ps:
                sid = db().execute("INSERT INTO payment_slips(invoice_id,student_id,file,file_name,file_hash,amount_mvr,transfer_date,reference,status,reviewed_by,reviewed_at,created_at) "
                                   "VALUES(?,?,?,?,?,?,?,?,'verified',?,?,?)",
                                   (p["invoice_id"], p["student_id"], name, shown, digest, p["amount_mvr"], p["paid_on"], p["reference"], g.user["id"], stamp(), stamp())).lastrowid
                db().execute("UPDATE payments SET slip_id=?, no_slip_reason=NULL, no_slip_by=NULL, no_slip_at=NULL WHERE id=? AND slip_id IS NULL", (sid, p["id"]))
                audit_c("payment_slip_attach", "payment", p["id"], f"{p['receipt_no']}, {p['student_name']}, {p['amount_mvr']} MVR: slip {sid} attached later")
                out.append({"payment_id": p["id"], "slip_id": sid, "receipt_no": p["receipt_no"]})
            db().commit()
        except Exception:
            db().rollback(); drop_slip(slip)
            raise
        warn = [f"The same file was already accepted for {o['student_name']} ({inv_no({'period': o['period'], 'id': o['invoice_id']})}). Check it is not the same payment." for o in others]
        return jsonify(attached=out, warnings=warn), 201

    @app.post("/api/payments/<int:pid>/no-slip")
    @auth("admin", perm="fees")
    def pay_no_slip(pid):
        """{reason}: this payment needs no slip (lost, cheque...), so it leaves the list. {undo: true} puts it back."""
        d = body()
        p = one("SELECT * FROM payments WHERE id=?", (pid,))
        if not p: return err("Payment not found", 404)
        if p["slip_id"]: return err("This payment already has a slip", 409)
        if d.get("undo"):
            db().execute("UPDATE payments SET no_slip_reason=NULL, no_slip_by=NULL, no_slip_at=NULL WHERE id=?", (pid,))
            audit_c("payment_no_slip_undo", "payment", pid, p["receipt_no"])
        else:
            reason = reason_of(d)
            if not reason: return err("Say why there is no slip (for example: paid by cheque, slip lost)")
            db().execute("UPDATE payments SET no_slip_reason=?, no_slip_by=?, no_slip_at=? WHERE id=?", (reason, g.user["id"], stamp(), pid))
            audit_c("payment_no_slip", "payment", pid, f"{p['receipt_no']}: {reason}")
        db().commit()
        return jsonify(ok=True)

    @app.post("/api/payments/<int:pid>/reverse")
    @auth("admin", perm="fees")
    def pay_reverse(pid):
        pp = one("SELECT p.amount_mvr, p.receipt_no, p.reversed_at, COALESCE(u.full_name, i.customer_name) AS who FROM payments p JOIN invoices i ON i.id=p.invoice_id "
                 "LEFT JOIN users u ON u.id=p.student_id WHERE p.id=?", (pid,))   # v0.8.77: checked first, so a request is only made for a real payment
        if not pp: return err("Payment not found", 404)
        if pp["reversed_at"]: return err("This payment is already reversed", 409)
        if not str(body().get("reason") or "").strip(): return err("Give a reason")
        held = c.removal_gate("payment_reverse", "payment", pid, f"{pp['receipt_no'] or ''} · {pp['who'] or ''} · MVR {pp['amount_mvr']}", pp["amount_mvr"])
        if held: return held
        try: p = P.reverse(pid, body().get("reason"), g.user["id"])
        except pay.PayError as x:
            db().rollback()
            return money_err(x)
        audit_c("payment_reverse", "payment", pid, f"{p['amount_mvr']} MVR, {p['receipt_no']}: {body().get('reason')}"); db().commit()
        return jsonify(invoice=get_invoice(p["invoice_id"]))

    METHOD_LABEL = {"bank_transfer": "Bank transfer", "cash": "Cash", "other": "Other", "gateway": "Online payment"}

    @app.get("/api/payments/<int:pid>/receipt.pdf")
    @auth("admin", "student", perm="fees")
    def receipt_pdf(pid):
        p = one("SELECT p.*, i.period, i.description, COALESCE(u.full_name, i.customer_name) AS student_name, c.name AS cname, c.level, b.code FROM payments p JOIN invoices i ON i.id=p.invoice_id "
                "LEFT JOIN users u ON u.id=p.student_id LEFT JOIN courses c ON c.id=i.course_id LEFT JOIN batches b ON b.id=i.batch_id WHERE p.id=?", (pid,))
        if not p or (g.user["role"] == "student" and p["student_id"] != g.user["id"]): return err("Receipt not found", 404)
        data = receipts.build({"academy": setting("academy_name", "Baleegh Academy"), "phone": setting("contact_phone"), "logo": app.extensions["branding"]["logo_bytes"](), "receipt_no": p["receipt_no"], "paid_on": p["paid_on"],
                               "student": p["student_name"], "course": (p["cname"] + (" " + p["level"] if p["level"] else "")) if p["cname"] else p["description"], "batch": p["code"] or "-",
                               "invoice_no": inv_no({"period": p["period"], "id": p["invoice_id"]}), "period": p["period"], "amount": p["amount_mvr"],
                               "method": METHOD_LABEL.get(p["method"], p["method"]), "reference": p["reference"], "reversed": bool(p["reversed_at"])})
        audit_c("view_receipt", "payment", pid, g.user["role"]); db().commit()
        resp = Response(data, mimetype="application/pdf")
        resp.headers["Content-Disposition"] = f'attachment; filename="receipt-{re.sub(r"[^A-Za-z0-9_-]", "", p["receipt_no"])}.pdf"'
        resp.headers["Cache-Control"] = "private, no-store"
        return resp

    # ---------- v0.8.36: fee statement (all invoices and payments of one student, as a PDF) ----------
    def statement(sid):
        u = one("SELECT u.id,u.full_name,s.student_code FROM users u LEFT JOIN students s ON s.user_id=u.id WHERE u.id=? AND u.role='student'", (sid,))
        if not u: return None
        t0 = today()
        invs = [shape(r, t0) for r in rows(INV_SQL + " WHERE i.student_id=? AND i.status!='void' ORDER BY i.period, i.id", (sid,))]
        pays = rows("SELECT p.*, i.period FROM payments p JOIN invoices i ON i.id=p.invoice_id WHERE p.student_id=? AND i.status!='void' ORDER BY p.paid_on, p.id", (sid,))
        il = [{"number": i["number"], "period": i["period"], "course": (i["course_name"] + " " + (i["batch_code"] or "")).strip() if i["course_name"] else i["description"], "due_date": i["due_date"],
               "amount_due": i["amount_due_mvr"], "waived": i["waived_mvr"], "paid": i["paid_mvr"], "balance": i["balance"],
               "status": "overdue" if i["overdue"] else i["status"]} for i in invs]
        pl = [{"paid_on": p["paid_on"], "receipt_no": p["receipt_no"], "invoice_number": inv_no({"period": p["period"], "id": p["invoice_id"]}),
               "method": METHOD_LABEL.get(p["method"], p["method"]), "amount": p["amount_mvr"], "reversed": bool(p["reversed_at"])} for p in pays]
        tot = {"due": sum(i["amount_due"] - i["waived"] for i in il), "paid": sum(p["amount"] for p in pl if not p["reversed"]), "balance": sum(i["balance"] for i in il)}
        data = receipts.build_statement({"academy": setting("academy_name", "Baleegh Academy"), "phone": setting("contact_phone"), "logo": app.extensions["branding"]["logo_bytes"](), "student": u["full_name"],
                                         "student_code": u["student_code"], "generated": t0.isoformat(), "invoices": il, "payments": pl, "totals": tot})
        audit_c("view_statement", "user", sid, g.user["role"]); db().commit()
        resp = Response(data, mimetype="application/pdf")
        resp.headers["Content-Disposition"] = f'attachment; filename="fee-statement-{sid}-{t0.isoformat()}.pdf"'
        resp.headers["Cache-Control"] = "private, no-store"
        return resp

    @app.get("/api/my/fees/statement.pdf")
    @auth("student", perm="fees")
    def my_statement():
        return statement(g.user["id"])

    @app.get("/api/students/<int:sid>/statement.pdf")
    @auth("admin", perm="fees")
    def student_statement(sid):
        return statement(sid) or err("Student not found", 404)

    # ---------- overdue and reminders ----------
    def template_text():
        return setting("reminder_template_en") or DEFAULT_REMINDER_EN

    def email_enabled():
        cf = app.config
        return bool(cf.get("EMAIL_ENABLED") and cf.get("SMTP_HOST") and cf.get("SMTP_FROM"))

    def reminder_info(i):
        """Message text and click-to-chat links for one overdue invoice (student, and guardian when under 18 and a number is on file)."""
        st = one("SELECT u.phone, s.guardian_name, s.guardian_phone FROM users u LEFT JOIN students s ON s.user_id=u.id WHERE u.id=?", (i["student_id"],)) or {}
        vals = {"name": i["student_name"], "amount": i["balance"], "invoice": i["number"], "due_date": i["due_date"], "period": i["period"],
                "academy": setting("academy_name", "Baleegh Academy"), "course": i["course_name"] or i["description"], "days_overdue": i["days_overdue"], "guardian": st.get("guardian_name") or ""}
        text = fill(template_text(), vals)
        links = {}
        for who, phone in (("student", st.get("phone") or i.get("student_phone")), ("guardian", st.get("guardian_phone"))):
            num = common.digits_intl(phone)
            if num: links[who] = {"phone": phone, "whatsapp": f"https://wa.me/{num}?text={quote(text)}", "viber": f"viber://chat?number=%2B{num}"}
        return text, links

    @app.get("/api/fees/overdue")
    @auth("admin", perm="fees")
    def overdue_list():
        t = today()
        out = []
        for r in rows(INV_SQL + " WHERE i.status IN ('unpaid','slip_submitted') AND i.due_date<? AND i.amount_due_mvr-i.waived_mvr-i.paid_mvr>0 ORDER BY i.due_date, COALESCE(u.full_name, i.customer_name)", (t.isoformat(),)):
            i = shape(r, t)
            i["message"], i["links"] = reminder_info(i)
            rem = rows("SELECT r.channel, r.recipient, r.sent_at, u.full_name AS by_name FROM reminders r LEFT JOIN users u ON u.id=r.sent_by WHERE r.invoice_id=? ORDER BY r.id DESC", (i["id"],))
            i["reminders_sent"], i["last_reminder"] = len(rem), rem[0] if rem else None
            i["reminded_today"] = bool(rem and rem[0]["sent_at"][:10] == t.isoformat())
            for k in ("student_email", "created_by", "notes"): i.pop(k, None)
            out.append(i)
        return jsonify(items=out, email_enabled=email_enabled())

    @app.post("/api/invoices/<int:iid>/reminders")
    @auth("admin", perm="fees")
    def remind_log(iid):
        d = body()
        inv = get_invoice(iid)
        if not inv: return err("Invoice not found", 404)
        if d.get("channel") not in ("whatsapp", "viber"): return err("Channel must be whatsapp or viber")
        if d.get("to", "student") not in ("student", "guardian"): return err("Send to the student or the guardian")
        if inv["status"] not in OPEN or inv["balance"] <= 0: return err("This invoice has nothing outstanding", 409)
        cur = db().execute("INSERT INTO reminders(invoice_id,channel,recipient,sent_by,sent_at) VALUES(?,?,?,?,?)", (iid, d["channel"], d.get("to", "student"), g.user["id"], stamp()))
        audit_c("reminder_sent", "invoice", iid, f"{d['channel']} to {d.get('to', 'student')}"); db().commit()
        return jsonify(id=cur.lastrowid), 201

    def send_mail(to, subject, text):
        cf = app.config
        m = EmailMessage()
        m["From"], m["To"], m["Subject"] = cf["SMTP_FROM"], to, subject
        m.set_content(text)
        with smtplib.SMTP(cf["SMTP_HOST"], int(cf["SMTP_PORT"]), timeout=15) as s:
            if str(cf["SMTP_STARTTLS"]) not in ("0", "false", "False", ""): s.starttls()
            if cf.get("SMTP_USER"): s.login(cf["SMTP_USER"], cf["SMTP_PASSWORD"])
            s.send_message(m)

    @app.post("/api/invoices/<int:iid>/reminders/email")
    @auth("admin", perm="fees")
    def remind_email(iid):
        inv = get_invoice(iid)
        if not inv: return err("Invoice not found", 404)
        if not email_enabled():   # never pretend: nothing is sent and nothing is recorded
            return jsonify(error="Email sending is turned off. Use the WhatsApp or Viber links, or ask the administrator to set it up.", email_enabled=False), 409
        if inv["status"] not in OPEN or inv["balance"] <= 0: return err("This invoice has nothing outstanding", 409)
        text, _ = reminder_info(inv)
        try: send_mail(inv["student_email"], "Fee reminder - " + setting("academy_name", "Baleegh Academy"), text)
        except (smtplib.SMTPException, OSError) as x:
            return err("The email could not be sent: " + str(x)[:120], 502)
        db().execute("INSERT INTO reminders(invoice_id,channel,recipient,sent_by,sent_at) VALUES(?,'email','student',?,?)", (iid, g.user["id"], stamp()))
        audit_c("reminder_sent", "invoice", iid, "email to student"); db().commit()
        return jsonify(ok=True), 201

    # ---------- monthly report, dashboard ----------
    def report(month):
        t = today()
        invs = [shape(r, t) for r in rows(INV_SQL + " WHERE i.period=? AND i.status!='void' ORDER BY COALESCE(u.full_name, i.customer_name), i.id", (month,))]
        tot = {"invoiced": sum(i["amount_due_mvr"] - i["waived_mvr"] for i in invs), "collected": sum(i["paid_mvr"] for i in invs),
               "outstanding": sum(i["balance"] for i in invs), "overdue_count": sum(1 for i in invs if i["overdue"]), "invoice_count": len(invs),
               "waived": sum(i["waived_mvr"] for i in invs), "discounts": sum(i["discount_mvr"] for i in invs)}
        per = {}
        for i in invs:
            p = per.setdefault(i["course_id"], {"course_id": i["course_id"], "course_name": i["course_name"] or "Other (no course)", "invoiced": 0, "collected": 0, "outstanding": 0, "invoices": 0})
            p["invoiced"] += i["amount_due_mvr"] - i["waived_mvr"]; p["collected"] += i["paid_mvr"]; p["outstanding"] += i["balance"]; p["invoices"] += 1
        by_type = {}   # v0.8.46
        for i in invs:
            p = by_type.setdefault(i["revenue_type"], {"revenue_type": i["revenue_type"], "revenue_type_name": i["revenue_type_name"] or "-", "invoiced": 0, "collected": 0, "outstanding": 0, "invoices": 0})
            p["invoiced"] += i["amount_due_mvr"] - i["waived_mvr"]; p["collected"] += i["paid_mvr"]; p["outstanding"] += i["balance"]; p["invoices"] += 1
        owing = [{k: i[k] for k in ("id", "number", "student_id", "student_name", "course_name", "batch_code", "balance", "due_date", "overdue", "days_overdue", "status",
                                    "description", "revenue_type_name", "walk_in")} for i in invs if i["balance"] > 0]
        # v0.8.48: batch by batch (invoices with no batch, such as hand-made ones, in one "No batch" row), how many are paid, and the last 6 months
        teach = {r["id"]: r for r in rows("SELECT b.id, u.full_name AS teacher_name FROM batches b LEFT JOIN users u ON u.id=b.teacher_id")}
        bb, status = {}, {"paid": 0, "partial": 0, "unpaid": 0, "overdue": 0}
        for i in invs:
            st = "paid" if i["balance"] <= 0 else "overdue" if i["overdue"] else "partial" if i["paid_mvr"] > 0 else "unpaid"
            status[st] += 1
            p = bb.setdefault(i["batch_id"], {"batch_id": i["batch_id"], "batch_code": i["batch_code"] or "No batch", "course_name": i["course_name"] or ("Other (no course)" if not i["batch_id"] else ""),
                                              "teacher_name": (teach.get(i["batch_id"]) or {}).get("teacher_name") or "", "students": set(), "invoices": 0, "invoiced": 0, "collected": 0,
                                              "outstanding": 0, "paid": 0, "partial": 0, "unpaid": 0, "overdue": 0})
            p["students"].add(i["student_id"] or ("w", i["student_name"])); p["invoices"] += 1
            p["invoiced"] += i["amount_due_mvr"] - i["waived_mvr"]; p["collected"] += i["paid_mvr"]; p["outstanding"] += i["balance"]; p[st] += 1
        by_batch = []
        for p in bb.values():
            p["students"] = len(p["students"]); p["rate"] = round(100 * p["collected"] / p["invoiced"]) if p["invoiced"] else 0
            by_batch.append(p)
        by_batch.sort(key=lambda x: (x["batch_id"] is None, (x["course_name"] or "").lower(), x["batch_code"]))
        y, mo = int(month[:4]), int(month[5:7])
        months = [f"{(y * 12 + mo - 1 - k) // 12:04d}-{(y * 12 + mo - 1 - k) % 12 + 1:02d}" for k in range(5, -1, -1)]
        tr = {r["period"]: r for r in rows("SELECT period, COALESCE(SUM(amount_due_mvr-waived_mvr),0) AS invoiced, COALESCE(SUM(paid_mvr),0) AS collected FROM invoices "
                                          f"WHERE status!='void' AND period IN ({','.join('?' * 6)}) GROUP BY period", months)}
        trend = [{"month": m_, "invoiced": int((tr.get(m_) or {}).get("invoiced") or 0), "collected": int((tr.get(m_) or {}).get("collected") or 0)} for m_ in months]
        for x in trend: x["outstanding"] = max(0, x["invoiced"] - x["collected"])
        tot["rate"] = round(100 * tot["collected"] / tot["invoiced"]) if tot["invoiced"] else 0
        return {"month": month, "totals": tot, "by_course": list(per.values()), "by_type": sorted(by_type.values(), key=lambda x: -x["invoiced"]), "owing": owing, "invoices": invs,
                "by_batch": by_batch, "status_counts": status, "trend": trend}

    @app.get("/api/fees/report")
    @auth("admin", perm="fees")
    def fees_report():
        month = request.args.get("month") or month_of(today())
        if not PERIOD.match(month): return err("Month must look like 2026-03")
        r = report(month)
        r.pop("invoices")
        return jsonify(r)

    def fees_report_export(ext):
        import excelio
        month = request.args.get("month") or month_of(today())
        if not PERIOD.match(month): return err("Month must look like 2026-03")
        head = ["invoice", "period", "student", "course", "batch", "fee_mvr", "discount_mvr", "amount_due_mvr", "waived_mvr", "paid_mvr", "balance_mvr", "due_date", "status", "overdue", "revenue_type", "description"]   # v0.8.46: the last two
        table = [[i["number"], i["period"], i["student_name"], i["course_name"] or "", i["batch_code"] or "", i["amount_mvr"], i["discount_mvr"], i["amount_due_mvr"],
                  i["waived_mvr"], i["paid_mvr"], i["balance"], i["due_date"], i["status"], "yes" if i["overdue"] else "no", i["revenue_type_name"] or "", i["description"]] for i in report(month)["invoices"]]
        audit_c(f"export_fees_{ext}", "report", None, month); db().commit()
        return excelio.send_table(ext, f"fees-{month}", head, table, f"Fees {month}")

    @app.get("/api/fees/report.csv")
    @auth("admin", perm="fees")
    def fees_report_csv(): return fees_report_export("csv")

    @app.get("/api/fees/report.xlsx")
    @auth("admin", perm="fees")
    def fees_report_xlsx(): return fees_report_export("xlsx")   # v0.8.38

    @app.get("/api/fees/report.pdf")
    @auth("admin", perm="fees")
    def fees_report_pdf():   # v0.8.48: the monthly report as a PDF: totals, charts, batch by batch, by course and type, who owes
        import reportpdf as R
        month = request.args.get("month") or month_of(today())
        if not PERIOD.match(month): return err("Month must look like 2026-03")
        r = report(month); T = r["totals"]
        label = app.extensions["feedue"]["month_label"]
        bat = r["by_batch"]
        blocks = [("stats", [("Invoiced (MVR)", T["invoiced"]), ("Collected (MVR)", T["collected"]), ("Still to pay (MVR)", T["outstanding"]),
                             ("Collection rate", f"{T['rate']}%"), ("Invoices", T["invoice_count"]), ("Overdue", T["overdue_count"])]),
                  ("bars", "Collected and still to pay, by batch (MVR)", [f"{b['course_name']} {b['batch_code']}".strip() for b in bat],
                   [("Collected", [b["collected"] for b in bat], R.BLUE), ("Still to pay", [b["outstanding"] for b in bat], R.ORANGE)]),
                  ("columns", "Last 6 months (MVR)", [label(x["month"]) for x in r["trend"]],
                   [("Collected", [x["collected"] for x in r["trend"]], R.BLUE), ("Still to pay", [x["outstanding"] for x in r["trend"]], R.ORANGE)]),
                  ("heading", "Batch by batch"),
                  ("table", ["Course", "Batch", "Teacher", "Students", "Invoiced", "Collected", "Still to pay", "Collected %", "Paid", "Part paid", "Unpaid", "Overdue"],
                   [[b["course_name"], b["batch_code"], b["teacher_name"], b["students"], b["invoiced"], b["collected"], b["outstanding"], f"{b['rate']}%",
                     b["paid"], b["partial"], b["unpaid"], b["overdue"]] for b in bat],
                   {"widths": [3, 1.6, 2.2, 1, 1.3, 1.3, 1.3, 1.1, .8, .9, .9, .9], "right": set(range(3, 12)),
                    "total": ["Total", "", "", sum(b["students"] for b in bat), T["invoiced"], T["collected"], T["outstanding"], f"{T['rate']}%",
                              sum(b["paid"] for b in bat), sum(b["partial"] for b in bat), sum(b["unpaid"] for b in bat), sum(b["overdue"] for b in bat)]}),
                  ("heading", "By course"),
                  ("table", ["Course", "Invoices", "Invoiced", "Collected", "Still to pay"], [[x["course_name"], x["invoices"], x["invoiced"], x["collected"], x["outstanding"]] for x in r["by_course"]],
                   {"widths": [4, 1, 1.4, 1.4, 1.4]}),
                  ("heading", "By revenue type"),
                  ("table", ["Revenue type", "Invoices", "Invoiced", "Collected", "Still to pay"], [[x["revenue_type_name"], x["invoices"], x["invoiced"], x["collected"], x["outstanding"]] for x in r["by_type"]],
                   {"widths": [4, 1, 1.4, 1.4, 1.4]}),
                  ("heading", "Who still has to pay"),
                  ("table", ["Student", "Invoice", "Course / item", "Batch", "Due date", "Status", "Still to pay"],
                   [[o["student_name"] + (" (not in the portal)" if o["walk_in"] else ""), o["number"], o["course_name"] or o["description"], o["batch_code"] or "",
                     o["due_date"], f"overdue {o['days_overdue']} days" if o["overdue"] else o["status"].replace("_", " "), o["balance"]] for o in r["owing"]],
                   {"widths": [3, 2, 3, 1.4, 1.4, 1.8, 1.3], "right": {6}})]
        audit_c("export_fees_pdf", "report", None, month); db().commit()
        return app.extensions["pdf"](f"Monthly fees report: {label(month)}", blocks, f"fees-{month}", subtitle=f"Month {month} · amounts in MVR · void invoices left out")

    def dashboard_extra():
        t = today()
        first = t.replace(day=1)
        r = one("SELECT (SELECT COUNT(*) FROM invoices WHERE status IN ('unpaid','slip_submitted') AND amount_due_mvr-waived_mvr-paid_mvr>0) AS unpaid_invoices,"
                " (SELECT COUNT(*) FROM invoices WHERE status IN ('unpaid','slip_submitted') AND amount_due_mvr-waived_mvr-paid_mvr>0 AND due_date<?) AS overdue_invoices,"
                " (SELECT COUNT(*) FROM payment_slips WHERE status='pending') AS slips_pending,"
                " (SELECT COALESCE(SUM(p.amount_mvr),0) FROM payments p JOIN invoices iv ON iv.id=p.invoice_id WHERE p.reversed_at IS NULL AND iv.status<>'void' AND p.paid_on>=? AND p.paid_on<?) AS month_collection_mvr",
                (t.isoformat(), first.isoformat(), next_month_start(month_of(t)).isoformat()))
        return {k: r[k] for k in ("unpaid_invoices", "overdue_invoices", "slips_pending", "month_collection_mvr")}

    app.extensions["fees"] = {"first_invoice": first_invoice, "first_invoice_result": first_invoice_result, "catch_up": catch_up, "back_bill": back_bill, "on_transfer": on_transfer, "generate": generate, "dashboard": dashboard_extra,
                              "validate_setting": validate_setting, "today": today, "month_of": month_of, "parse_period": parse_period}
