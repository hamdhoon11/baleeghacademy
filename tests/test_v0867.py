"""v0.8.67: money received in one month for other fee months. Fees -> Record payment -> Pay for months (months with no invoice yet get one,
then each is paid in full, all or nothing), and Move a payment to the month it was really for. The payment report and fee grid follow."""
import datetime as dt, io, os, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MVT = dt.timezone(dt.timedelta(hours=5))
PW = "Password123"


class V0867(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp(); cls.path = os.path.join(tmp, "t.db")
        old = os.environ.get("SEED_DEMO")
        os.environ.update(DATABASE_PATH=cls.path, ADMIN_EMAIL="admin@v67.test", ADMIN_PASSWORD="AdminPass123", SEED_DEMO="0")
        import importlib; importlib.reload(sys.modules["seed"]) if "seed" in sys.modules else importlib.import_module("seed")
        os.environ.pop("SEED_DEMO") if old is None else os.environ.update(SEED_DEMO=old)
        from app import create_app
        cls.app = create_app({"DATABASE_PATH": cls.path}); cls.c = cls.app.test_client()
        cls.app.config["NOW"] = lambda: dt.datetime(2026, 12, 10, 12, 0, tzinfo=MVT)
        cls.sql("UPDATE users SET must_change_password=0")
        cls.H = cls.tok("admin@v67.test", "AdminPass123")
        P = lambda p, j: cls.c.post(p, json=j, headers=cls.H)
        co = P("/api/courses", {"name": "Months Test", "code": "MT1", "monthly_fee_mvr": 350, "status": "open"}).get_json()["id"]
        b = P("/api/batches", {"course_id": co, "code": "M1", "capacity": 9}).get_json()["id"]
        mk = lambda e, n: P("/api/users", {"email": e, "password": PW, "full_name": n, "role": "student", "phone": "7771234"}).get_json()["id"]
        cls.sa, cls.sb = mk("a@v67.test", "Student A"), mk("b@v67.test", "Student B")
        cls.ea = P("/api/enrollments", {"student_id": cls.sa, "batch_id": b}).get_json()["id"]
        cls.eb = P("/api/enrollments", {"student_id": cls.sb, "batch_id": b}).get_json()["id"]
        cls.F = cls.limited("fin@v67.test", "finance")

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

    def pay(self, eid, months, h=None, **kw):
        return self.c.post("/api/fees/pay-months", json={"enrollment_id": eid, "months": months, "method": "cash", "paid_on": "2026-11-20", **kw}, headers=h or self.H)

    def test_01_months_state(self):
        d = self.c.get(f"/api/fees/pay-months?student_id={self.sa}", headers=self.H).get_json()
        e = d["enrolments"][0]
        st = {m["month"]: m for m in e["months"]}
        self.assertEqual(st["2026-12"]["state"], "open"); self.assertEqual(st["2026-09"]["state"], "none")
        self.assertTrue(st["2026-09"]["before_start"]); self.assertEqual(st["2026-09"]["due"], 350)
        self.assertIn("2027-03", st); self.assertNotIn("2027-04", st)                          # three months ahead
        self.assertEqual(min(st), "2026-06")                                                    # six months before the start
        self.assertEqual(self.c.get("/api/fees/pay-months?student_id=99999", headers=self.H).status_code, 404)
        self.assertEqual(self.c.get(f"/api/fees/pay-months?student_id={self.sa}", headers=self.F).status_code, 403)

    def test_02_pay_several_months(self):
        n_notes = self.sql("SELECT COUNT(*) FROM notifications WHERE user_id=?", (self.sa,))[0][0]   # December's invoice message from enrolment
        r = self.pay(self.ea, "2026-09,2026-10,2026-11", reference="BML123")
        self.assertEqual(r.status_code, 201, r.get_json()); j = r.get_json()
        self.assertEqual((j["total_mvr"], j["made"], len(j["payments"])), (1050, ["2026-09", "2026-10", "2026-11"], 3))
        rows = self.sql("SELECT i.period, i.status, p.paid_on, p.reference FROM payments p JOIN invoices i ON i.id=p.invoice_id WHERE i.student_id=? ORDER BY i.period", (self.sa,))
        self.assertEqual(rows, [("2026-09", "paid", "2026-11-20", "BML123"), ("2026-10", "paid", "2026-11-20", "BML123"), ("2026-11", "paid", "2026-11-20", "BML123")])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM notifications WHERE user_id=?", (self.sa,))[0][0], n_notes)   # no "new invoice to pay" for the months made
        self.assertTrue(self.sql("SELECT 1 FROM audit_log WHERE action='pay_months' AND entity_id=?", (self.ea,)))
        # the payment report by fee month and the grid show September to November paid, December still open
        rep = self.c.get("/api/fees/payment-report?from=2026-09&to=2026-12", headers=self.H).get_json()
        self.assertEqual({r["month"]: r["status"] for r in rep["rows"] if r["student_id"] == self.sa}, {"2026-09": "paid", "2026-10": "paid", "2026-11": "paid", "2026-12": "unpaid"})
        g = self.c.get("/api/fees/status-grid?end=2026-12&months=4", headers=self.H).get_json()
        cells = [p for b in g["batches"] for p in b["students"] if p["student_id"] == self.sa][0]["cells"]
        self.assertEqual({m: x["status"] for m, x in cells.items()}, {"2026-09": "paid", "2026-10": "paid", "2026-11": "paid", "2026-12": "unpaid"})
        # a month already paid stops the whole payment: nothing saved
        n = self.sql("SELECT COUNT(*) FROM payments")[0][0]
        r = self.pay(self.ea, "2026-11,2026-12"); self.assertEqual(r.status_code, 409); self.assertIn("November 2026 is already paid", r.get_json()["error"])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM payments")[0][0], n)
        self.assertEqual(self.sql("SELECT status FROM invoices WHERE student_id=? AND period='2026-12'", (self.sa,))[0][0], "unpaid")

    def test_03_part_payment_and_refusals(self):
        r = self.pay(self.eb, "2026-08", amount_mvr=200); self.assertEqual(r.status_code, 201)
        self.assertEqual(self.sql("SELECT status, paid_mvr FROM invoices WHERE student_id=? AND period='2026-08'", (self.sb,))[0], ("unpaid", 200))
        for months, extra, msg in (("2026-08,2026-09", {"amount_mvr": 100}, "leave the amount empty"), ("", {}, "Tick the months"), ("2024-01", {}, "choose a month between"),
                                   ("2027-04", {}, "choose a month between"), ("26-08", {}, "like 2026-09")):
            r = self.pay(self.eb, months, **extra); self.assertIn(r.status_code, (400, 409), months); self.assertIn(msg, r.get_json()["error"])
        self.assertEqual(self.pay(self.eb, "2026-09", amount_mvr=400).status_code, 400)          # more than the month's fee
        self.assertEqual(self.sql("SELECT COUNT(*) FROM invoices WHERE student_id=? AND period='2026-09'", (self.sb,))[0][0], 0)   # rolled back
        self.assertEqual(self.pay(self.eb, "2026-09", h=self.F).status_code, 403)
        self.assertEqual(self.c.post("/api/fees/pay-months", json={"enrollment_id": 99999, "months": "2026-09"}, headers=self.H).status_code, 404)

    def test_04_with_slip(self):
        r = self.c.post("/api/fees/pay-months", data={"enrollment_id": str(self.eb), "months": "2026-06,2026-07", "method": "bank_transfer", "paid_on": "2026-11-21",
                                                       "file": (io.BytesIO(b"%PDF-1.4 slip"), "slip.pdf")}, headers=self.H, content_type="multipart/form-data")
        self.assertEqual(r.status_code, 201, r.get_json())
        s = self.sql("SELECT COUNT(*), COUNT(DISTINCT file) FROM payment_slips WHERE student_id=? AND status='verified'", (self.sb,))[0]
        self.assertEqual(s, (2, 1))                                                             # one slip, shown on both payments

    def test_05_move_payment(self):
        # a November payment that was really for October
        nov = self.sql("SELECT id FROM invoices WHERE student_id=? AND period='2026-12'", (self.sb,))[0][0]
        self.sql("UPDATE invoices SET period='2026-11' WHERE id=?", (nov,))                    # B's November invoice
        pid = self.c.post("/api/payments", json={"invoice_id": nov, "amount_mvr": 350, "method": "cash", "paid_on": "2026-11-03"}, headers=self.H).get_json()["payment"]["id"]
        mv = lambda j, h=None: self.c.post(f"/api/payments/{pid}/move", json=j, headers=h or self.H)
        self.assertEqual(mv({"month": "2026-10"}).status_code, 400)                             # a reason is needed
        r = mv({"month": "2026-10", "reason": "Paid in November for October"}); self.assertEqual(r.status_code, 200, r.get_json())
        j = r.get_json(); self.assertEqual((j["from_month"], j["to_month"], j["made"]), ("2026-11", "2026-10", True))
        self.assertEqual(self.sql("SELECT i.period, p.receipt_no IS NOT NULL, p.paid_on FROM payments p JOIN invoices i ON i.id=p.invoice_id WHERE p.id=?", (pid,))[0], ("2026-10", 1, "2026-11-03"))
        self.assertEqual(self.sql("SELECT status, paid_mvr FROM invoices WHERE id=?", (nov,))[0], ("unpaid", 0))   # November is owed again
        self.assertTrue(self.sql("SELECT 1 FROM audit_log WHERE action='payment_move' AND entity_id=?", (pid,)))
        self.assertEqual(mv({"month": "2026-10", "reason": "again"}).status_code, 400)          # already there
        self.assertEqual(mv({"month": "2026-08", "reason": "partly paid month"}).status_code, 409)   # August has only 150 left
        self.assertIn("only MVR 150", mv({"month": "2026-08", "reason": "partly paid month"}).get_json()["error"])
        self.assertEqual(mv({"month": "2026-07", "reason": "paid month"}).status_code, 409)     # July is paid
        self.assertEqual(mv({"month": "2026-09", "reason": "x y z"}, self.F).status_code, 403)
        # a registration fee or a reversed payment cannot be moved
        self.c.post(f"/api/payments/{pid}/reverse", json={"reason": "test reverse"}, headers=self.H)
        self.assertIn("reversed", mv({"month": "2026-09", "reason": "after reverse"}).get_json()["error"])


if __name__ == "__main__":
    unittest.main()
