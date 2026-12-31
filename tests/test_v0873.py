"""v0.8.73: Teachers' room -> Test papers. A teacher uploads a paper; only that teacher, the head teachers and the admins can see it; a head
teacher approves or asks for changes with a comment; the teacher uploads a corrected version; notifications; delete rules; removal."""
import datetime as dt, io, os, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MVT = dt.timezone(dt.timedelta(hours=5)); PW = "Password123"
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


class V0873(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp(); cls.path = os.path.join(tmp, "t.db")
        old = os.environ.get("SEED_DEMO")
        os.environ.update(DATABASE_PATH=cls.path, ADMIN_EMAIL="admin@v73.test", ADMIN_PASSWORD="AdminPass123", SEED_DEMO="0")
        import importlib; importlib.reload(sys.modules["seed"]) if "seed" in sys.modules else importlib.import_module("seed")
        os.environ.pop("SEED_DEMO") if old is None else os.environ.update(SEED_DEMO=old)
        from app import create_app
        cls.app = create_app({"DATABASE_PATH": cls.path}); cls.c = cls.app.test_client()
        cls.app.config["NOW"] = lambda: dt.datetime(2026, 12, 14, 12, 0, tzinfo=MVT)
        cls.H = cls.login("admin@v73.test", "AdminPass123")
        P = lambda p, j: cls.c.post(p, json=j, headers=cls.H)
        mk = lambda e, n, role="teacher", **k: P("/api/users", {"email": e, "password": PW, "full_name": n, "role": role, "phone": "7771234", **k}).get_json()["id"]
        cls.head, cls.t1, cls.t2 = mk("h@v73.test", "Head Teacher"), mk("t1@v73.test", "Teacher One"), mk("t2@v73.test", "Teacher Two")
        cls.s1 = mk("s1@v73.test", "Student", "student")
        cls.sql_("UPDATE users SET must_change_password=0")
        assert P("/api/staff/head", {"user_id": cls.head, "is_head": True}).status_code == 200
        cls.HD, cls.T1, cls.T2, cls.S1 = (cls.login(f"{x}@v73.test", PW) for x in ("h", "t1", "t2", "s1"))
        co = P("/api/courses", {"name": "Arabic", "monthly_fee_mvr": 500, "status": "open"}).get_json()["id"]
        cls.b = P("/api/batches", {"course_id": co, "code": "A1", "teacher_id": cls.t1, "capacity": 9}).get_json()["id"]

    @classmethod
    def login(cls, who, pw):
        return {"Authorization": "Bearer " + cls.c.post("/api/auth/login", json={"login": who, "password": pw}).get_json()["token"]}

    @classmethod
    def sql_(cls, q, a=()):
        con = sqlite3.connect(cls.path)
        try: r = con.execute(q, a).fetchall(); con.commit(); return r
        finally: con.close()

    def upload(self, h, title="Mid-term test", **k):
        data = {"title": title, "batch_id": str(self.b), "test_date": "2027-01-20", "notes": "Please check question 4", **k,
                "file": (io.BytesIO(PDF), "midterm.pdf")}
        return self.c.post("/api/staff/papers", data=data, headers=h, content_type="multipart/form-data")

    def notes(self, uid):
        return [r[0] for r in self.sql_("SELECT title FROM notifications WHERE user_id=? AND kind='test_paper' ORDER BY id", (uid,))]

    def test_01_upload_visibility_and_review_cycle(self):
        r = self.upload(self.T1); self.assertEqual(r.status_code, 201, r.get_json()); pid = r.get_json()["id"]
        self.assertIn("Test paper to review: Mid-term test", self.notes(self.head))
        self.assertEqual(self.notes(self.t2), [])
        # who sees it
        for h, n in ((self.T1, 1), (self.HD, 1), (self.H, 1), (self.T2, 0)):
            self.assertEqual(len([p for p in self.c.get("/api/staff/papers", headers=h).get_json()["papers"] if p["id"] == pid]), n)
        vid = self.c.get(f"/api/staff/papers/{pid}", headers=self.T1).get_json()["versions"][0]["id"]
        for h, code in ((self.T1, 200), (self.HD, 200), (self.H, 200), (self.T2, 404)):
            self.assertEqual(self.c.get(f"/api/staff/papers/{pid}", headers=h).status_code, code)
            self.assertEqual(self.c.get(f"/api/staff/papers/{pid}/files/{vid}", headers=h).status_code, code)
        self.assertEqual(self.c.post(f"/api/staff/papers/{pid}/comments", json={"body": "hi"}, headers=self.T2).status_code, 404)
        for p in ("/api/staff/papers", f"/api/staff/papers/{pid}", f"/api/staff/papers/{pid}/files/{vid}"):
            self.assertEqual(self.c.get(p, headers=self.S1).status_code, 403)
        # the teacher cannot decide; the head asks for changes (a reason is needed)
        self.assertEqual(self.c.post(f"/api/staff/papers/{pid}/comments", json={"body": "ok", "decision": "approved"}, headers=self.T1).status_code, 403)
        self.assertEqual(self.c.post(f"/api/staff/papers/{pid}/comments", json={"decision": "changes"}, headers=self.HD).status_code, 400)
        r = self.c.post(f"/api/staff/papers/{pid}/comments", json={"body": "Question 4 has two right answers", "decision": "changes"}, headers=self.HD)
        self.assertEqual(r.status_code, 201)
        p = self.c.get(f"/api/staff/papers/{pid}", headers=self.T1).get_json()
        self.assertEqual((p["status"], p["reviewed_by_name"], p["can_decide"], p["can_upload"]), ("changes", "Head Teacher", False, True))
        self.assertIn("Changes asked on your test paper: Mid-term test", self.notes(self.t1))
        # a corrected version: back to review, the head is told
        self.assertEqual(self.c.post(f"/api/staff/papers/{pid}/versions", data={"file": (io.BytesIO(PDF), "x.pdf")}, headers=self.HD, content_type="multipart/form-data").status_code, 403)
        r = self.c.post(f"/api/staff/papers/{pid}/versions", data={"note": "Fixed question 4", "file": (io.BytesIO(PDF), "midterm-v2.pdf")}, headers=self.T1, content_type="multipart/form-data")
        self.assertEqual(r.status_code, 201, r.get_json()); self.assertEqual(r.get_json()["version"], 2)
        p = self.c.get(f"/api/staff/papers/{pid}", headers=self.HD).get_json()
        self.assertEqual((p["status"], p["version"], [v["version"] for v in p["versions"]]), ("submitted", 2, [2, 1]))
        self.assertEqual([c_["body"] for c_ in p["comments"]], ["Question 4 has two right answers", "Fixed question 4"])
        self.assertIn("Corrected test paper to review: Mid-term test", self.notes(self.head))
        # approve; the teacher can no longer delete it, an admin can
        self.assertEqual(self.c.post(f"/api/staff/papers/{pid}/comments", json={"body": "", "decision": "approved"}, headers=self.HD).status_code, 201)
        self.assertIn("Test paper approved: Mid-term test", self.notes(self.t1))
        self.assertEqual(self.c.delete(f"/api/staff/papers/{pid}", headers=self.T1).status_code, 403)
        self.assertEqual(self.c.delete(f"/api/staff/papers/{pid}", headers=self.T2).status_code, 404)
        self.assertTrue(self.sql_("SELECT 1 FROM audit_log WHERE action='test_paper_approved' AND entity_id=?", (pid,)))
        self.assertEqual(self.c.delete(f"/api/staff/papers/{pid}", headers=self.H).status_code, 200)
        self.assertEqual(self.sql_("SELECT COUNT(*) FROM test_paper_files WHERE paper_id=?", (pid,))[0][0], 0)

    def test_02_head_teachers_own_paper_and_editing(self):
        pid = self.upload(self.HD, "Head's quiz").get_json()["id"]
        self.assertEqual(self.c.post(f"/api/staff/papers/{pid}/comments", json={"body": "fine", "decision": "approved"}, headers=self.HD).status_code, 403)
        self.assertFalse(self.c.get(f"/api/staff/papers/{pid}", headers=self.HD).get_json()["can_decide"])
        self.assertEqual(self.c.post(f"/api/staff/papers/{pid}/comments", json={"body": "fine", "decision": "approved"}, headers=self.H).status_code, 201)
        # with no other head teacher, the admins are told about the head's own paper
        self.assertIn("Test paper to review: Head's quiz", [r[0] for r in self.sql_("SELECT n.title FROM notifications n JOIN users u ON u.id=n.user_id WHERE u.role='admin'")])
        # editing: own paper only; bad values refused
        pid2 = self.upload(self.T2, "Quiz 1").get_json()["id"]
        self.assertEqual(self.c.patch(f"/api/staff/papers/{pid2}", json={"title": "Quiz 1 (Arabic)"}, headers=self.T2).status_code, 200)
        self.assertEqual(self.c.patch(f"/api/staff/papers/{pid2}", json={"title": "x"}, headers=self.HD).status_code, 403)
        self.assertEqual(self.c.patch(f"/api/staff/papers/{pid2}", json={"test_date": "20/01/2027"}, headers=self.T2).status_code, 400)
        self.assertEqual(self.c.patch(f"/api/staff/papers/{pid2}", json={"batch_id": 99999}, headers=self.T2).status_code, 400)
        # the teacher deletes their own paper before approval
        self.assertEqual(self.c.delete(f"/api/staff/papers/{pid2}", headers=self.T2).status_code, 200)

    def test_05_a_head_teachers_paper_is_for_them_and_the_admins(self):   # v0.8.93
        h2 = self.c.post("/api/users", json={"email": "h2@v73.test", "password": PW, "full_name": "Second Head", "role": "teacher", "phone": "7771234"}, headers=self.H).get_json()["id"]
        self.sql_("UPDATE users SET must_change_password=0 WHERE id=?", (h2,)); self.c.post("/api/staff/head", json={"user_id": h2, "is_head": True}, headers=self.H); H2 = self.login("h2@v73.test", PW)
        try:
            n = len(self.notes(h2)); pid = self.upload(self.HD, "Head paper").get_json()["id"]; u = f"/api/staff/papers/{pid}"; vid = self.c.get(u, headers=self.HD).get_json()["versions"][0]["id"]
            self.assertEqual(len(self.notes(h2)), n)   # the other head teacher is not told; the admins are
            self.assertTrue(self.sql_("SELECT 1 FROM notifications n JOIN users u ON u.id=n.user_id WHERE u.role='admin' AND n.title='Test paper to review: Head paper'"))
            for h, code in ((self.HD, 200), (self.H, 200), (H2, 404), (self.T1, 404)):
                for p in (u, f"{u}/files/{vid}"): self.assertEqual(self.c.get(p, headers=h).status_code, code, p)
                self.assertEqual(pid in [x["id"] for x in self.c.get("/api/staff/papers", headers=h).get_json()["papers"]], code == 200)
            self.assertNotIn(self.head, [x["id"] for x in self.c.get("/api/staff/papers", headers=H2).get_json()["teachers"]])
            self.assertEqual(self.c.post(u + "/comments", json={"body": "ok", "decision": "approved"}, headers=H2).status_code, 404)
            t = self.upload(self.T1, "Teacher paper").get_json()["id"]   # a teacher's paper: both head teachers
            for h in (self.HD, H2): self.assertEqual(self.c.get(f"/api/staff/papers/{t}", headers=h).status_code, 200)
        finally: self.c.post("/api/staff/head", json={"user_id": h2, "is_head": False}, headers=self.H)

    def test_03_upload_checks_and_filters(self):
        self.assertEqual(self.upload(self.T1, "").status_code, 400)
        r = self.c.post("/api/staff/papers", data={"title": "No file"}, headers=self.T1, content_type="multipart/form-data")
        self.assertEqual(r.status_code, 400)
        r = self.c.post("/api/staff/papers", data={"title": "Fake", "file": (io.BytesIO(b"not a pdf"), "x.pdf")}, headers=self.T1, content_type="multipart/form-data")
        self.assertEqual(r.status_code, 400)
        self.upload(self.T1, "Final exam")
        j = self.c.get("/api/staff/papers?status=submitted&q=final", headers=self.HD).get_json()
        self.assertEqual([p["title"] for p in j["papers"]], ["Final exam"]); self.assertTrue(j["can_review"])
        self.assertIn(self.t1, [x["id"] for x in j["teachers"]])
        self.assertEqual(self.c.get("/api/staff/papers", headers=self.T2).get_json()["teachers"], [])

    def test_04_removing_the_teacher_keeps_the_paper(self):
        tid = self.c.post("/api/users", json={"email": "t9@v73.test", "password": PW, "full_name": "Leaving Teacher", "role": "teacher", "phone": "7771234"}, headers=self.H).get_json()["id"]
        self.sql_("UPDATE users SET must_change_password=0 WHERE id=?", (tid,))
        pid = self.upload(self.login("t9@v73.test", PW), "Old test").get_json()["id"]
        self.c.post(f"/api/staff/papers/{pid}/comments", json={"body": "Good"}, headers=self.HD)
        r = self.c.delete(f"/api/users/{tid}", json={"password": "AdminPass123"}, headers=self.H)
        self.assertEqual(r.status_code, 200, r.get_json())
        admin = self.sql_("SELECT id FROM users WHERE email='admin@v73.test'")[0][0]
        self.assertEqual(self.sql_("SELECT teacher_id FROM test_papers WHERE id=?", (pid,))[0][0], admin)


if __name__ == "__main__":
    unittest.main()
