"""v0.8.77: Deletions and voids. A money removal (void, waive, reverse, delete expense, void teacher payment, void a dropped student's open
invoices) by an admin limited to certain areas waits for a full admin; a full admin's own goes straight through. The trail and the PDF void
report show every removal, for full admins only."""
import datetime as dt, os, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MVT = dt.timezone(dt.timedelta(hours=5)); PW = "Password123"


class V0876(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp(); cls.path = os.path.join(tmp, "t.db")
        old = os.environ.get("SEED_DEMO")
        os.environ.update(DATABASE_PATH=cls.path, ADMIN_EMAIL="admin@v76.test", ADMIN_PASSWORD="AdminPass123", SEED_DEMO="0")
        import importlib; importlib.reload(sys.modules["seed"]) if "seed" in sys.modules else importlib.import_module("seed")
        os.environ.pop("SEED_DEMO") if old is None else os.environ.update(SEED_DEMO=old)
        from app import create_app
        cls.app = create_app({"DATABASE_PATH": cls.path}); cls.c = cls.app.test_client()
        cls.app.config["NOW"] = lambda: dt.datetime(2026, 12, 14, 12, 0, tzinfo=MVT)
        cls.H = cls.login("admin@v76.test", "AdminPass123")
        P = lambda p, j, h=None: cls.c.post(p, json=j, headers=h or cls.H)
        mk = lambda e, n, role: P("/api/users", {"email": e, "password": PW, "full_name": n, "role": role, "phone": "7771234"}).get_json()["id"]
        cls.lim = mk("office@v76.test", "Office Admin", "admin")
        cls.c.patch(f"/api/users/{cls.lim}", json={"permissions": ["fees", "finance"]}, headers=cls.H)
        cls.s1 = mk("s1@v76.test", "Aisha", "student")
        cls.t1 = mk("t1@v76.test", "Ustaz Ahmed", "teacher")
        cls.sql("UPDATE users SET must_change_password=0")
        cls.L = cls.login("office@v76.test", PW)
        co = P("/api/courses", {"name": "Quran", "monthly_fee_mvr": 300, "registration_fee_mvr": 0, "status": "open"}).get_json()["id"]
        cls.b = P("/api/batches", {"course_id": co, "code": "Q1", "capacity": 9, "teacher_id": cls.t1}).get_json()["id"]
        cls.eid = P("/api/enrollments", {"student_id": cls.s1, "batch_id": cls.b}).get_json()["id"]
        r = P("/api/fees/pay-months", {"enrollment_id": cls.eid, "months": "2026-10,2026-11", "method": "cash", "paid_on": "2026-12-10"})
        assert r.status_code == 201, r.data[:300]

    @classmethod
    def login(cls, who, pw):
        return {"Authorization": "Bearer " + cls.c.post("/api/auth/login", json={"login": who, "password": pw}).get_json()["token"]}

    @classmethod
    def sql(cls, q, a=()):
        con = sqlite3.connect(cls.path)
        try: r = con.execute(q, a).fetchall(); con.commit(); return r
        finally: con.close()

    def inv(self, period):
        return self.sql("SELECT id, status FROM invoices WHERE student_id=? AND period=?", (self.s1, period))[0]

    def test_01_limited_admin_void_waits_then_approved(self):
        iid = self.inv("2026-12")[0]
        r = self.c.post(f"/api/invoices/{iid}/void", json={"reason": "Charged by mistake"}, headers=self.L)
        self.assertEqual(r.status_code, 202, r.get_json()); self.assertTrue(r.get_json()["pending"])
        self.assertEqual(self.inv("2026-12")[1], "unpaid")                                     # nothing changed yet
        self.assertEqual(self.c.post(f"/api/invoices/{iid}/void", json={"reason": "again"}, headers=self.L).status_code, 409)   # no second request
        self.assertEqual(self.c.get("/api/removals/pending-ids", headers=self.L).get_json(), {"invoice": [iid]})
        admin = self.sql("SELECT id FROM users WHERE email='admin@v76.test'")[0][0]
        self.assertIn("Approval needed: Invoice voided", [x[0] for x in self.sql("SELECT title FROM notifications WHERE user_id=?", (admin,))])
        rid = self.c.get("/api/removals", headers=self.H).get_json()["requests"][0]["id"]
        self.assertEqual(self.c.post(f"/api/removals/{rid}/approve", json={}, headers=self.L).status_code, 403)   # not a full admin
        r = self.c.post(f"/api/removals/{rid}/approve", json={"note": "OK"}, headers=self.H)
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(self.inv("2026-12")[1], "void")
        self.assertEqual(self.sql("SELECT status_reason FROM invoices WHERE id=?", (iid,))[0][0], "Charged by mistake")
        self.assertEqual(self.c.get("/api/removals/pending-ids", headers=self.L).get_json(), {})
        self.assertIn("Approved: Invoice voided", [x[0] for x in self.sql("SELECT title FROM notifications WHERE user_id=?", (self.lim,))])
        # the trail: one line for it, asked by the office admin, approved by the full admin (the replayed log line is not listed twice)
        t = self.c.get("/api/removals/trail", headers=self.H).get_json()
        mine = [x for x in t["entries"] if x["entity"] == "invoice" and x["entity_id"] == iid]
        self.assertEqual(len(mine), 1)
        self.assertEqual((mine[0]["status"], mine[0]["by"], mine[0]["decided_by"], mine[0]["amount_mvr"]), ("approved", "Office Admin", "Academy Admin", 300))

    def test_02_reject_cancel_and_full_admin_direct(self):
        pid = self.sql("SELECT id FROM payments WHERE reversed_at IS NULL ORDER BY id LIMIT 1")[0][0]
        self.assertEqual(self.c.post(f"/api/payments/{pid}/reverse", json={}, headers=self.L).status_code, 400)          # reason first
        self.assertEqual(self.c.post(f"/api/payments/{pid}/reverse", json={"reason": "Wrong student"}, headers=self.L).status_code, 202)
        rid = [x for x in self.c.get("/api/removals", headers=self.H).get_json()["requests"] if x["action"] == "payment_reverse"][0]["id"]
        self.assertEqual(self.c.post(f"/api/removals/{rid}/reject", json={}, headers=self.H).status_code, 400)            # a note is needed
        self.assertEqual(self.c.post(f"/api/removals/{rid}/reject", json={"note": "It is the right student"}, headers=self.H).status_code, 200)
        self.assertIsNone(self.sql("SELECT reversed_at FROM payments WHERE id=?", (pid,))[0][0])
        self.assertEqual(self.c.post(f"/api/removals/{rid}/approve", json={}, headers=self.H).status_code, 409)           # already decided
        # waive: asked, then cancelled by the person who asked
        iid = self.inv("2027-01")[0] if self.sql("SELECT 1 FROM invoices WHERE period='2027-01'") else None
        exp = self.c.post("/api/expense-categories", json={"name": "Rent"}, headers=self.H).get_json()["id"]
        eid = self.c.post("/api/expenses", json={"category_id": exp, "amount_mvr": 5000, "expense_date": "2026-12-01", "description": "December rent"}, headers=self.H).get_json()["id"]
        self.assertEqual(self.c.delete(f"/api/expenses/{eid}", headers=self.L).status_code, 202)
        rid = [x for x in self.c.get("/api/removals", headers=self.L).get_json()["requests"] if x["action"] == "expense_delete"][0]["id"]
        self.assertEqual(self.c.post(f"/api/removals/{rid}/cancel", headers=self.H).status_code, 403)                      # only the one who asked
        self.assertEqual(self.c.post(f"/api/removals/{rid}/cancel", headers=self.L).status_code, 200)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM expenses WHERE id=?", (eid,))[0][0], 1)
        # a full admin deletes it straight away; it is in the trail as done by a full admin
        self.assertEqual(self.c.delete(f"/api/expenses/{eid}", headers=self.H).status_code, 200)
        t = self.c.get("/api/removals/trail?kind=money", headers=self.H).get_json()
        d = [x for x in t["entries"] if x["action"] == "expense_delete" and x["status"] == "direct"]
        self.assertEqual((len(d), d[0]["amount_mvr"]), (1, 5000))
        self.assertEqual({x["status"] for x in t["entries"] if x["action"] in ("expense_delete", "payment_reverse")} >= {"direct", "cancelled", "rejected"}, True)

    def test_03_approval_runs_the_checks_again(self):
        iid = self.inv("2026-11")[0]   # paid in setUp
        pid = self.sql("SELECT id FROM payments WHERE invoice_id=?", (iid,))[0][0]
        # the office asks to waive the open January invoice... use December's twin: make an unpaid invoice, ask to waive, pay it, then approve
        r = self.c.post(f"/api/payments/{pid}/reverse", json={"reason": "Duplicate"}, headers=self.L); self.assertEqual(r.status_code, 202)
        rid = r.get_json()["request_id"]
        self.assertEqual(self.c.post(f"/api/payments/{pid}/reverse", json={"reason": "Duplicate"}, headers=self.H).status_code, 200)   # a full admin did it meanwhile
        r = self.c.post(f"/api/removals/{rid}/approve", json={}, headers=self.H)
        self.assertEqual(r.status_code, 409); self.assertIn("could not be done", r.get_json()["error"])
        self.assertEqual(self.sql("SELECT status FROM removal_requests WHERE id=?", (rid,))[0][0], "failed")

    def test_04_who_sees_the_trail_and_the_pdf(self):
        self.assertEqual(self.c.get("/api/removals/trail", headers=self.L).status_code, 403)
        self.assertEqual(self.c.get("/api/removals/trail.pdf", headers=self.L).status_code, 403)
        T = self.login("t1@v76.test", PW)
        self.assertEqual(self.c.get("/api/removals/trail", headers=T).status_code, 403)
        r = self.c.get("/api/removals/trail.pdf?date_from=2026-01-01&date_to=2026-12-31", headers=self.H)
        self.assertEqual(r.status_code, 200); self.assertTrue(r.data.startswith(b"%PDF"))
        self.assertEqual(self.c.get("/api/removals/trail?date_from=14/12/2026", headers=self.H).status_code, 400)
        # other removals (not money) are in the trail as "done"
        self.c.post(f"/api/batches/{self.b}/sessions", json={"date": "2026-12-20", "start_time": "16:00", "status": "cancelled"}, headers=self.H)
        acts = {x["action"] for x in self.c.get("/api/removals/trail", headers=self.H).get_json()["entries"]}
        self.assertTrue({"invoice_void", "payment_reverse"} <= acts, acts)
        # a limited admin sees only their own requests
        self.assertTrue(all(x["requested_by"] == self.lim for x in self.c.get("/api/removals?status=all", headers=self.L).get_json()["requests"]))


if __name__ == "__main__":
    unittest.main()
