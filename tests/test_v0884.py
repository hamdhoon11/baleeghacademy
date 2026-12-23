"""v0.8.84: Classroom -> Outline and rules. An admin uploads a course outline or rules for a batch, a course or every batch; only the teachers and
active students of those batches read them; only admins with Classroom upload and delete; notifications; My files; delete rules."""
import datetime as dt, io, os, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MVT = dt.timezone(dt.timedelta(hours=5)); PW = "Password123"
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


class V0884(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp(); cls.path = os.path.join(tmp, "t.db")
        old = os.environ.get("SEED_DEMO")
        os.environ.update(DATABASE_PATH=cls.path, ADMIN_EMAIL="admin@v84.test", ADMIN_PASSWORD="AdminPass123", SEED_DEMO="0")
        import importlib; importlib.reload(sys.modules["seed"]) if "seed" in sys.modules else importlib.import_module("seed")
        os.environ.pop("SEED_DEMO") if old is None else os.environ.update(SEED_DEMO=old)
        from app import create_app
        cls.app = create_app({"DATABASE_PATH": cls.path, "FILE_STORAGE": "db"}); cls.c = cls.app.test_client()
        cls.app.config["NOW"] = lambda: dt.datetime(2026, 12, 23, 12, 0, tzinfo=MVT)
        cls.H = cls.login("admin@v84.test", "AdminPass123")
        P = lambda p, j: cls.c.post(p, json=j, headers=cls.H)
        mk = lambda e, role: P("/api/users", {"email": f"{e}@v84.test", "password": PW, "full_name": e.upper(), "role": role, "phone": "7771234"}).get_json()["id"]
        cls.t1, cls.t2, cls.s1, cls.s2, cls.s3 = mk("t1", "teacher"), mk("t2", "teacher"), mk("s1", "student"), mk("s2", "student"), mk("s3", "student")
        cls.lim = mk("lim", "admin")
        cls.sql_("UPDATE users SET must_change_password=0")
        assert cls.c.patch(f"/api/users/{cls.lim}", json={"permissions": ["fees"]}, headers=cls.H).status_code == 200
        crs = lambda n: P("/api/courses", {"name": n, "monthly_fee_mvr": 0, "status": "open"}).get_json()["id"]
        cls.arabic, cls.quran = crs("Arabic"), crs("Quran")
        bat = lambda c, code, t: P("/api/batches", {"course_id": c, "code": code, "teacher_id": t, "capacity": 9}).get_json()["id"]
        cls.a1, cls.a2, cls.q1 = bat(cls.arabic, "A1", cls.t1), bat(cls.arabic, "A2", cls.t2), bat(cls.quran, "Q1", cls.t2)
        cls.e = {}
        for s, b in ((cls.s1, cls.a1), (cls.s2, cls.a2), (cls.s3, cls.q1)):
            r = P("/api/enrollments", {"student_id": s, "batch_id": b}); assert r.status_code == 201, r.get_json(); cls.e[s] = r.get_json()["id"]
        cls.T1, cls.T2, cls.S1, cls.S2, cls.S3, cls.LIM = (cls.login(f"{x}@v84.test", PW) for x in ("t1", "t2", "s1", "s2", "s3", "lim"))

    @classmethod
    def login(cls, who, pw):
        return {"Authorization": "Bearer " + cls.c.post("/api/auth/login", json={"login": who, "password": pw}).get_json()["token"]}

    @classmethod
    def sql_(cls, q, a=()):
        con = sqlite3.connect(cls.path)
        try: r = con.execute(q, a).fetchall(); con.commit(); return r
        finally: con.close()

    def setUp(self):
        self.sql_("DELETE FROM class_docs"); self.sql_("DELETE FROM notifications"); self.sql_("DELETE FROM stored_files")

    def up(self, h=None, name="outline.pdf", data=PDF, **k):
        d = {"kind": "outline", "scope": "batch", "batch_id": str(self.a1), "title": "", **k}
        if name: d["file"] = (io.BytesIO(data), name)
        return self.c.post("/api/class-docs", data=d, headers=h or self.H, content_type="multipart/form-data")

    def sees(self, h, did):
        """True when both the list and the file say yes, False when both say no."""
        in_list = did in [d["id"] for d in self.c.get("/api/class-docs", headers=h).get_json()]
        code = self.c.get(f"/api/class-docs/{did}/file", headers=h).status_code
        self.assertEqual(code, 200 if in_list else 403)
        return in_list

    def test_01_who_sees_each_scope(self):
        people = (self.S1, self.S2, self.S3, self.T1, self.T2, self.H)
        for scope, want in (("batch", (1, 0, 0, 1, 0, 1)), ("course", (1, 1, 0, 1, 1, 1)), ("all", (1, 1, 1, 1, 1, 1))):
            r = self.up(scope=scope); self.assertEqual(r.status_code, 201, r.get_json())
            self.assertEqual(tuple(int(self.sees(h, r.get_json()["id"])) for h in people), want, scope)
        for b, h, n in ((self.a1, self.H, 3), (self.a2, self.H, 2), (self.q1, self.H, 1), (self.q1, self.T2, 1), (self.a1, self.S1, 3)):
            self.assertEqual(len(self.c.get(f"/api/class-docs?batch_id={b}", headers=h).get_json()), n)
        self.assertEqual(self.c.get(f"/api/class-docs?batch_id={self.a1}", headers=self.T2).status_code, 403)
        self.assertEqual(self.c.get(f"/api/class-docs?batch_id={self.a1}", headers=self.S3).status_code, 403)

    def test_02_only_admins_with_classroom_upload_and_delete(self):
        did = self.up(scope="all").get_json()["id"]
        for h in (self.T1, self.S1, self.LIM):
            self.assertEqual(self.up(h).status_code, 403)
            self.assertEqual(self.c.delete(f"/api/class-docs/{did}", headers=h).status_code, 403)
        self.assertEqual(self.c.get("/api/class-docs", headers=self.LIM).status_code, 403)
        self.assertEqual(self.sql_("SELECT COUNT(*) FROM stored_files")[0][0], 1)
        self.assertEqual(self.c.delete(f"/api/class-docs/{did}", headers=self.H).status_code, 200)
        self.assertEqual(self.sql_("SELECT COUNT(*) FROM stored_files")[0][0], 0)   # the file goes too
        self.assertEqual(self.c.get(f"/api/class-docs/{did}/file", headers=self.H).status_code, 404)
        self.assertEqual(self.c.delete(f"/api/class-docs/{did}", headers=self.H).status_code, 404)

    def test_03_notifications_once_per_person_with_the_right_link(self):
        self.up(kind="rules", scope="all", title="Academy rules 2027")
        got = {r[0]: r[1:] for r in self.sql_("SELECT user_id,title,body,link FROM notifications WHERE kind='class_doc_new'")}
        self.assertEqual(self.sql_("SELECT COUNT(*) FROM notifications")[0][0], 5)
        self.assertEqual(got[self.s1], ("New: rules and regulations", "Academy rules 2027", "materials"))
        self.assertEqual(got[self.t2][2], f"classroom:{self.a2}:docs")   # two batches, one message
        self.sql_("DELETE FROM notifications"); self.up(scope="batch")
        self.assertEqual({r[0] for r in self.sql_("SELECT user_id FROM notifications")}, {self.s1, self.t1})

    def test_04_checks_and_default_title(self):
        for k in ({"kind": "x"}, {"scope": "x"}, {"name": None}, {"name": "a.exe"}, {"name": "a.mp3"}, {"data": b"not a pdf"}):
            self.assertEqual(self.up(**k).status_code, 400, k)
        self.assertEqual(self.up(batch_id="999").status_code, 404)
        self.assertEqual(self.up(batch_id="abc", scope="course").status_code, 404)
        self.assertEqual(self.sql_("SELECT COUNT(*) FROM class_docs")[0][0], 0); self.assertEqual(self.sql_("SELECT COUNT(*) FROM stored_files")[0][0], 0)
        self.up(); self.up(kind="rules", batch_id="", scope="all")
        self.assertEqual([d["title"] for d in self.c.get("/api/class-docs", headers=self.S1).get_json()], ["Course outline", "Rules and regulations"])

    def test_05_my_files_and_a_dropped_student(self):
        did = self.up(scope="course").get_json()["id"]
        for h in (self.S2, self.T2):
            f = [x for x in self.c.get("/api/my/files", headers=h).get_json()["files"] if x["kind"] == "class_doc"]
            self.assertEqual([(x["path"], x["where"]) for x in f], [(f"/class-docs/{did}/file", "Arabic")])
        self.assertEqual([x for x in self.c.get("/api/my/files", headers=self.S3).get_json()["files"] if x["kind"] == "class_doc"], [])
        self.sql_("UPDATE enrollments SET status='dropped' WHERE id=?", (self.e[self.s2],))
        try: self.assertFalse(self.sees(self.S2, did))
        finally: self.sql_("UPDATE enrollments SET status='active' WHERE id=?", (self.e[self.s2],))

    def test_06_a_batch_or_course_with_its_own_document_is_not_deleted_under_it(self):
        P = lambda p, j: self.c.post(p, json=j, headers=self.H).get_json()["id"]
        co = P("/api/courses", {"name": "Tajweed", "monthly_fee_mvr": 0, "status": "open"}); b = P("/api/batches", {"course_id": co, "code": "T1", "capacity": 5})
        did = self.up(batch_id=str(b)).get_json()["id"]
        r = self.c.delete(f"/api/batches/{b}", headers=self.H); self.assertEqual(r.status_code, 409); self.assertIn("course outline", r.get_json()["error"])
        self.c.delete(f"/api/class-docs/{did}", headers=self.H)
        self.assertEqual(self.c.delete(f"/api/batches/{b}", headers=self.H).status_code, 200)


if __name__ == "__main__":
    unittest.main()
