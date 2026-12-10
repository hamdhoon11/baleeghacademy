"""Session 26: payment reports.

Admin only, area "fees" (a limited admin without it gets 403, students and teachers too).

  GET /api/fees/payment-report        ?month=YYYY-MM, or v0.8.66 ?from=YYYY-MM&to=YYYY-MM (fee months, up to 36), or ?range=all; &course_id=&batch_id=&kind=course|tuition&status=paid|unpaid|partial|waived|none
                                      -> {month, filters, totals, rows}
  GET /api/fees/payment-report.csv    same filters, CSV download
  GET /api/fees/payment-report.xlsx   same filters, Excel download
  GET /api/fees/student-history/<id>  every invoice of one student with its payments (all months) -> {student, totals, invoices}

One row per student per batch. Who is listed: students with an active enrolment in the batch, plus anyone (dropped, completed,
transferred) who has a non-void invoice for that month, so the report always adds up to the invoices. Money is read from
the invoices and from payments with reversed_at IS NULL (the same rules as payments.balance and the Session 24 revenue).
Status: Paid (nothing left to pay), Partially Paid (some paid, balance left), Unpaid (nothing paid, balance left),
Waived (the whole amount was waived or discounted away), No invoice (enrolled but nothing billed that month; fee shown from the course).

to_xlsx(rows, headers) is the ONE Excel helper for the project; later sessions import it from here.
"""
import csv, datetime as dt, io, re
from flask import Response, jsonify, request

import payments as pay
from fees import inv_no

PERIOD = re.compile(r"^(20\d\d)-(0[1-9]|1[0-2])$")
STATUS_KEYS = {"paid": "Paid", "partial": "Partially Paid", "unpaid": "Unpaid", "waived": "Waived", "none": "No invoice"}
HEADERS = ["Student ID", "Student", "Course", "Type", "Batch", "Month", "Monthly fee (MVR)", "Amount due (MVR)", "Paid (MVR)",
           "Balance (MVR)", "Status", "Invoice", "Payment dates", "Last payment"]
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_MONTHS = 36   # v0.8.66: the longest range one report covers


def csv_safe(v):
    """A text cell starting with = + - @ gets a leading apostrophe (spreadsheet formula injection).
    v0.8.49: control characters an .xlsx cannot hold are dropped (they made the whole download fail)."""
    if isinstance(v, str): v = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", v)
    return "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else ("" if v is None else v)


def to_xlsx(rows, headers, sheet="Report"):
    """rows: list of lists (or dicts keyed by header) -> bytes of an .xlsx file. Text is made formula-safe."""
    from openpyxl import Workbook
    wb = Workbook(); ws = wb.active; ws.title = (sheet or "Report")[:31]
    ws.append(list(headers))
    for r in rows:
        vals = [r.get(h) for h in headers] if isinstance(r, dict) else list(r)
        ws.append([csv_safe(v) for v in vals])
    for i, h in enumerate(headers, 1):
        width = max([len(str(h))] + [len(str((r.get(h) if isinstance(r, dict) else r[i - 1]) or "")) for r in rows[:200]])
        ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = min(max(width + 2, 10), 48)
    out = io.BytesIO(); wb.save(out)
    return out.getvalue()


def to_xlsx_sheets(sheets):
    """v0.8.66: several sheets [(name, headers, rows)] -> bytes of one .xlsx (text formula-safe, widths as in to_xlsx)."""
    from openpyxl import Workbook
    wb = Workbook(); wb.remove(wb.active)
    for name, headers, data in sheets:
        ws = wb.create_sheet((name or "Report")[:31])
        ws.append(headers)
        for vals in data: ws.append([csv_safe(v) for v in vals])
        for i, h in enumerate(headers, 1):
            width = max([len(str(h))] + [len(str(vals[i - 1] or "")) for vals in data[:200]])
            ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = min(max(width + 2, 10), 48)
        ws.freeze_panes = "A2"
    out = io.BytesIO(); wb.save(out)
    return out.getvalue()


def register(app, c, today):
    db, rows, one, err, auth, audit = c.db, c.rows, c.one, c.err, c.auth, c.audit
    AREA = "fees"

    def month_end(m):
        y, mo = int(m[:4]), int(m[5:])
        return (dt.date(y + (mo == 12), mo % 12 + 1, 1) - dt.timedelta(days=1)).isoformat()

    def status_of(has_invoice, due, waived, paid, balance, inv_status):
        if not has_invoice: return "none"
        if inv_status == "waived" or (due - waived <= 0): return "waived"
        if balance <= 0: return "paid"
        return "partial" if paid > 0 else "unpaid"

    def months_between(a, b):
        y, m, out = int(a[:4]), int(a[5:]), []
        while f"{y:04d}-{m:02d}" <= b:
            out.append(f"{y:04d}-{m:02d}"); y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        return out

    def period_of(args):
        """v0.8.66: one month (?month=, the default: this month), a range (?from=&to=, fee months, at most MAX_MONTHS), or ?range=all
        (the first fee month with an invoice to this month; the last MAX_MONTHS when there are more). -> (months, mode, trimmed)"""
        this = today().isoformat()[:7]
        if (args.get("range") or "") == "all":
            first = (one("SELECT MIN(period) AS m FROM invoices WHERE status!='void' AND period LIKE '20__-__'") or {}).get("m") or this
            last = max(this, (one("SELECT MAX(period) AS m FROM invoices WHERE status!='void' AND period LIKE '20__-__'") or {}).get("m") or this)
            ms = months_between(min(first, last), last)
            return ms[-MAX_MONTHS:], "all", len(ms) > MAX_MONTHS
        if args.get("from") or args.get("to"):
            f, t_ = args.get("from") or args.get("to"), args.get("to") or args.get("from")
            for v, what in ((f, "From"), (t_, "To")):
                if not PERIOD.match(v): raise ValueError(f"{what} month must look like 2026-03")
            if f > t_: raise ValueError("From must be the same month as To or before it")
            ms = months_between(f, t_)
            if len(ms) > MAX_MONTHS: raise ValueError(f"Choose at most {MAX_MONTHS} months")
            return ms, "range", False
        month = args.get("month") or this
        if not PERIOD.match(month): raise ValueError("Month must look like 2026-03")
        return [month], "month", False

    def build(args):
        """Returns (months, mode, rows, totals, other rows, other totals, by_month, by_student, trimmed). Raises ValueError for a bad filter.
        Rows are those of each month in turn (the same rows as the one-month report of that month), so a range adds up month by month."""
        months, mode, trimmed = period_of(args)
        w, a = [], []
        for key, col in (("course_id", "c.id"), ("batch_id", "b.id")):
            if args.get(key):
                if not str(args[key]).isdigit(): raise ValueError(key.replace("_", " ").capitalize() + " must be a number")
                w.append(col + "=?"); a.append(int(args[key]))
        if args.get("kind"):
            if args["kind"] not in ("course", "tuition"): raise ValueError("kind must be course or tuition")
            w.append("c.kind=?"); a.append(args["kind"])
        want = args.get("status") or ""
        if want and want not in STATUS_KEYS: raise ValueError("status must be one of: " + ", ".join(STATUS_KEYS))
        tot = {"students": 0, "fee": 0, "due": 0, "paid": 0, "balance": 0, "invoice_count": 0,
               "paid_count": 0, "partial_count": 0, "unpaid_count": 0, "waived_count": 0, "none_count": 0}
        otot = {"invoices": 0, "due": 0, "paid": 0, "balance": 0}
        out, others, by_month = [], [], []
        for m in months:
            o_, t_, oth_, ot_ = build_month(m, w, a, want)
            out += o_; others += oth_
            for k in tot: tot[k] += t_[k]
            for k in otot: otot[k] += ot_[k]
            by_month.append({"month": m, **t_, "other_invoices": ot_["invoices"], "other_due": ot_["due"], "other_paid": ot_["paid"], "other_balance": ot_["balance"],
                             "all_due": t_["due"] + ot_["due"], "all_paid": t_["paid"] + ot_["paid"], "all_balance": t_["balance"] + ot_["balance"]})
        tot["rows"] = len(out)
        if len(months) > 1: tot["students"] = len({r["student_id"] for r in out})   # a range: different students (one in 3 months counts once)
        # per student over the period: fees and other invoices together
        st_ = {}
        for r in out + others:
            key = r["student_id"] or ("walk-in", (r["student_name"] or "").lower())
            x = st_.setdefault(key, {"student_id": r["student_id"], "student_code": r["student_code"], "student_name": r["student_name"], "walk_in": r.get("walk_in", False),
                                     "months": set(), "due": 0, "paid": 0, "balance": 0, "unpaid_months": set(), "courses": set()})
            x["months"].add(r["month"]); x["due"] += r["amount_due_mvr"] - r["waived_mvr"]; x["paid"] += r["paid_mvr"]; x["balance"] += r["balance_mvr"]
            if r["status"] in ("unpaid", "partial"): x["unpaid_months"].add(r["month"])
            if r.get("course_name"): x["courses"].add(r["course_name"] + (" " + r["batch_code"] if r.get("batch_code") else ""))
        by_student = sorted(({**x, "months": len(x["months"]), "unpaid_months": sorted(x["unpaid_months"]), "courses": sorted(x["courses"])} for x in st_.values()),
                            key=lambda x: (-x["balance"], (x["student_name"] or "").lower()))
        return months, mode, out, tot, others, otot, by_month, by_student, trimmed

    def build_month(month, w, a, want):
        """One fee month: (rows, totals, other rows, other totals). v0.8.66: the payments of the month are read in one query."""
        paid_of = {}
        for p in rows("SELECT p.invoice_id, p.amount_mvr, p.paid_on, p.method, p.receipt_no FROM payments p JOIN invoices i ON i.id=p.invoice_id "
                      "WHERE i.period=? AND p.reversed_at IS NULL ORDER BY p.paid_on, p.id", (month,)):
            paid_of.setdefault(p["invoice_id"], []).append(p)
        # enrolments in scope: active ones enrolled by the end of the month, or any enrolment with a non-void invoice that month
        sql = ("SELECT e.id AS enrollment_id, e.status AS enrollment_status, e.enrol_code, u.id AS student_id, u.full_name, st.student_code, "
               "c.id AS course_id, c.name AS course_name, c.kind, c.monthly_fee_mvr, b.id AS batch_id, b.code AS batch_code, "
               "i.id AS invoice_id, i.amount_mvr, i.amount_due_mvr, i.waived_mvr, i.status AS inv_status "
               "FROM enrollments e JOIN users u ON u.id=e.student_id LEFT JOIN students st ON st.user_id=u.id JOIN batches b ON b.id=e.batch_id JOIN courses c ON c.id=b.course_id "
               "LEFT JOIN invoices i ON i.enrollment_id=e.id AND i.period=? AND i.status!='void' "
               "WHERE (i.id IS NOT NULL OR (e.status='active' AND SUBSTR(e.enrolled_at,1,10)<=?))"
               + ("".join(" AND " + x for x in w)) + " ORDER BY c.name, b.code, u.full_name, e.id")
        out, tot = [], {"students": 0, "fee": 0, "due": 0, "paid": 0, "balance": 0, "invoice_count": 0,
                        "paid_count": 0, "partial_count": 0, "unpaid_count": 0, "waived_count": 0, "none_count": 0}
        for r in rows(sql, (month, month_end(month), *a)):
            pays = paid_of.get(r["invoice_id"], []) if r["invoice_id"] else []
            paid = sum(p["amount_mvr"] for p in pays)
            has = bool(r["invoice_id"])
            due = r["amount_due_mvr"] if has else 0          # nothing billed: the fee is shown, but nothing is owed yet
            waived = r["waived_mvr"] if has else 0
            balance = pay.Payments.balance({"status": r["inv_status"], "amount_due_mvr": r["amount_due_mvr"], "waived_mvr": r["waived_mvr"], "paid_mvr": paid}) if has else 0
            st = status_of(has, due, waived, paid, balance, r["inv_status"])
            if want and st != want: continue
            row = {"student_id": r["student_id"], "student_code": r["student_code"], "student_name": r["full_name"], "course_id": r["course_id"],
                   "course_name": r["course_name"], "kind": r["kind"], "batch_id": r["batch_id"], "batch_code": r["batch_code"], "month": month,
                   "monthly_fee_mvr": r["amount_mvr"] if has else r["monthly_fee_mvr"], "amount_due_mvr": due, "waived_mvr": waived,
                   "paid_mvr": paid, "balance_mvr": balance, "status": st, "status_label": STATUS_KEYS[st], "invoice_id": r["invoice_id"],
                   "invoice_no": None, "enrollment_status": r["enrollment_status"],
                   "payments": [{"paid_on": p["paid_on"], "amount_mvr": p["amount_mvr"], "method": p["method"], "receipt_no": p["receipt_no"]} for p in pays],
                   "last_payment": pays[-1]["paid_on"] if pays else None}
            if has: row["invoice_no"] = inv_no({"id": r["invoice_id"], "period": month})
            out.append(row)
            tot["students"] += 1; tot["fee"] += row["monthly_fee_mvr"]; tot["due"] += due - waived
            tot["paid"] += paid; tot["balance"] += balance; tot["invoice_count"] += 1 if has else 0
            tot[st + "_count"] += 1
        # v0.8.46: invoices made by hand that month (a student or someone not in the portal; any revenue type). Same filters where they apply.
        osql = ("SELECT i.id, i.period, i.description, i.amount_mvr, i.amount_due_mvr, i.waived_mvr, i.status AS inv_status, i.student_id, i.customer_name, "
                "COALESCE(u.full_name, i.customer_name) AS student_name, st.student_code, c.id AS course_id, c.name AS course_name, c.kind, b.id AS batch_id, b.code AS batch_code, rt.name AS revenue_type_name "
                "FROM invoices i LEFT JOIN users u ON u.id=i.student_id LEFT JOIN students st ON st.user_id=i.student_id LEFT JOIN courses c ON c.id=i.course_id LEFT JOIN batches b ON b.id=i.batch_id "
                "LEFT JOIN revenue_types rt ON rt.id=i.revenue_type_id WHERE i.kind='manual' AND i.period=? AND i.status!='void'"
                + "".join(" AND " + x for x in w) + " ORDER BY COALESCE(u.full_name, i.customer_name), i.id")
        others, otot = [], {"invoices": 0, "due": 0, "paid": 0, "balance": 0}
        for r in rows(osql, (month, *a)):
            pays = paid_of.get(r["id"], [])
            paid = sum(p["amount_mvr"] for p in pays)
            balance = pay.Payments.balance({"status": r["inv_status"], "amount_due_mvr": r["amount_due_mvr"], "waived_mvr": r["waived_mvr"], "paid_mvr": paid})
            st = status_of(True, r["amount_due_mvr"], r["waived_mvr"], paid, balance, r["inv_status"])
            if want and st != want: continue
            others.append({"invoice_id": r["id"], "invoice_no": inv_no({"id": r["id"], "period": r["period"]}), "student_id": r["student_id"], "student_code": r["student_code"],
                           "student_name": r["student_name"], "walk_in": r["student_id"] is None, "revenue_type_name": r["revenue_type_name"] or "", "description": r["description"],
                           "course_name": r["course_name"], "batch_code": r["batch_code"], "month": month, "amount_due_mvr": r["amount_due_mvr"], "waived_mvr": r["waived_mvr"],
                           "paid_mvr": paid, "balance_mvr": balance, "status": st, "status_label": STATUS_KEYS[st],
                           "payments": [{"paid_on": p["paid_on"], "amount_mvr": p["amount_mvr"], "method": p["method"], "receipt_no": p["receipt_no"]} for p in pays],
                           "last_payment": pays[-1]["paid_on"] if pays else None})
            otot["invoices"] += 1; otot["due"] += r["amount_due_mvr"] - r["waived_mvr"]; otot["paid"] += paid; otot["balance"] += balance
        return out, tot, others, otot

    def sheet(out, others=()):
        return [[r["student_code"] or "", r["student_name"], r["course_name"], "Tuition class" if r["kind"] == "tuition" else "Course", r["batch_code"],
                 r["month"], r["monthly_fee_mvr"], r["amount_due_mvr"], r["paid_mvr"], r["balance_mvr"], r["status_label"], r["invoice_no"] or "",
                 ", ".join(f"{p['paid_on']} ({p['amount_mvr']})" for p in r["payments"]), r["last_payment"] or ""] for r in out] + [
                [r["student_code"] or "", r["student_name"] + (" (not in the portal)" if r["walk_in"] else ""), r["course_name"] or r["description"], r["revenue_type_name"], r["batch_code"] or "",
                 r["month"], r["amount_due_mvr"], r["amount_due_mvr"] - r["waived_mvr"], r["paid_mvr"], r["balance_mvr"], r["status_label"], r["invoice_no"],
                 ", ".join(f"{p['paid_on']} ({p['amount_mvr']})" for p in r["payments"]), r["last_payment"] or ""] for r in others]   # v0.8.46: hand-made invoices; Type = revenue type

    FILTERS = ("course_id", "batch_id", "kind", "status")

    def args_of():
        return {k: request.args.get(k, "") for k in ("month", "from", "to", "range") + FILTERS}

    def label(months):
        return months[0] if len(months) == 1 else f"{months[0]}_to_{months[-1]}"

    @app.get("/api/fees/payment-report")
    @auth("admin", perm=AREA)
    def payrep():
        try: months, mode, out, tot, others, otot, by_month, by_student, trimmed = build(args_of())
        except ValueError as x: return err(str(x))
        return jsonify(month=months[-1], months=months, mode=mode, trimmed=trimmed, **{"from": months[0], "to": months[-1]},
                       filters={k: v for k, v in args_of().items() if v and k in FILTERS}, totals=tot, rows=out, other_rows=others, other_totals=otot,
                       by_month=by_month, by_student=by_student)

    BM_HEAD = ["Month", "Students", "Due (MVR)", "Paid (MVR)", "Balance (MVR)", "Paid in full", "Partly paid", "Unpaid", "Waived", "No invoice",
               "Other invoices due (MVR)", "Other invoices paid (MVR)", "All due (MVR)", "All paid (MVR)", "All balance (MVR)"]
    BS_HEAD = ["Student ID", "Student", "Courses", "Months", "Due (MVR)", "Paid (MVR)", "Balance (MVR)", "Months not fully paid"]

    def month_rows(by_month):
        return [[m["month"], m["students"], m["due"], m["paid"], m["balance"], m["paid_count"], m["partial_count"], m["unpaid_count"], m["waived_count"], m["none_count"],
                 m["other_due"], m["other_paid"], m["all_due"], m["all_paid"], m["all_balance"]] for m in by_month] + (
               [["Total", "", sum(m["due"] for m in by_month), sum(m["paid"] for m in by_month), sum(m["balance"] for m in by_month),
                 *[sum(m[k] for m in by_month) for k in ("paid_count", "partial_count", "unpaid_count", "waived_count", "none_count", "other_due", "other_paid", "all_due", "all_paid", "all_balance")]]]
               if len(by_month) > 1 else [])

    def student_rows(by_student):
        return [[x["student_code"] or "", x["student_name"] + (" (not in the portal)" if x["walk_in"] else ""), ", ".join(x["courses"]), x["months"],
                 x["due"], x["paid"], x["balance"], ", ".join(x["unpaid_months"])] for x in by_student]

    def download(ext):
        try: months, mode, out, tot, others, otot, by_month, by_student, trimmed = build(args_of())
        except ValueError as x: return err(str(x))
        name = label(months)
        if ext == "csv":
            buf = io.StringIO(); w = csv.writer(buf); w.writerow(HEADERS)
            for r in sheet(out, others): w.writerow([csv_safe(v) for v in r])
            body, mime = "\ufeff" + buf.getvalue(), "text/csv; charset=utf-8"   # v0.8.34: BOM for Excel
        elif len(months) == 1:
            body, mime = to_xlsx(sheet(out, others), HEADERS, "Payments " + name), XLSX_MIME
        else:   # v0.8.66: a range: the rows, then By month and By student sheets
            body, mime = to_xlsx_sheets([("Payments", HEADERS, sheet(out, others)), ("By month", BM_HEAD, month_rows(by_month)),
                                         ("By student", BS_HEAD, student_rows(by_student))]), XLSX_MIME
        audit("export_payment_report", "report", None, f"{ext} {name} {len(out)} rows"); db().commit()
        resp = Response(body, mimetype=mime)
        resp.headers["Content-Disposition"] = f'attachment; filename="payments-{name}.{ext}"'
        resp.headers["Cache-Control"] = "private, no-store"
        return resp

    @app.get("/api/fees/payment-report.csv")
    @auth("admin", perm=AREA)
    def payrep_csv(): return download("csv")

    @app.get("/api/fees/payment-report.xlsx")
    @auth("admin", perm=AREA)
    def payrep_xlsx(): return download("xlsx")

    @app.get("/api/fees/payment-report.pdf")
    @auth("admin", perm=AREA)
    def payrep_pdf():   # v0.8.48: same rows and filters as the screen, the CSV and the Excel
        import reportpdf as R
        try: months, mode, out, tot, others, otot, by_month, by_student, trimmed = build(args_of())
        except ValueError as x: return err(str(x))
        month = months[0] if len(months) == 1 else f"{months[0]} to {months[-1]}"
        f = {k: v for k, v in args_of().items() if v and k in FILTERS}
        names = {}
        if f.get("course_id"): names["course"] = (one("SELECT name FROM courses WHERE id=?", (f["course_id"],)) or {}).get("name")
        if f.get("batch_id"): names["batch"] = (one("SELECT code FROM batches WHERE id=?", (f["batch_id"],)) or {}).get("code")
        if f.get("kind"): names["type"] = "tuition classes" if f["kind"] == "tuition" else "courses"
        if f.get("status"): names["status"] = STATUS_KEYS.get(f["status"], f["status"])
        sub = (f"Month {month}" if len(months) == 1 else f"Fee months {month}") + "".join(f" · {k}: {v}" for k, v in names.items() if v) + " · amounts in MVR"
        pdates = lambda r: ", ".join(p["paid_on"] for p in r["payments"])
        many = len(months) > 1
        blocks = [("stats", [("Students", tot["students"]), ("Due (MVR)", tot["due"]), ("Paid (MVR)", tot["paid"]), ("Still to pay (MVR)", tot["balance"]),
                             ("Paid in full", tot.get("paid_count", 0)), ("Unpaid", tot.get("unpaid_count", 0))]),
                  ("table", ["Student", "ID", "Course", "Batch"] + (["Month"] if many else []) + ["Fee", "Due", "Paid", "Balance", "Status", "Payment dates"],
                   [[r["student_name"], r["student_code"] or "", r["course_name"], r["batch_code"]] + ([r["month"]] if many else []) + [r["monthly_fee_mvr"], r["amount_due_mvr"] - r["waived_mvr"],
                     r["paid_mvr"], r["balance_mvr"], r["status_label"], pdates(r)] for r in out],
                   {"widths": [3, 1.8, 2.6, 1.1] + ([1.1] if many else []) + [1, 1, 1, 1, 1.3, 2.4], "right": {4, 5, 6, 7} if not many else {5, 6, 7, 8},
                    "total": ["Total", "", "", ""] + ([""] if many else []) + [tot["fee"], tot["due"], tot["paid"], tot["balance"], "", ""]})]
        if many:   # v0.8.66: month by month first, then who owes most over the period
            blocks[1:1] = [("heading", "Month by month"),
                           ("table", ["Month", "Students", "Due", "Paid", "Balance", "Paid in full", "Unpaid", "Other due", "Other paid"],
                            [[m["month"], m["students"], m["due"], m["paid"], m["balance"], m["paid_count"], m["unpaid_count"] + m["partial_count"], m["other_due"], m["other_paid"]] for m in by_month],
                            {"widths": [1.3, 1, 1.2, 1.2, 1.2, 1.1, 1, 1.2, 1.2], "right": {1, 2, 3, 4, 5, 6, 7, 8},
                             "total": ["Total", "", tot["due"], tot["paid"], tot["balance"], tot["paid_count"], tot["unpaid_count"] + tot["partial_count"], otot["due"], otot["paid"]]}),
                           ("heading", "Payments by fee month")]
            owing = [x for x in by_student if x["balance"] > 0]
            if owing:
                blocks += [("heading", "Still to pay over these months, by student"),
                           ("table", ["Student", "ID", "Months", "Due", "Paid", "Balance", "Months not fully paid"],
                            [[x["student_name"], x["student_code"] or "", x["months"], x["due"], x["paid"], x["balance"], ", ".join(x["unpaid_months"])] for x in owing],
                            {"widths": [3, 1.8, 1, 1.2, 1.2, 1.2, 4], "right": {2, 3, 4, 5}})]
        if others:
            blocks += [("heading", "Other invoices this month" if not many else "Other invoices in these months"),
                       ("table", ["Student / customer", "Revenue type", "Description", "Due", "Paid", "Balance", "Status", "Payment dates"],
                        [[r["student_name"] + (" (not in the portal)" if r["walk_in"] else ""), r["revenue_type_name"], r["description"], r["amount_due_mvr"] - r["waived_mvr"],
                          r["paid_mvr"], r["balance_mvr"], r["status_label"], pdates(r)] for r in others],
                        {"widths": [3, 1.8, 3, 1, 1, 1, 1.3, 2.4], "right": {3, 4, 5}, "total": ["Total", "", "", otot["due"], otot["paid"], otot["balance"], "", ""]})]
        audit("export_payment_report", "report", None, f"pdf {label(months)} {len(out)} rows"); db().commit()
        return app.extensions["pdf"]("Payment report", blocks, f"payments-{label(months)}", subtitle=sub)

    @app.get("/api/fees/student-history/<int:sid>")
    @auth("admin", perm=AREA)
    def student_history(sid):
        s = one("SELECT u.id, u.full_name, st.student_code FROM users u LEFT JOIN students st ON st.user_id=u.id WHERE u.id=? AND u.role='student'", (sid,))
        if not s: return err("Student not found", 404)
        invs = rows("SELECT i.id, i.period, i.description, i.kind, rt.name AS revenue_type_name, i.amount_mvr, i.discount_mvr, i.amount_due_mvr, i.waived_mvr, i.due_date, i.status, c.name AS course_name, c.kind, b.code AS batch_code "
                    "FROM invoices i LEFT JOIN courses c ON c.id=i.course_id LEFT JOIN batches b ON b.id=i.batch_id "
                    "LEFT JOIN revenue_types rt ON rt.id=COALESCE(i.revenue_type_id, (SELECT r2.id FROM revenue_types r2 WHERE r2.code=i.kind)) WHERE i.student_id=? ORDER BY i.period DESC, i.id DESC", (sid,))
        tot = {"due": 0, "paid": 0, "balance": 0}
        for i in invs:
            ps = rows("SELECT id, amount_mvr, paid_on, method, receipt_no, reversed_at FROM payments WHERE invoice_id=? ORDER BY paid_on, id", (i["id"],))
            i["payments"] = ps
            i["paid_mvr"] = sum(p["amount_mvr"] for p in ps if not p["reversed_at"])
            i["balance_mvr"] = pay.Payments.balance({"status": i["status"], "amount_due_mvr": i["amount_due_mvr"], "waived_mvr": i["waived_mvr"], "paid_mvr": i["paid_mvr"]})
            if i["status"] != "void":
                tot["due"] += i["amount_due_mvr"] - i["waived_mvr"]; tot["paid"] += i["paid_mvr"]; tot["balance"] += i["balance_mvr"]
        audit("view_payment_history", "user", sid, s["full_name"]); db().commit()
        return jsonify(student=s, totals=tot, invoices=invs)
