"""v0.8.82: a batch can have a last class date, a test date (and time), and be "closed for applications" while it keeps running.
After the last class date no classes are shown (timetable, Home, class schedule); the test is shown on its date instead, and Home says the
classes have ended. No monthly invoice is made for a month after the month of the last class (generate, back-billing, Pay for months).
A batch that is closed for applications, or whose last class has passed, is not offered on the public apply form and is refused there."""
import datetime as dt, io, os, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

MVT = dt.timezone(dt.timedelta(hours=5))
PW = "Password123"
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n" + b"x" * 50


class BatchEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp(); cls.path = os.path.join(tmp, "t.db")
        old = os.environ.get("SEED_DEMO")
        os.environ.update(DATABASE_PATH=cls.path, ADMIN_EMAIL="admin@s82.test", ADMIN_PASSWORD="AdminPass123", SEED_DEMO="0")
        import importlib; importlib.reload(sys.modules["seed"]) if "seed" in sys.modules else importlib.import_module("seed")
        os.environ.pop("SEED_DEMO") if old is None else os.environ.update(SEED_DEMO=old)
        from app import create_app
        cls.app = create_app({"DATABASE_PATH": cls.path, "UPLOAD_DIR": os.path.join(tmp, "up")}); cls.c = cls.app.test_client()
        cls.clock(2026, 11, 13)
        cls.H = cls.tok("admin@s82.test", "AdminPass123")
        P = lambda p, j: cls.c.post(p, json=j, headers=cls.H)
        mk = lambda e, role, **kw: P("/api/users", {"email": e, "password": PW, "full_name": kw.pop("name", e.split("@")[0]), "role": role, **kw}).get_json()["id"]
        cls.t1 = mk("t1@s82.test", "teacher")
        cls.s1 = mk("s1@s82.test", "student", name="Hawwa Ali")
        cls.s2 = mk("s2@s82.test", "student", name="Ibrahim Naseem")
        con = sqlite3.connect(cls.path); con.execute("UPDATE users SET must_change_password=0"); con.commit(); con.close()
        cls.course = P("/api/courses", {"name": "Arabic", "monthly_fee_mvr": 500, "status": "open"}).get_json()["id"]
        # A1 meets every day at 16:00, so every date in a range is a class unless the last class date stops it
        cls.b1 = P("/api/batches", {"course_id": cls.course, "code": "A1", "teacher_id": cls.t1, "capacity": 9, "days": "Sun,Mon,Tue,Wed,Thu,Fri,Sat",
                                    "start_time": "16:00", "start_date": "2026-09-01", "status": "running"}).get_json()["id"]
        cls.b2 = P("/api/batches", {"course_id": cls.course, "code": "A2", "capacity": 9, "days": "Sun", "start_time": "10:00"}).get_json()["id"]
        r = cls.c.post("/api/enrollments", json={"student_id": cls.s1, "batch_id": cls.b1, "start_date": "2026-09-05"}, headers=cls.H)
        assert r.status_code == 201, r.get_json()
        cls.S1 = cls.tok("s1@s82.test", PW)
        cls.T1 = cls.tok("t1@s82.test", PW)

    @classmethod
    def clock(cls, y, m, d, h=17):
        cls.app.config["NOW"] = lambda: dt.datetime(y, m, d, h, 0, tzinfo=MVT)

    @classmethod
    def tok(cls, login, pw):
        return {"Authorization": "Bearer " + cls.c.post("/api/auth/login", json={"login": login, "password": pw}).get_json()["token"]}

    def patch(self, bid, **d):
        return self.c.patch(f"/api/batches/{bid}", json=d, headers=self.H)

    def invs(self, sid):
        return sorted(self.c.get(f"/api/invoices?student_id={sid}&status=all", headers=self.H).get_json(), key=lambda i: i["period"])

    def batch(self, bid):
        return [b for b in self.c.get("/api/batches", headers=self.H).get_json() if b["id"] == bid][0]

    def tearDown(self):
        self.clock(2026, 11, 13)

    def test_01_validation(self):
        self.assertIn("Last class date", self.patch(self.b1, last_class_date="20-11-2026").get_json()["error"])
        self.assertIn("before the start date", self.patch(self.b1, last_class_date="2026-08-01").get_json()["error"])
        self.assertIn("Test time", self.patch(self.b1, test_date="2026-11-25", test_time="25:00").get_json()["error"])
        self.assertIn("test date before", self.patch(self.b2, test_time="10:00").get_json()["error"])
        self.assertEqual(self.batch(self.b1)["last_class_date"], None)   # nothing was saved

    def test_02_invoices_stop_after_the_last_class_month(self):
        # December was invoiced in advance before the end was known: setting the end says so and leaves the invoice alone
        r = self.c.post("/api/invoices/generate", json={"month": "2026-12"}, headers=self.H); self.assertEqual(r.status_code, 200, r.get_json())
        self.assertIn("2026-12", [i["period"] for i in self.invs(self.s1)])
        r = self.patch(self.b1, last_class_date="2026-11-20", test_date="2026-11-25", test_time="10:00")
        self.assertEqual(r.status_code, 200, r.get_json()); j = r.get_json()
        self.assertEqual(j["warning"], "open_invoices_after_end"); self.assertEqual(j["open_after_end"], 1)
        dec = [i for i in self.invs(self.s1) if i["period"] == "2026-12"][0]
        self.c.post(f"/api/invoices/{dec['id']}/void", json={"reason": "Batch ended in November"}, headers=self.H)
        # generating December again makes nothing for this batch and says why; November is still billed
        g = self.c.post("/api/invoices/generate", json={"month": "2026-12"}, headers=self.H).get_json()
        self.assertEqual(g["created"], 0); self.assertEqual(g["skipped"].get("batch_ended"), 1)
        self.assertEqual([d["reason"] for d in g["details"] if d["batch"] == "A1"], ["batch_ended"])
        self.assertIn("2026-11", [i["period"] for i in self.invs(self.s1) if i["status"] != "void"])
        # Pay for months: December cannot be made, and is marked
        pm = self.c.get(f"/api/fees/pay-months?student_id={self.s1}", headers=self.H).get_json()
        e = pm["enrolments"][0]; self.assertEqual(e["last_class_date"], "2026-11-20")
        months = {m["month"]: m for m in e["months"]}
        self.assertFalse(months["2026-11"]["after_end"]); self.assertTrue(months["2027-01"]["after_end"])
        r = self.c.post("/api/fees/pay-months", json={"enrollment_id": e["enrollment_id"], "months": "2027-01", "method": "cash", "paid_on": "2026-11-13"}, headers=self.H)
        self.assertEqual(r.status_code, 409); self.assertIn("last class", r.get_json()["error"])
        # a student added now with an early start is back-billed only up to the last class month
        self.clock(2027, 1, 10)
        self.patch(self.b1, test_date=None, test_time=None)
        r = self.c.post("/api/enrollments", json={"student_id": self.s2, "batch_id": self.b1, "start_date": "2026-10-03"}, headers=self.H)
        self.assertEqual(r.status_code, 201, r.get_json())
        self.assertEqual([i["period"] for i in self.invs(self.s2) if i["kind"] == "monthly"], ["2026-10", "2026-11"])
        self.c.patch(f"/api/enrollments/{r.get_json()['id']}", json={"status": "dropped"}, headers=self.H)
        self.patch(self.b1, last_class_date=None)

    def test_03_classes_stop_and_the_test_is_shown(self):
        self.patch(self.b1, last_class_date="2026-11-20", test_date="2026-11-25", test_time="10:00")
        tl = self.c.get(f"/api/timetable?batch_id={self.b1}&from=2026-11-14&to=2026-11-30", headers=self.S1).get_json()
        classes = [o for o in tl if o["kind"] == "class"]; tests = [o for o in tl if o["kind"] == "test"]
        self.assertEqual(classes[-1]["date"], "2026-11-20"); self.assertEqual(len(classes), 7)   # 14th to 20th
        self.assertEqual([(o["date"], o["start_time"], o["can_join"], o["meet_link"]) for o in tests], [("2026-11-25", "10:00", False, None)])
        # an extra class added after the last date is not shown either
        self.c.post(f"/api/batches/{self.b1}/sessions", json={"date": "2026-11-27", "start_time": "16:00"}, headers=self.H)
        tl = self.c.get(f"/api/timetable?batch_id={self.b1}&from=2026-11-21&to=2026-11-30", headers=self.T1).get_json()
        self.assertEqual([o["kind"] for o in tl], ["test"])
        # Home after the last class: the next thing is the test, and the batch is listed as ended
        self.clock(2026, 11, 22)
        h = self.c.get("/api/my/home", headers=self.S1).get_json()
        self.assertEqual(h["next_class"]["kind"], "test"); self.assertEqual(h["next_class"]["date"], "2026-11-25")
        self.assertEqual(h["today"], [])
        self.assertEqual([(b["batch_code"], b["last_class_date"], b["test_date"], b["test_time"], b["test_done"]) for b in h["classes_ended"]],
                         [("A1", "2026-11-20", "2026-11-25", "10:00", False)])
        th = self.c.get("/api/my/home", headers=self.T1).get_json(); self.assertEqual(th["next_class"]["kind"], "test")
        # after the test: nothing next, the test is shown as done
        self.clock(2026, 11, 26)
        h = self.c.get("/api/my/home", headers=self.S1).get_json()
        self.assertIsNone(h["next_class"]); self.assertTrue(h["classes_ended"][0]["test_done"])
        # the test without a time uses the class time
        self.patch(self.b1, test_time=None)
        self.clock(2026, 11, 22)
        self.assertEqual(self.c.get("/api/my/home", headers=self.S1).get_json()["next_class"]["start_time"], "16:00")
        self.patch(self.b1, last_class_date=None, test_date=None)

    def test_04_closed_for_applications(self):
        ids = lambda: [b["id"] for b in self.c.get("/api/public/batches").get_json() if b["course_id"] == self.course]
        self.assertEqual(sorted(ids()), sorted([self.b1, self.b2]))
        r = self.patch(self.b1, apply_closed=True); self.assertEqual(r.status_code, 200)
        b = self.batch(self.b1); self.assertEqual((b["apply_closed"], b["status"]), (1, "running"))   # still running
        self.assertEqual(ids(), [self.b2])
        apply = lambda bid, email: self.c.post("/api/public/apply", data={"full_name": "Aminath", "date_of_birth": "1995-01-01", "phone": "7771234", "email": email,
                                                                          "course_id": str(self.course), "batch_id": str(bid), "id_card": (io.BytesIO(PDF), "i.pdf")},
                                               content_type="multipart/form-data")
        r = apply(self.b1, "x1@s82.test"); self.assertEqual(r.status_code, 400); self.assertIn("not taking applications", r.get_json()["error"])
        self.assertEqual(apply(self.b2, "x2@s82.test").status_code, 201)
        # a batch whose last class has passed is not offered either
        self.patch(self.b1, apply_closed=False); self.patch(self.b2, last_class_date="2026-11-01")
        self.assertEqual(ids(), [self.b1])
        self.assertEqual(apply(self.b2, "x3@s82.test").status_code, 400)
        self.patch(self.b2, last_class_date=None)
        self.assertEqual(sorted(ids()), sorted([self.b1, self.b2]))
        # create with the box ticked
        r = self.c.post("/api/batches", json={"course_id": self.course, "code": "A3", "apply_closed": True}, headers=self.H)
        self.assertEqual(r.status_code, 201); self.assertNotIn(r.get_json()["id"], ids())


if __name__ == "__main__":
    unittest.main()
