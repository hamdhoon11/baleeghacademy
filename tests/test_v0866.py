"""v0.8.66: Fees -> Payment report over a range of fee months (?from=&to=) and all months (?range=all): the rows of each month, month-by-month
totals, totals per student, the same filters, CSV / Excel (3 sheets) / PDF, limits, and the one-month report unchanged."""
import csv, datetime as dt, io, os, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MVT = dt.timezone(dt.timedelta(hours=5))
PW = "Password123"


class V0866(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp(); cls.path = os.path.join(tmp, "t.db")
        old = os.environ.get("SEED_DEMO")
        os.environ.update(DATABASE_PATH=cls.path, ADMIN_EMAIL="admin@v66.test", ADMIN_PASSWORD="AdminPass123", SEED_DEMO="0")
        import importlib; importlib.reload(sys.modules["seed"]) if "seed" in sys.modules else importlib.import_module("seed")
        os.environ.pop("SEED_DEMO") if old is None else os.environ.update(SEED_DEMO=old)
        from app import create_app
        cls.app = create_app({"DATABASE_PATH": cls.path}); cls.c = cls.app.test_client()
        cls.app.config["NOW"] = lambda: dt.datetime(2026, 12, 10, 12, 0, tzinfo=MVT)
        cls.sql("UPDATE users SET must_change_password=0")
        cls.H = cls.tok("admin@v66.test", "AdminPass123")
        P = lambda p, j: cls.c.post(p, json=j, headers=cls.H)
        mk = lambda e, role, name: P("/api/users", {"email": e, "password": PW, "full_name": name, "role": role, "phone": "7771234"}).get_json()["id"]
        co = P("/api/courses", {"name": "Range Test", "code": "RT1", "monthly_fee_mvr": 300, "status": "open"}).get_json()["id"]
        cls.co2 = P("/api/courses", {"name": "Other Test", "code": "OT1", "monthly_fee_mvr": 200, "status": "open"}).get_json()["id"]
        cls.b1 = P("/api/batches", {"course_id": co, "code": "R1", "capacity": 9}).get_json()["id"]
        b2 = P("/api/batches", {"course_id": cls.co2, "code": "O1", "capacity": 9}).get_json()["id"]
        cls.sa, cls.sb, cls.sc = mk("a@v66.test", "student", "Student A"), mk("b@v66.test", "student", "Student B"), mk("c@v66.test", "student", "Student C")
        for s, b in ((cls.sa, cls.b1), (cls.sb, cls.b1), (cls.sc, b2)): P("/api/enrollments", {"student_id": s, "batch_id": b})
        cls.sql("UPDATE enrollments SET enrolled_at='2026-09-01'")
        # December invoices exist (made at enrolment); copy them back to September, October and November
        for m in ("2026-09", "2026-10", "2026-11"):
            cls.sql("INSERT INTO invoices(enrollment_id,student_id,course_id,batch_id,period,description,kind,amount_mvr,discount_mvr,amount_due_mvr,due_date,status,created_at) "
                    "SELECT enrollment_id,student_id,course_id,batch_id,?,description,kind,amount_mvr,discount_mvr,amount_due_mvr,?,'unpaid',created_at FROM invoices WHERE period='2026-12' AND kind='monthly'", (m, m + "-10"))
        inv = lambda s, m: cls.sql("SELECT id FROM invoices WHERE student_id=? AND period=? AND kind='monthly'", (s, m))[0][0]
        pay = lambda s, m, amt, day: P("/api/payments", {"invoice_id": inv(s, m), "amount_mvr": amt, "method": "cash", "paid_on": day})
        for s, m, amt, day in ((cls.sa, "2026-09", 300, "2026-09-05"), (cls.sa, "2026-10", 300, "2026-10-05"), (cls.sa, "2026-11", 300, "2026-11-05"),
                               (cls.sb, "2026-09", 300, "2026-09-06"), (cls.sb, "2026-10", 100, "2026-10-06"),
                               (cls.sc, "2026-11", 200, "2026-11-02")):
            assert pay(s, m, amt, day).status_code == 201
        rt = cls.sql("SELECT id FROM revenue_types WHERE code='registration'")[0][0]
        assert P("/api/invoices/manual", {"customer_name": "Walk In", "revenue_type_id": rt, "amount_mvr": 50, "invoice_date": "2026-10-03", "paid": "1", "paid_on": "2026-10-03", "method": "cash"}).status_code == 201
        cls.F = cls.limited("fin@v66.test", "finance")

    @classmethod
    def limited(cls, email, perm):
        uid = cls.c.post("/api/users", json={"email": email, "password": PW, "full_name": "Limited", "role": "admin", "phone": "7771234"}, headers=cls.H).get_json()["id"]
        cls.sql("UPDATE users SET permissions=?, must_change_password=0 WHERE id=?", (perm, uid))
        return cls.tok(email, PW)

    @classmethod
    def tok(cls, login, pw):
        return {"Authorization": "Bearer " + cls.c.post("/api/auth/login", json={"login": login, "password": pw}).get_json()["token"]}

    @classmethod
    def sql(cls, q, a=()):
        con = sqlite3.connect(cls.path)
        try: r = con.execute(q, a).fetchall(); con.commit(); return r
        finally: con.close()

    def rep(self, q):
        r = self.c.get("/api/fees/payment-report?" + q, headers=self.H); self.assertEqual(r.status_code, 200, r.data[:200]); return r.get_json()

    def test_01_range_adds_up_month_by_month(self):
        d = self.rep("from=2026-09&to=2026-12")
        self.assertEqual((d["mode"], d["from"], d["to"], d["months"]), ("range", "2026-09", "2026-12", ["2026-09", "2026-10", "2026-11", "2026-12"]))
        self.assertEqual(len(d["rows"]), 12)                                                    # 3 students x 4 months
        singles = [self.rep(f"month={m}") for m in d["months"]]
        for k in ("due", "paid", "balance", "paid_count", "unpaid_count", "partial_count"):
            self.assertEqual(d["totals"][k], sum(s["totals"][k] for s in singles), k)
        self.assertEqual([m["paid"] for m in d["by_month"]], [600, 400, 500, 0])
        self.assertEqual([m["balance"] for m in d["by_month"]], [200, 400, 300, 800])
        self.assertEqual(d["by_month"][1]["other_paid"], 50); self.assertEqual(d["by_month"][1]["all_paid"], 450)
        self.assertEqual(d["totals"]["students"], 3)                                            # different students, not rows
        self.assertEqual((d["totals"]["paid"], d["totals"]["balance"]), (1500, 1700))
        st = {x["student_name"]: x for x in d["by_student"]}
        self.assertEqual((st["Student B"]["due"], st["Student B"]["paid"], st["Student B"]["balance"], st["Student B"]["unpaid_months"]),
                         (1200, 400, 800, ["2026-10", "2026-11", "2026-12"]))
        self.assertEqual(st["Student A"]["unpaid_months"], ["2026-12"]); self.assertTrue(st["Walk In"]["walk_in"])
        self.assertEqual(d["by_student"][0]["student_name"], "Student B")                     # most owed first
        self.assertEqual({r["month"] for r in d["other_rows"]}, {"2026-10"})

    def test_02_filters_all_and_limits(self):
        d = self.rep("from=2026-09&to=2026-12&status=unpaid")
        self.assertTrue(all(r["status"] == "unpaid" for r in d["rows"])); self.assertEqual(len(d["rows"]), 6)
        d = self.rep(f"from=2026-09&to=2026-12&course_id={self.co2}")
        self.assertEqual({r["student_name"] for r in d["rows"]}, {"Student C"})
        d = self.rep(f"from=2026-10&to=2026-11&batch_id={self.b1}"); self.assertEqual(len(d["rows"]), 4)
        a = self.rep("range=all")
        self.assertEqual((a["mode"], a["from"], a["to"], a["trimmed"]), ("all", "2026-09", "2026-12", False))
        self.assertEqual(a["totals"]["paid"], 1500)
        one = self.rep("from=2026-11"); self.assertEqual(one["months"], ["2026-11"])          # only one end: that month
        for q, msg in (("from=2026-12&to=2026-09", "before"), ("from=2023-12&to=2026-12", "at most 36"), ("from=2026-13&to=2026-12", "From month"), ("from=2026-09&to=26-12", "To month")):
            r = self.c.get("/api/fees/payment-report?" + q, headers=self.H); self.assertEqual(r.status_code, 400, q); self.assertIn(msg, r.get_json()["error"])
        self.assertEqual(self.c.get("/api/fees/payment-report?range=all", headers=self.F).status_code, 403)

    def test_03_one_month_unchanged(self):
        d = self.rep("month=2026-10")
        self.assertEqual((d["mode"], d["month"], d["months"]), ("month", "2026-10", ["2026-10"]))
        self.assertEqual(len(d["by_month"]), 1); self.assertEqual(d["totals"]["students"], 3)
        self.assertEqual(self.rep("")["month"], "2026-12")                                    # default: this month

    def test_04_downloads(self):
        r = self.c.get("/api/fees/payment-report.csv?from=2026-09&to=2026-12", headers=self.H)
        self.assertEqual(r.status_code, 200); self.assertIn("payments-2026-09_to_2026-12.csv", r.headers["Content-Disposition"])
        rows = list(csv.reader(io.StringIO(r.get_data(as_text=True).lstrip("﻿"))))
        self.assertEqual(len(rows), 1 + 12 + 1)                                                 # header, 12 fees, 1 other invoice
        self.assertEqual(sorted({x[5] for x in rows[1:]}), ["2026-09", "2026-10", "2026-11", "2026-12"])
        from openpyxl import load_workbook
        r = self.c.get("/api/fees/payment-report.xlsx?from=2026-09&to=2026-12", headers=self.H)
        wb = load_workbook(io.BytesIO(r.data)); self.assertEqual(wb.sheetnames, ["Payments", "By month", "By student"])
        bm = [row for row in wb["By month"].iter_rows(min_row=2, values_only=True)]
        self.assertEqual([x[0] for x in bm], ["2026-09", "2026-10", "2026-11", "2026-12", "Total"]); self.assertEqual(bm[-1][3], 1500)
        self.assertEqual(wb["By student"]["B2"].value, "Student B")
        r = self.c.get("/api/fees/payment-report.xlsx?month=2026-10", headers=self.H)
        self.assertEqual(len(load_workbook(io.BytesIO(r.data)).sheetnames), 1)                 # one month: one sheet, as before
        r = self.c.get("/api/fees/payment-report.pdf?range=all", headers=self.H); self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data.startswith(b"%PDF"))
        self.assertTrue(self.sql("SELECT 1 FROM audit_log WHERE action='export_payment_report' AND detail LIKE '%2026-09_to_2026-12%'"))


if __name__ == "__main__":
    unittest.main()
