"""v0.8.81: payments marked paid without a slip are listed in Record payment ("Payments without a slip"); a slip can be attached later, to one
payment or to several at once; "No slip needed" (with a reason) takes a payment off the list, and can be undone. Cash is listed only when asked.
The fee grid marks paid months without a slip; the payment list says which need one."""
import datetime as dt, io, os, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

MVT = dt.timezone(dt.timedelta(hours=5))
PW = "Password123"
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n" + b"x" * 50
PNG = b"\x89PNG\r\n\x1a\n" + b"slip" * 40


class MissingSlips(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp(); cls.path = os.path.join(tmp, "t.db")
        old = os.environ.get("SEED_DEMO")
        os.environ.update(DATABASE_PATH=cls.path, ADMIN_EMAIL="admin@s81.test", ADMIN_PASSWORD="AdminPass123", SEED_DEMO="0")
        import importlib; importlib.reload(sys.modules["seed"]) if "seed" in sys.modules else importlib.import_module("seed")
        os.environ.pop("SEED_DEMO") if old is None else os.environ.update(SEED_DEMO=old)
        from app import create_app
        cls.app = create_app({"DATABASE_PATH": cls.path, "UPLOAD_DIR": os.path.join(tmp, "up")}); cls.c = cls.app.test_client()
        cls.app.config["NOW"] = lambda: dt.datetime(2026, 11, 13, 17, 0, tzinfo=MVT)
        cls.H = cls.tok("admin@s81.test", "AdminPass123")
        P = lambda p, j: cls.c.post(p, json=j, headers=cls.H)
        mk = lambda e, role, **kw: P("/api/users", {"email": e, "password": PW, "full_name": kw.pop("name", e.split("@")[0]), "role": role, **kw}).get_json()["id"]
        cls.t1 = mk("t1@s81.test", "teacher")
        cls.s1 = mk("s1@s81.test", "student", name="Hawwa Ali")
        cls.s2 = mk("s2@s81.test", "student", name="Ibrahim Naseem")
        cls.lim = mk("lim@s81.test", "admin", name="No Fees", permissions=["admissions"])
        con = sqlite3.connect(cls.path); con.execute("UPDATE users SET must_change_password=0"); con.commit(); con.close()
        course = P("/api/courses", {"name": "Arabic", "monthly_fee_mvr": 500, "status": "open"}).get_json()["id"]
        cls.b1 = P("/api/batches", {"course_id": course, "code": "A1", "teacher_id": cls.t1, "capacity": 9, "days": "Wed", "start_time": "16:00"}).get_json()["id"]
        for s in (cls.s1, cls.s2):
            r = cls.c.post("/api/enrollments", json={"student_id": s, "batch_id": cls.b1, "start_date": "2026-08-05"}, headers=cls.H)
            assert r.status_code == 201, r.get_json()
        cls.L = cls.tok("lim@s81.test", PW)

    @classmethod
    def tok(cls, login, pw):
        return {"Authorization": "Bearer " + cls.c.post("/api/auth/login", json={"login": login, "password": pw}).get_json()["token"]}

    def invs(self, sid):
        return sorted(self.c.get(f"/api/invoices?student_id={sid}&status=all", headers=self.H).get_json(), key=lambda i: i["period"])

    def pay(self, iids, method="bank_transfer", file=None):
        d = {"invoice_ids": ",".join(str(i) for i in iids), "method": method, "paid_on": "2026-11-10"}
        if file: d["file"] = (io.BytesIO(file[1]), file[0])
        r = self.c.post("/api/payments/mark-paid", data=d, headers=self.H, content_type="multipart/form-data")
        self.assertEqual(r.status_code, 201, r.get_json()); return r.get_json()["payments"]

    def missing(self, q=""):
        r = self.c.get("/api/payments/missing-slips" + q, headers=self.H); self.assertEqual(r.status_code, 200, r.get_json()); return r.get_json()

    def attach(self, pids, data=PDF, name="slip.pdf", hdr=None):
        return self.c.post("/api/payments/slip", data={"payment_ids": ",".join(str(p) for p in pids), "file": (io.BytesIO(data), name)}, headers=hdr or self.H,
                           content_type="multipart/form-data")

    def test_01_listed_attached_later_and_no_slip(self):
        a = self.invs(self.s1)
        with_slip = self.pay([a[0]["id"]], file=("aug.png", PNG))[0]                       # August: slip attached while marking paid
        sep, octo = self.pay([a[1]["id"]])[0], self.pay([a[2]["id"]])[0]                     # September, October: no slip
        cash = self.pay([a[3]["id"]], method="cash")[0]                                       # November: cash
        m = self.missing()
        ids = [p["id"] for p in m["payments"]]
        self.assertIn(sep["id"], ids); self.assertIn(octo["id"], ids)
        self.assertNotIn(with_slip["id"], ids); self.assertNotIn(cash["id"], ids)           # cash is not listed by default
        self.assertGreaterEqual(m["cash_without_slip"], 1)
        self.assertIn(cash["id"], [p["id"] for p in self.missing("?include_cash=1")["payments"]])
        row = [p for p in m["payments"] if p["id"] == sep["id"]][0]
        self.assertEqual((row["student_name"], row["period"], row["amount_mvr"], row["batch_code"]), ("Hawwa Ali", "2026-09", 500, "A1"))
        # the payment list says which need a slip
        pl = {p["id"]: p for p in self.c.get("/api/payments", headers=self.H).get_json()}
        self.assertTrue(pl[sep["id"]]["needs_slip"]); self.assertFalse(pl[with_slip["id"]]["needs_slip"]); self.assertFalse(pl[cash["id"]]["needs_slip"])
        # the grid marks paid months without a slip
        g = self.c.get(f"/api/fees/status-grid?batch_id={self.b1}&months=all", headers=self.H).get_json()
        cells = [b for b in g["batches"] if b["batch_id"] == self.b1][0]
        studs = cells["students"].values() if isinstance(cells["students"], dict) else cells["students"]
        hawwa = [p for p in studs if p["name"] == "Hawwa Ali"][0]["cells"]
        self.assertTrue(hawwa["2026-09"]["noslip"]); self.assertFalse(hawwa["2026-08"]["noslip"]); self.assertFalse(hawwa["2026-11"]["noslip"])
        # attach the September slip later: the payment leaves the list, the slip is verified (never in Slips to check), and is viewable
        r = self.attach([sep["id"]]); self.assertEqual(r.status_code, 201, r.get_json())
        sid = r.get_json()["attached"][0]["slip_id"]
        self.assertNotIn(sep["id"], [p["id"] for p in self.missing()["payments"]])
        s = sqlite3.connect(self.path).execute("SELECT status, amount_mvr, transfer_date FROM payment_slips WHERE id=?", (sid,)).fetchone()
        self.assertEqual(s, ("verified", 500, "2026-11-10"))
        self.assertEqual(self.c.get(f"/api/slips/{sid}/file", headers=self.H).status_code, 200)
        self.assertNotIn(sid, [x["id"] for x in self.c.get("/api/slips", headers=self.H).get_json()])   # not in the queue to check
        self.assertEqual(self.attach([sep["id"]]).status_code, 409)                              # it already has one
        # no slip needed: needs a reason, leaves the list, undo puts it back
        self.assertEqual(self.c.post(f"/api/payments/{octo['id']}/no-slip", json={}, headers=self.H).status_code, 400)
        self.assertEqual(self.c.post(f"/api/payments/{octo['id']}/no-slip", json={"reason": "Paid by cheque"}, headers=self.H).status_code, 200)
        self.assertNotIn(octo["id"], [p["id"] for p in self.missing()["payments"]])
        p = {p["id"]: p for p in self.c.get("/api/payments", headers=self.H).get_json()}[octo["id"]]
        self.assertEqual(p["no_slip_reason"], "Paid by cheque"); self.assertFalse(p["needs_slip"])
        self.c.post(f"/api/payments/{octo['id']}/no-slip", json={"undo": True}, headers=self.H)
        self.assertIn(octo["id"], [p["id"] for p in self.missing()["payments"]])

    def test_02_one_slip_for_several_payments_and_rules(self):
        b = self.invs(self.s2)
        ps = [self.pay([i["id"]])[0] for i in b[:3]]
        r = self.attach([p["id"] for p in ps], data=PNG, name="one transfer.png")
        self.assertEqual(r.status_code, 201, r.get_json()); self.assertEqual(len(r.get_json()["attached"]), 3)
        left = [p["id"] for p in self.missing()["payments"]]
        self.assertFalse(any(p["id"] in left for p in ps))
        files = sqlite3.connect(self.path).execute(f"SELECT DISTINCT file FROM payment_slips WHERE id IN ({','.join(str(a['slip_id']) for a in r.get_json()['attached'])})").fetchall()
        self.assertEqual(len(files), 1)                                                            # stored once
        # the same file again on another payment: allowed, with a warning
        p4 = self.pay([b[3]["id"]])[0]
        self.assertEqual(self.c.post("/api/payments/slip", data={"payment_ids": str(p4["id"])}, headers=self.H, content_type="multipart/form-data").status_code, 400)   # no file
        self.assertEqual(self.attach([p4["id"]], data=b"not a picture", name="slip.exe").status_code, 400)                                                         # wrong type
        r = self.attach([p4["id"]], data=PNG, name="again.png")
        self.assertEqual(r.status_code, 201); self.assertTrue(r.get_json()["warnings"])
        # refused: a reversed payment, an unknown one, no Fees permission
        cash = [p for p in self.c.get("/api/payments", headers=self.H).get_json() if p["method"] == "cash" and not p["reversed_at"]][0]   # test_01's cash payment, no slip
        rv = self.c.post(f"/api/payments/{cash['id']}/reverse", json={"reason": "wrong student"}, headers=self.H)
        self.assertEqual(rv.status_code, 200, rv.get_json())
        self.assertEqual(self.attach([cash["id"]]).status_code, 409)
        self.assertNotIn(cash["id"], [p["id"] for p in self.missing("?include_cash=1")["payments"]])   # a reversed payment is not missing a slip
        self.assertEqual(self.attach([999999]).status_code, 404)
        self.assertEqual(self.c.get("/api/payments/missing-slips", headers=self.L).status_code, 403)
        self.assertEqual(self.attach([p4["id"]], hdr=self.L).status_code, 403)
        # every step is in the activity log
        acts = [r[0] for r in sqlite3.connect(self.path).execute("SELECT action FROM audit_log WHERE action LIKE 'payment_%slip%'")]
        for x in ("payment_slip_attach", "payment_no_slip", "payment_no_slip_undo"): self.assertIn(x, acts)

    def test_03_filters(self):
        self.assertTrue(all(p["batch_code"] == "A1" for p in self.missing(f"?batch_id={self.b1}")["payments"]))
        self.assertEqual(self.missing("?batch_id=none")["payments"], [])
        self.assertTrue(all("hawwa" in p["student_name"].lower() for p in self.missing("?q=hawwa")["payments"]))


if __name__ == "__main__":
    unittest.main()
