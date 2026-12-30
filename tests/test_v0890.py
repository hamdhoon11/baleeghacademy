"""v0.8.90: the "All classes" permission (a teacher who is also the chairman). He reads every teacher's classes and test papers and comments on
the papers; every change to a class that is not his is refused; without the permission nothing is different."""
import datetime as dt, io, os, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import settings_schema as SS
MVT = dt.timezone(dt.timedelta(hours=5)); PW = "Password123"
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
EVERYTHING = [a for a in SS.ROLE_AREAS["teacher"] if a not in SS.OPT_IN["teacher"]]


class V0890(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp(); cls.path = os.path.join(tmp, "t.db")
        old = os.environ.get("SEED_DEMO")
        os.environ.update(DATABASE_PATH=cls.path, ADMIN_EMAIL="admin@v90.test", ADMIN_PASSWORD="AdminPass123", SEED_DEMO="0")
        import importlib; importlib.reload(sys.modules["seed"]) if "seed" in sys.modules else importlib.import_module("seed")
        os.environ.pop("SEED_DEMO") if old is None else os.environ.update(SEED_DEMO=old)
        from app import create_app
        cls.app = create_app({"DATABASE_PATH": cls.path, "UPLOAD_DIR": os.path.join(tmp, "up")}); cls.c = cls.app.test_client()
        cls.app.config["NOW"] = lambda: dt.datetime(2026, 12, 30, 12, 0, tzinfo=MVT)
        cls.H = cls.login("admin@v90.test", "AdminPass123")
        P = lambda p, j, h=None: cls.c.post(p, json=j, headers=h or cls.H)
        mk = lambda e, n, role="teacher": P("/api/users", {"email": e, "password": PW, "full_name": n, "role": role, "phone": "7771234"}).get_json()["id"]
        cls.ch, cls.t1, cls.t2, cls.hd, cls.s1 = mk("ch@v90.test", "Chairman"), mk("t1@v90.test", "Teacher One"), mk("t2@v90.test", "Teacher Two"), mk("hd@v90.test", "Head"), mk("s1@v90.test", "Student", "student")
        cls.sql_("UPDATE users SET must_change_password=0")
        cls.perms(cls.ch, EVERYTHING + ["all_classes"])
        assert P("/api/staff/head", {"user_id": cls.hd, "is_head": True}).status_code == 200
        cls.C, cls.T1, cls.T2, cls.HD, cls.S1 = (cls.login(f"{x}@v90.test", PW) for x in ("ch", "t1", "t2", "hd", "s1"))
        co = P("/api/courses", {"name": "Arabic", "monthly_fee_mvr": 0, "status": "open"}).get_json()["id"]
        co2 = P("/api/courses", {"name": "Dhivehi", "monthly_fee_mvr": 0, "status": "open"}).get_json()["id"]
        mb = lambda c_, code, t: P("/api/batches", {"course_id": c_, "code": code, "teacher_id": t, "capacity": 9, "days": "Mon,Wed", "start_time": "10:00"}).get_json()["id"]
        cls.co, cls.b, cls.own = co, mb(co, "A1", cls.t1), mb(co2, "D1", cls.ch)
        assert P("/api/enrollments", {"student_id": cls.s1, "batch_id": cls.b}).status_code == 201
        up = lambda p, d, h: cls.c.post(p, data=d, headers=h, content_type="multipart/form-data")
        cls.a = up(f"/api/batches/{cls.b}/assignments", {"title": "Essay", "max_points": "10", "file": (io.BytesIO(PDF), "e.pdf")}, cls.T1).get_json()["id"]
        cls.sub = up(f"/api/assignments/{cls.a}/submit", {"text": "My essay", "file": (io.BytesIO(PDF), "mine.pdf")}, cls.S1).get_json()["id"]
        cls.m = up(f"/api/batches/{cls.b}/materials", {"title": "Notes", "file": (io.BytesIO(PDF), "n.pdf")}, cls.T1).get_json()["id"]
        cls.r = P(f"/api/batches/{cls.b}/recordings", {"title": "Class 1", "recorded_on": "2026-12-28", "url": "https://drive.google.com/file/d/abc/view"}, cls.T1).get_json()["id"]
        cls.tu = P("/api/tutorials", {"title": "Verbs", "text": "Read", "course_id": co}, cls.T1).get_json()["id"]
        cls.ta = up(f"/api/tutorials/{cls.tu}/submission", {"text": "Answer", "file": (io.BytesIO(PDF), "a.pdf")}, cls.S1).get_json()["id"]
        cls.cd = up("/api/class-docs", {"kind": "outline", "scope": "batch", "batch_id": str(cls.b), "title": "Outline", "file": (io.BytesIO(PDF), "o.pdf")}, cls.H).get_json()["id"]
        cls.sql_("INSERT INTO final_tests(title,batch_id,starts_at,duration_min,created_at) VALUES('Final',?,'2026-12-01 05:00:00',60,'2026-11-30 05:00:00')", (cls.b,))
        cls.ft = cls.sql_("SELECT id FROM final_tests")[0][0]
        r = P(f"/api/batches/{cls.b}/attendance", {"date": "2026-12-28", "records": [{"student_id": cls.s1, "status": "absent"}]}, cls.T1); assert r.status_code == 200, r.get_json()

    @classmethod
    def perms(cls, uid, p):
        r = cls.c.patch(f"/api/users/{uid}", json={"permissions": p}, headers=cls.H); assert r.status_code == 200, r.get_json()

    @classmethod
    def login(cls, who, pw):
        return {"Authorization": "Bearer " + cls.c.post("/api/auth/login", json={"login": who, "password": pw}).get_json()["token"]}

    @classmethod
    def sql_(cls, q, a=()):
        con = sqlite3.connect(cls.path)
        try: r = con.execute(q, a).fetchall(); con.commit(); return r
        finally: con.close()

    def reads(self):
        b = self.b
        return [f"/api/batches/{b}/attendance?date=2026-12-28", f"/api/batches/{b}/attendance/summary", f"/api/assignments?batch_id={b}", f"/api/assignments/{self.a}/submissions",
                f"/api/assignments/{self.a}/attachment", f"/api/submissions/{self.sub}/file", f"/api/batches/{b}/gradebook", f"/api/results/{b}", f"/api/batches/{b}/gradebook.xlsx",
                f"/api/batches/{b}/attendance.xlsx?month=2026-12", f"/api/class-docs?batch_id={b}", f"/api/class-docs/{self.cd}/file", f"/api/materials?batch_id={b}", f"/api/materials/{self.m}/file",
                f"/api/recordings?batch_id={b}", f"/api/timetable?batch_id={b}", f"/api/tutorials?batch_id={b}", f"/api/tutorials/{self.tu}", f"/api/tutorials/{self.tu}/submissions",
                f"/api/tutorial-submissions/{self.ta}/file", f"/api/final-tests/{self.ft}", f"/api/final-tests/{self.ft}/papers"]

    def state(self):
        return {t: self.sql_(f"SELECT * FROM {t} ORDER BY 1") for t in ("batches", "sessions", "attendance", "assignments", "submissions", "materials", "recordings", "tutorials", "tutorial_submissions", "class_docs", "final_tests", "final_test_students", "final_results")}

    def test_01_reads_every_class_and_others_do_not(self):
        for p in self.reads():
            r = self.c.get(p, headers=self.C); self.assertEqual(r.status_code, 200, (p, r.get_json(silent=True)))
            self.assertIn(self.c.get(p, headers=self.T2).status_code, (403, 404), p); r.close()
        ls = self.c.get("/api/all-classes", headers=self.C).get_json()
        self.assertEqual({(x["code"], x["teacher_name"], x["students"], x["mine"]) for x in ls if x["teacher_name"]}, {("A1", "Teacher One", 1, False), ("D1", "Chairman", 0, True)})
        get = lambda p: self.c.get(p, headers=self.C).get_json()
        self.assertEqual(get(f"/api/batches/{self.b}/attendance?date=2026-12-28")["students"][0]["status"], "absent")
        self.assertEqual([x["title"] for x in get(f"/api/tutorials?batch_id={self.b}")], ["Verbs"])
        self.assertTrue(get(f"/api/tutorials/{self.tu}/submissions")["view_only"])
        self.assertTrue(get(f"/api/timetable?batch_id={self.b}"))
        self.assertEqual([x["id"] for x in get(f"/api/final-tests?batch_id={self.b}")["tests"]], [self.ft])

    def test_02_changes_nothing_in_another_teachers_class(self):
        b, a, before = self.b, self.a, self.state()
        rec = [{"student_id": self.s1, "status": "present"}]
        for m, p, j in (("post", f"/api/batches/{b}/attendance", {"date": "2026-12-28", "records": rec}), ("post", f"/api/batches/{b}/assignments", {"title": "x"}), ("patch", f"/api/assignments/{a}", {"title": "x"}),
                        ("delete", f"/api/assignments/{a}", None), ("post", f"/api/assignments/{a}/grades", {"student_id": self.s1, "grade": 5}), ("put", f"/api/batches/{b}/meet-link", {"meet_link": "https://x.test/a"}),
                        ("post", f"/api/batches/{b}/sessions", {"date": "2026-12-30", "status": "cancelled"}), ("post", f"/api/batches/{b}/materials", {"title": "x", "url": "https://x.test"}), ("delete", f"/api/materials/{self.m}", None),
                        ("post", f"/api/batches/{b}/recordings", {"title": "x", "recorded_on": "2026-12-28", "url": "https://drive.google.com/file/d/z/view"}), ("delete", f"/api/recordings/{self.r}", None),
                        ("delete", f"/api/tutorials/{self.tu}", None), ("post", f"/api/tutorial-submissions/{self.ta}/grade", {"grade": 5}), ("delete", f"/api/class-docs/{self.cd}", None),
                        ("post", f"/api/results/{b}/publish", {}), ("patch", f"/api/batches/{b}", {"code": "Z"}), ("delete", f"/api/final-tests/{self.ft}", None),
                        ("post", f"/api/final-tests/{self.ft}/papers/{self.s1}/grade", {"grade": 5}), ("post", f"/api/final-tests/{self.ft}/papers/move", {"step": "submit", "student_ids": [self.s1]})):
            r = getattr(self.c, m)(p, json=j, headers=self.C); self.assertIn(r.status_code, (403, 404), (m, p, r.get_json()))
        fd = {"file": (io.BytesIO(b"student_login_id,grade\n"), "g.csv")}
        self.c.post(f"/api/import/grades?assignment_id={a}&dry_run=0", data=fd, headers=self.C, content_type="multipart/form-data")
        self.assertEqual(self.state(), before)

    def test_03_his_own_work_is_as_before(self):
        get = lambda p: self.c.get(p, headers=self.C).get_json()
        for p in ("/api/batches", "/api/my/batches"): self.assertEqual([x["id"] for x in get(p)], [self.own], p)
        self.assertEqual(get("/api/assignments"), []); self.assertEqual(get("/api/materials"), []); self.assertEqual(get("/api/recordings"), [])
        self.assertEqual({x["batch_id"] for x in get("/api/timetable")}, {self.own})
        self.assertEqual(get("/api/my/home")["to_grade"], 0)
        self.assertEqual(self.c.post(f"/api/batches/{self.own}/assignments", json={"title": "Mine"}, headers=self.C).status_code, 201)
        for p in ("/api/student-information", "/api/teacher-information", "/api/users", "/api/expenses", "/api/earnings", "/api/audit"):
            self.assertEqual(self.c.get(p, headers=self.C).status_code, 403, p)

    def paper(self, h=None):
        r = self.c.post("/api/staff/papers", data={"title": "Mid-term", "file": (io.BytesIO(PDF), "m.pdf")}, headers=h or self.T1, content_type="multipart/form-data"); return r.get_json()["id"]

    def bell(self, uid):
        return [r[0] for r in self.sql_("SELECT title FROM notifications WHERE user_id=? AND kind='test_paper' ORDER BY id", (uid,))]

    def test_04_test_papers_read_and_comment_not_approve(self):
        pid = self.paper(); u = f"/api/staff/papers/{pid}"
        j = self.c.get("/api/staff/papers", headers=self.C).get_json()
        self.assertEqual((j["sees_all"], j["can_review"]), (True, False)); self.assertIn(pid, [p["id"] for p in j["papers"]])
        d = self.c.get(u, headers=self.C).get_json()
        self.assertEqual([d[k] for k in ("can_decide", "can_upload", "can_edit", "can_delete")], [False] * 4)
        r = self.c.get(f"{u}/files/{d['versions'][0]['id']}", headers=self.C); self.assertEqual(r.status_code, 200); r.close()
        self.assertEqual(self.c.post(u + "/comments", json={"body": "Question 3 is too long"}, headers=self.C).status_code, 201)
        self.assertIn("Comment on your test paper: Mid-term", self.bell(self.t1))
        self.assertEqual(self.c.get(u, headers=self.T1).get_json()["comments"][0]["author"], "Chairman")
        # the teacher answers: he is told, once, and so is the head teacher
        self.assertEqual(self.c.post(u + "/comments", json={"body": "Shortened"}, headers=self.T1).status_code, 201)
        self.assertEqual(self.bell(self.ch).count("Reply on test paper: Mid-term"), 1); self.assertIn("Reply on test paper: Mid-term", self.bell(self.hd))
        for dec in ("approved", "changes"): self.assertEqual(self.c.post(u + "/comments", json={"body": "x", "decision": dec}, headers=self.C).status_code, 403)
        self.assertEqual(self.c.patch(u, json={"title": "x"}, headers=self.C).status_code, 403); self.assertEqual(self.c.delete(u, headers=self.C).status_code, 403)
        self.assertEqual(self.sql_("SELECT status FROM test_papers WHERE id=?", (pid,)), [("submitted",)])
        self.assertEqual(self.c.get(u, headers=self.T2).status_code, 404)

    def test_05_opt_in_tab_and_taking_it_back(self):
        tabs = lambda who: self.c.post("/api/auth/login", json={"login": f"{who}@v90.test", "password": PW}).get_json()["user"]["tabs"]
        self.assertIn("all_classes", tabs("ch")); self.assertNotIn("all_classes", tabs("t2"))   # "everything a teacher has" leaves it out
        self.assertEqual(self.c.get("/api/all-classes", headers=self.T2).status_code, 403)
        self.assertEqual(self.c.patch(f"/api/users/{self.s1}", json={"permissions": ["all_classes"]}, headers=self.H).status_code, 400)
        pid = self.paper()
        try:
            self.perms(self.ch, ["all_classes"]); self.assertNotIn("all_classes", tabs("ch"))   # needs Classroom too
            self.assertEqual(self.c.get("/api/all-classes", headers=self.C).status_code, 403)
            self.perms(self.ch, "all")   # taken back: works at once, on the same sign-in
            for p in self.reads() + ["/api/all-classes", f"/api/staff/papers/{pid}"]: self.assertIn(self.c.get(p, headers=self.C).status_code, (403, 404), p)
        finally: self.perms(self.ch, EVERYTHING + ["all_classes"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
