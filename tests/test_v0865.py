"""v0.8.65: Admissions by course and batch: counts by status, seats, the seat-offer WhatsApp message (standard and from Settings), the contact log,
moving a waitlisted applicant to another batch (also of another course), the Excel, permissions, removing the person who contacted."""
import datetime as dt, io, os, sqlite3, sys, tempfile, unittest
from urllib.parse import unquote
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MVT = dt.timezone(dt.timedelta(hours=5))
PW = "Password123"


class V0865(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp(); cls.path = os.path.join(tmp, "t.db")
        old = os.environ.get("SEED_DEMO")
        os.environ.update(DATABASE_PATH=cls.path, ADMIN_EMAIL="admin@v65.test", ADMIN_PASSWORD="AdminPass123", SEED_DEMO="0")
        import importlib; importlib.reload(sys.modules["seed"]) if "seed" in sys.modules else importlib.import_module("seed")
        os.environ.pop("SEED_DEMO") if old is None else os.environ.update(SEED_DEMO=old)
        from app import create_app
        cls.app = create_app({"DATABASE_PATH": cls.path}); cls.c = cls.app.test_client()
        cls.app.config["NOW"] = lambda: dt.datetime(2026, 12, 5, 11, 0, tzinfo=MVT)
        cls.sql("UPDATE users SET must_change_password=0")
        cls.H = cls.tok("admin@v65.test", "AdminPass123")
        P = lambda p, j: cls.c.post(p, json=j, headers=cls.H).get_json()
        cls.co = P("/api/courses", {"name": "Quran Test", "level": "L1", "code": "QT1", "monthly_fee_mvr": 350, "registration_fee_mvr": 200, "status": "open"})["id"]
        cls.co2 = P("/api/courses", {"name": "Dhivehi Test", "code": "DT1", "monthly_fee_mvr": 300, "registration_fee_mvr": 0, "status": "open"})["id"]
        cls.b1 = P("/api/batches", {"course_id": cls.co, "code": "B1", "capacity": 1, "days": "Tue,Sun", "start_time": "16:00", "end_time": "17:30", "start_date": "2027-01-10"})["id"]
        cls.b2 = P("/api/batches", {"course_id": cls.co, "code": "B2", "capacity": 5, "days": "Mon,Wed", "start_time": "09:00"})["id"]
        cls.b3 = P("/api/batches", {"course_id": cls.co2, "code": "D1", "capacity": 5})["id"]
        cls.c.put("/api/settings", json={"bank_name": "Test Bank", "bank_account_name": "Test Academy", "bank_account_number": "0000000001"}, headers=cls.H)
        s = P("/api/users", {"email": "s1@v65.test", "password": PW, "full_name": "Seated One", "role": "student", "phone": "7771234"})["id"]
        P("/api/enrollments", {"student_id": s, "batch_id": cls.b1})                     # B1 is now full
        con = sqlite3.connect(cls.path)
        for ref, name, st, cid, bid, minor, gph in (("R1", "Applicant Pending", "pending", cls.co, cls.b1, 0, None), ("R2", "Applicant Wait", "waitlist", cls.co, cls.b1, 0, None),
                                                    ("R3", "Applicant Minor", "waitlist", cls.co, None, 1, "7779999"), ("R4", "Applicant Done", "approved", cls.co, cls.b2, 0, None),
                                                    ("R5", "Applicant No", "rejected", cls.co2, cls.b3, 0, None)):
            con.execute("INSERT INTO applications(ref,full_name,date_of_birth,is_minor,phone,email,course_id,batch_id,status,guardian_phone,reject_reason) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                        (ref, name, "2010-01-01" if minor else "1995-01-01", minor, "7771111", ref.lower() + "@v65.test", cid, bid, st, gph, "Full" if st == "rejected" else None))
        con.commit(); con.close()
        cls.ids = {r[0]: r[1] for r in cls.sql("SELECT ref, id FROM applications")}
        cls.T = cls.limited("other@v65.test", "fees")

    @classmethod
    def limited(cls, email, perm):
        uid = cls.c.post("/api/users", json={"email": email, "password": PW, "full_name": "Limited", "role": "admin", "phone": "7771234"}, headers=cls.H).get_json()["id"]
        cls.sql("UPDATE users SET permissions=?, must_change_password=0 WHERE id=?", (perm, uid)); cls.limited_id = uid
        return cls.tok(email, PW)

    @classmethod
    def tok(cls, login, pw):
        return {"Authorization": "Bearer " + cls.c.post("/api/auth/login", json={"login": login, "password": pw}).get_json()["token"]}

    @classmethod
    def sql(cls, q, a=()):
        con = sqlite3.connect(cls.path)
        try: r = con.execute(q, a).fetchall(); con.commit(); return r
        finally: con.close()

    def board(self, q="", h=None):
        r = self.c.get("/api/applications/board" + q, headers=h or self.H); self.assertEqual(r.status_code, 200, r.data[:200]); return r.get_json()

    def test_01_board(self):
        d = self.board()                                                                    # open: pending + waitlist
        self.assertEqual([c["name"] for c in d["courses"]], ["Quran Test"])                 # the other course has none open
        q = d["courses"][0]
        self.assertEqual(q["counts"], {"pending": 1, "waitlist": 2, "approved": 1, "rejected": 0, "total": 4})   # every status counted
        g = {x["code"]: x for x in q["groups"]}
        self.assertEqual((g["B1"]["enrolled"], g["B1"]["capacity"], g["B1"]["seats_left"]), (1, 1, 0))
        self.assertEqual([a["ref"] for a in g["B1"]["applicants"]], ["R1", "R2"])
        self.assertEqual(g["B2"]["applicants"], []); self.assertEqual(g["B2"]["counts"]["approved"], 1)   # open batches show, with their counts
        self.assertEqual([a["ref"] for a in g[None]["applicants"]], ["R3"])                 # no batch chosen yet
        self.assertEqual((g["B1"]["days"], g["B1"]["time"]), ("Sun, Tue", "4:00 pm–5:30 pm"))
        self.assertEqual(d["totals"]["total"], 4)
        d = self.board("?status=all")
        self.assertEqual(len(d["courses"]), 2); self.assertEqual(d["totals"]["total"], 5)
        d = self.board("?status=rejected"); self.assertEqual(d["courses"][0]["groups"][0]["applicants"][0]["reject_reason"], "Full")
        self.assertNotIn("wa_url", d["courses"][0]["groups"][0]["applicants"][0])          # no seat offer to a rejected applicant
        self.assertEqual(len(self.board(f"?status=all&course_id={self.co2}")["courses"]), 1)
        self.assertEqual(self.c.get("/api/applications/board?status=weird", headers=self.H).status_code, 400)

    def test_02_message(self):
        g = {x["code"]: x for x in self.board()["courses"][0]["groups"]}
        a = g["B1"]["applicants"][1]
        m = a["message"]
        for part in ("Applicant Wait", "ref R2", "Quran Test L1, batch B1 (Sun, Tue, 4:00 pm to 5:30 pm), starting 10 January 2027",
                     "registration fee of MVR 200", "first month's course fee of MVR 350", "MVR 550 in all", "Test Bank · Test Academy · 0000000001"):
            self.assertIn(part, m)
        self.assertTrue(a["wa_url"].startswith("https://wa.me/9607771111?text=")); self.assertEqual(unquote(a["wa_url"].split("text=")[1]), m)
        minor = g[None]["applicants"][0]
        self.assertTrue(minor["wa_guardian_url"].startswith("https://wa.me/9607779999"))
        self.assertNotIn("batch", minor["message"].split("A seat")[1].split(".")[0])         # no batch yet: none named
        self.c.put("/api/settings", json={"waitlist_message_template": "Hi {name}: {course} {batch} {days} {time} pay {total} to {account_number}. {seats_left} left. {unknown}"}, headers=self.H)
        m = {x["code"]: x for x in self.board()["courses"][0]["groups"]}["B1"]["applicants"][1]["message"]
        self.assertEqual(m, "Hi Applicant Wait: Quran Test L1 B1 Sun, Tue 4:00 pm to 5:30 pm pay 550 to 0000000001. 0 left. {unknown}")
        self.c.put("/api/settings", json={"waitlist_message_template": ""}, headers=self.H)

    def test_03_contacted(self):
        aid = self.ids["R2"]
        r = self.c.post(f"/api/applications/{aid}/contacted", json={"to": "applicant"}, headers=self.H).get_json()
        self.assertEqual(r["contact_count"], 1)
        self.c.post(f"/api/applications/{aid}/contacted", json={"to": "guardian"}, headers=self.H)
        a = [x for x in {x["code"]: x for x in self.board()["courses"][0]["groups"]}["B1"]["applicants"] if x["id"] == aid][0]
        self.assertEqual((a["contact_count"], a["contacted_at"][:10], a["contacted_by_name"]), (2, "2026-12-05", self.sql("SELECT full_name FROM users WHERE email='admin@v65.test'")[0][0]))
        self.assertEqual(self.sql("SELECT COUNT(*) FROM audit_log WHERE action='application_contacted' AND entity_id=?", (aid,))[0][0], 2)
        self.assertEqual(self.c.post("/api/applications/99999/contacted", headers=self.H).status_code, 404)

    def test_04_move(self):
        aid = self.ids["R2"]
        self.assertEqual(self.c.patch(f"/api/applications/{aid}", json={"course_id": self.co, "batch_id": self.b2}, headers=self.H).status_code, 200)
        g = {x["code"]: x for x in self.board()["courses"][0]["groups"]}
        self.assertIn("R2", [a["ref"] for a in g["B2"]["applicants"]])
        self.assertIn("batch B2 (Mon, Wed, 9:00 am)", [a for a in g["B2"]["applicants"] if a["ref"] == "R2"][0]["message"])
        # to another course's batch
        self.assertEqual(self.c.patch(f"/api/applications/{aid}", json={"course_id": self.co2, "batch_id": self.b3}, headers=self.H).status_code, 200)
        self.assertEqual(self.sql("SELECT course_id, batch_id FROM applications WHERE id=?", (aid,))[0], (self.co2, self.b3))
        d = self.board(); self.assertIn("Dhivehi Test", [c["name"] for c in d["courses"]])
        m = [a for c in d["courses"] for gr in c["groups"] for a in gr["applicants"] if a["id"] == aid][0]["message"]
        self.assertIn("course fee of MVR 300", m); self.assertNotIn("registration fee", m)  # no registration fee on that course
        # a batch of a different course than the one sent is refused; a decided application cannot be moved
        self.assertEqual(self.c.patch(f"/api/applications/{aid}", json={"course_id": self.co, "batch_id": self.b3}, headers=self.H).status_code, 400)
        self.assertEqual(self.c.patch(f"/api/applications/{self.ids['R4']}", json={"batch_id": self.b1}, headers=self.H).status_code, 409)
        self.assertTrue(self.sql("SELECT 1 FROM audit_log WHERE action='edit_application' AND entity_id=?", (aid,)))
        self.c.patch(f"/api/applications/{aid}", json={"course_id": self.co, "batch_id": self.b1}, headers=self.H)   # back

    def test_05_excel_and_permissions(self):
        from openpyxl import load_workbook
        r = self.c.get("/api/applications/board.xlsx?status=all", headers=self.H); self.assertEqual(r.status_code, 200)
        ws = load_workbook(io.BytesIO(r.data)).active
        head = [c.value for c in ws[1]]
        self.assertEqual(head[:6], ["course", "batch", "batch_days", "batch_time", "seats_left", "status"])
        refs = {row[6]: row for row in ws.iter_rows(min_row=2, values_only=True)}
        self.assertEqual(set(refs), {"R1", "R2", "R3", "R4", "R5"})
        self.assertEqual(refs["R3"][1], "(no batch chosen)"); self.assertEqual(refs["R3"][9], "7779999")
        for p in ("/api/applications/board", "/api/applications/board.xlsx"):
            self.assertEqual(self.c.get(p, headers=self.T).status_code, 403)
        self.assertEqual(self.c.post(f"/api/applications/{self.ids['R1']}/contacted", headers=self.T).status_code, 403)
        self.assertEqual(self.c.get("/api/applications/board").status_code, 401)

    def test_06_remove_contacting_admin(self):
        lim = self.tok("other@v65.test", PW)
        self.sql("UPDATE users SET permissions='admissions' WHERE id=?", (self.limited_id,))
        lim = self.tok("other@v65.test", PW)
        self.assertEqual(self.c.post(f"/api/applications/{self.ids['R1']}/contacted", headers=lim).status_code, 200)
        r = self.c.delete(f"/api/users/{self.limited_id}", json={"password": "AdminPass123"}, headers=self.H)
        self.assertEqual(r.status_code, 200, r.data[:300])
        self.assertEqual(self.sql("SELECT contacted_by, contact_count FROM applications WHERE id=?", (self.ids["R1"],))[0], (None, 1))

    def test_07_upgrade(self):
        import dbx
        con = sqlite3.connect(self.path)
        for col in ("contact_count", "contacted_by", "contacted_at"): con.execute(f"ALTER TABLE applications DROP COLUMN {col}")
        con.execute("UPDATE schema_meta SET version='old'"); con.commit(); con.close()
        dbx.init_schema(dbx.Conn(path=self.path), os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        cols = [r[1] for r in self.sql("PRAGMA table_info(applications)")]
        for col in ("contacted_at", "contacted_by", "contact_count"): self.assertIn(col, cols)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM applications WHERE contact_count IS NULL")[0][0], 0)


if __name__ == "__main__":
    unittest.main()
