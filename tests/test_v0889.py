"""v0.8.89: results per course: the setup, each part's marks, what a student sees, publishing, permissions, and the types of work."""
import datetime as dt, io, os, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MVT = dt.timezone(dt.timedelta(hours=5)); PW = "Password123"
DHI = {"classwork": 10, "tutorials": 10, "assignments": 20, "final_test": 60}
ARA = {"assignments": 20, "tutorials": 10, "class_test": 30, "final_test": 40}


class V0889(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.mkdtemp(); self.path = os.path.join(tmp, "t.db")
        old = os.environ.get("SEED_DEMO")
        os.environ.update(DATABASE_PATH=self.path, ADMIN_EMAIL="admin@v89.test", ADMIN_PASSWORD="AdminPass123", SEED_DEMO="0")
        import importlib; importlib.reload(sys.modules["seed"]) if "seed" in sys.modules else importlib.import_module("seed")
        os.environ.pop("SEED_DEMO") if old is None else os.environ.update(SEED_DEMO=old)
        from app import create_app
        self.app = create_app({"DATABASE_PATH": self.path, "FILE_STORAGE": "db"}); self.c = self.app.test_client()
        self.app.config["NOW"] = lambda: dt.datetime(2026, 12, 26, 12, 0, tzinfo=MVT)
        self.H = self.login("admin@v89.test", "AdminPass123")
        mk = lambda e, role: self.ok("post", "/api/users", {"email": f"{e}@v89.test", "password": PW, "full_name": e.upper(), "role": role, "phone": "7771234"})["id"]
        self.t1, self.t2, self.s1, self.s2, self.s3 = mk("t1", "teacher"), mk("t2", "teacher"), mk("s1", "student"), mk("s2", "student"), mk("s3", "student")
        self.lim = mk("lim", "admin"); self.sql("UPDATE users SET must_change_password=0")
        self.ok("patch", f"/api/users/{self.lim}", {"permissions": ["fees"]})
        crs = lambda n: self.ok("post", "/api/courses", {"name": n, "monthly_fee_mvr": 0, "status": "open"})["id"]
        self.ara, self.dhi = crs("Arabic Level 1"), crs("Dhivehi Level 1")
        bat = lambda co, code, t: self.ok("post", "/api/batches", {"course_id": co, "code": code, "teacher_id": t, "capacity": 9, "start_date": "2026-09-01"})["id"]
        self.a, self.d = bat(self.ara, "A1", self.t1), bat(self.dhi, "D1", self.t2)
        for s, b in ((self.s1, self.a), (self.s2, self.a), (self.s3, self.d)): self.ok("post", "/api/enrollments", {"student_id": s, "batch_id": b})
        self.T1, self.T2, self.S1, self.S2, self.S3, self.LIM = (self.login(f"{x}@v89.test", PW) for x in ("t1", "t2", "s1", "s2", "s3", "lim"))

    def login(self, who, pw):
        return {"Authorization": "Bearer " + self.c.post("/api/auth/login", json={"login": who, "password": pw}).get_json()["token"]}

    def sql(self, q, a=()):
        con = sqlite3.connect(self.path)
        try: r = con.execute(q, a).fetchall(); con.commit(); return r
        finally: con.close()

    def ok(self, m, p, j=None, h=None):
        r = getattr(self.c, m)(p, json=j, headers=h or self.H); self.assertIn(r.status_code, (200, 201), r.get_json()); return r.get_json()

    def code(self, m, p, j=None, h=None): return getattr(self.c, m)(p, json=j, headers=h or self.H).status_code
    def setup_(self, co, parts, pm=50): return self.ok("put", f"/api/courses/{co}/results-setup", {"parts": parts, "pass_mark": pm})
    def item(self, b, kind, mx, h=None, **k): return self.ok("post", f"/api/batches/{b}/assignments", {"title": kind, "kind": kind, "max_points": mx, **k}, h)["id"]
    def grade(self, aid, sid, n, h=None): return self.ok("post", f"/api/assignments/{aid}/grades", {"student_id": sid, "grade": n}, h)
    def tut(self, co, **k): return self.ok("post", "/api/tutorials", {"title": "Tut", "text": "x", "course_id": co, "max_points": 10, **k})["id"]
    def mine(self, h): return self.ok("get", "/api/my/grades", h=h)[0]["result"]
    def answer(self, tid, h): self.assertIn(self.c.post(f"/api/tutorials/{tid}/submission", data={"text": "a"}, headers=h, content_type="multipart/form-data").status_code, (200, 201))
    def tgrade(self, tid, sid, n):
        x = self.sql("SELECT id FROM tutorial_submissions WHERE tutorial_id=? AND student_id=?", (tid, sid))[0][0]; self.ok("post", f"/api/tutorial-submissions/{x}/grade", {"grade": n})
    def row(self, b, sid, h=None): return [s for s in self.ok("get", f"/api/results/{b}", h=h)["students"] if s["student_id"] == sid][0]

    def test_01_setup_rules_and_permissions(self):
        u = f"/api/courses/{self.ara}/results-setup"
        self.assertEqual(self.ok("get", u), {"parts": {}, "pass_mark": 50})
        for bad in ({"class_test": 50}, {"class_test": 101}, {"x": 100}, {"class_test": "a"}, {"class_test": 110, "final_test": -10}, None):
            self.assertEqual(self.code("put", u, {"parts": bad}), 400, bad)
        self.assertEqual(self.code("put", u, {"parts": ARA, "pass_mark": 0}), 400)
        self.assertEqual(self.setup_(self.ara, {**ARA, "classwork": ""})["parts"], ARA); self.setup_(self.dhi, DHI, 60)
        self.assertEqual(self.ok("get", f"/api/courses/{self.dhi}/results-setup"), {"parts": DHI, "pass_mark": 60})
        for h in (self.T1, self.S1, self.LIM):
            self.assertEqual((self.code("get", u, h=h), self.code("put", u, {"parts": {}}, h)), (403, 403))
        for h, want in ((self.T1, 200), (self.T2, 403), (self.S1, 403), (self.LIM, 403)): self.assertEqual(self.code("get", f"/api/results/{self.a}", h=h), want)
        for h in (self.T1, self.S1, self.LIM):
            for w in ("publish", "withdraw"): self.assertEqual(self.code("post", f"/api/results/{self.a}/{w}", {}, h), 403)
        self.setup_(self.ara, {}); self.assertEqual(self.ok("get", u)["parts"], {})
        co = self.ok("post", "/api/courses", {"name": "Empty", "monthly_fee_mvr": 0, "status": "open"})["id"]; self.setup_(co, DHI)
        self.ok("delete", f"/api/courses/{co}"); self.assertEqual(self.sql("SELECT COUNT(*) FROM course_result_parts WHERE course_id=?", (co,))[0][0], 0)

    def test_02_each_course_shows_its_own_parts(self):
        self.assertIsNone(self.mine(self.S1))   # no setup: as before
        self.setup_(self.ara, ARA); self.setup_(self.dhi, DHI)
        self.assertEqual([p["part"] for p in self.mine(self.S1)["parts"]], ["tutorials", "assignments", "class_test", "final_test"])
        self.assertEqual([p["part"] for p in self.mine(self.S3)["parts"]], ["classwork", "tutorials", "assignments", "final_test"])
        ct = self.item(self.a, "test", 40, self.T1, due_date="2026-12-20"); self.grade(ct, self.s1, 30, self.T1)
        a1, a2 = self.item(self.a, "assignment", 10), self.item(self.a, "assignment", 30); self.grade(a1, self.s1, 5); self.grade(a2, self.s1, 25)
        r = self.mine(self.S1); m = {p["part"]: p["marks"] for p in r["parts"]}
        self.assertEqual(m, {"tutorials": None, "assignments": 15.0, "class_test": 22.5, "final_test": None}); self.assertEqual((r["earned"], r["out_of"], r["final"]), (37.5, 50, None))
        self.assertEqual([(i["title"], i["grade"]) for p in r["parts"] if p["part"] == "class_test" for i in p["items"]], [("test", 30)])
        self.assertTrue(all(i["grade"] is None for p in self.mine(self.S2)["parts"] for i in p["items"]))   # nobody else's marks
        # a quiz in a course without a class test is shown apart and does not count
        z = self.item(self.d, "test", 10); self.grade(z, self.s3, 9); r = self.mine(self.S3)
        self.assertEqual((r["out_of"], [i["grade"] for i in r["other"]]), (0, [9]))

    def test_03_a_test_already_held_is_entered_quietly_and_types_can_change(self):
        n = lambda k: self.sql("SELECT COUNT(*) FROM notifications WHERE kind=?", (k,))[0][0]
        x = self.item(self.a, "test", 20, self.T1, due_date="2026-12-20"); self.assertEqual(n("assignment_new"), 0)
        self.item(self.a, "test", 20, due_date="2026-12-30"); self.assertEqual(n("assignment_new"), 2)
        self.grade(x, self.s1, 18, self.T1); self.assertEqual(self.sql("SELECT title FROM notifications WHERE kind='grade'"), [("Test result",)])
        self.setup_(self.ara, ARA); self.ok("patch", f"/api/assignments/{x}", {"kind": "final_test"}, self.T1)
        self.assertEqual({p["part"]: p["marks"] for p in self.mine(self.S1)["parts"]}["final_test"], 36.0)
        self.assertEqual(self.code("patch", f"/api/assignments/{x}", {"kind": "zzz"}), 400)
        self.assertEqual({a["type"] for a in self.ok("get", f"/api/assignments?batch_id={self.a}")}, {"test", "final_test"})
        h = self.item(self.a, "classwork", 5); todo = lambda: [t["id"] for t in self.ok("get", "/api/my/home", h=self.S1)["todo"]]
        self.assertIn(h, todo()); self.grade(h, self.s1, 4); self.assertNotIn(h, todo())   # marked without a hand-in: nothing left to do

    def test_04_tutorials_of_the_batch_time_only(self):
        self.setup_(self.dhi, DHI)
        old, new, note = self.tut(self.dhi), self.tut(self.dhi), self.tut(self.dhi, max_points="")
        self.sql("UPDATE tutorials SET created_at='2026-08-31 18:59:59' WHERE id=?", (old,)); self.sql("UPDATE tutorials SET created_at='2026-08-31 19:00:00' WHERE id=?", (new,))   # 1 Sept 00:00 in Maldives
        part = lambda: [p for p in self.mine(self.S3)["parts"] if p["part"] == "tutorials"][0]
        self.assertEqual([i["id"] for i in part()["items"]], [new])
        self.answer(new, self.S3); self.assertEqual([w for w in self.row(self.d, self.s3)["not_ready"] if w["part"] == "tutorials"], [{"why": "to_grade", "part": "tutorials", "n": 1}])
        self.tgrade(new, self.s3, 7); self.assertEqual(part()["marks"], 7.0)
        self.sql("UPDATE tutorial_submissions SET submitted_at='2026-10-01 00:00:00'"); self.sql("UPDATE batches SET last_class_date='2026-12-01' WHERE id=?", (self.d,))
        later = self.tut(self.dhi); self.sql("UPDATE tutorials SET created_at='2026-12-05 00:00:00' WHERE id=?", (later,)); self.assertEqual(part()["count"], 1)   # the next batch's

    def ready_arabic(self):
        self.setup_(self.ara, ARA)
        tid = self.tut(self.ara); self.sql("UPDATE tutorials SET created_at='2026-10-01 00:00:00'"); self.answer(tid, self.S1); self.tgrade(tid, self.s1, 10)
        a, b = self.item(self.a, "assignment", 10), self.item(self.a, "assignment", 10); self.grade(a, self.s1, 10)   # b: never handed in
        ct, ft = self.item(self.a, "test", 100), self.item(self.a, "final_test", 100)
        self.grade(ct, self.s1, 50); self.grade(ft, self.s1, 50); self.grade(ct, self.s2, 90)
        return b, ct, ft

    def test_05_publish_update_and_take_back(self):
        self.assertEqual(self.code("post", f"/api/results/{self.a}/publish", {}), 409)   # no setup
        b, ct, ft = self.ready_arabic()
        r = self.row(self.a, self.s1, self.T1); self.assertEqual((r["earned"], r["out_of"], r["missing"]), (65.0, 100, 1))   # so far: the missing work is not counted
        self.assertEqual((r["if_published"]["total"], r["if_published"]["passed"]), (55.0, True))   # final: it is 0
        self.assertEqual(self.row(self.a, self.s2)["not_ready"], [{"why": "no_mark", "part": "final_test", "n": 1}])
        self.assertEqual(self.ok("post", f"/api/results/{self.a}/publish", {}), {"ok": True, "published": 1, "not_ready": 1})
        f = self.mine(self.S1)["final"]; self.assertEqual((f["total"], f["passed"], sum(p["marks"] for p in f["parts"])), (55.0, True, 55.0)); self.assertIsNone(self.mine(self.S2)["final"])
        n = lambda: self.sql("SELECT title FROM notifications WHERE title LIKE 'Final result%' ORDER BY id")
        self.assertEqual(n(), [("Final result",)]); self.ok("post", f"/api/results/{self.a}/publish", {}); self.assertEqual(len(n()), 1)   # nothing changed: no second message
        self.grade(ft, self.s1, 20); self.assertEqual(self.mine(self.S1)["final"]["total"], 55.0); self.assertTrue(self.row(self.a, self.s1)["changed"])   # as published
        self.ok("post", f"/api/results/{self.a}/publish", {}); f = self.mine(self.S1)["final"]; self.assertEqual((f["total"], f["passed"]), (43.0, False)); self.assertEqual(n()[-1], ("Final result updated",))
        self.assertEqual(self.ok("get", f"/api/student-information/{self.s1}")["progress"][0]["result"]["final"]["total"], 43.0)
        self.assertEqual(self.ok("post", f"/api/results/{self.a}/withdraw", {})["withdrawn"], 1); self.assertIsNone(self.mine(self.S1)["final"])
        self.assertEqual(self.code("post", f"/api/results/{self.a}/withdraw", {}), 409)

    def test_06_final_test_tab_grade_counts_and_waiting_is_not_shown(self):
        self.setup_(self.ara, ARA); x = self.item(self.a, "test", 100)
        self.sql("INSERT INTO final_tests(batch_id,title,starts_at,created_at,duration_min,assignment_id) VALUES(?,?,?,?,?,?)", (self.a, "Final", "2026-12-24 05:00:00", "2026-12-23 05:00:00", 60, x))
        self.sql("INSERT INTO submissions(assignment_id,student_id,grade,graded_at) VALUES(?,?,80,'2026-12-25')", (x, self.s1))
        fin = lambda h: [p for p in self.mine(h)["parts"] if p["part"] == "final_test"][0]
        self.assertEqual(fin(self.S1)["marks"], 32.0); self.assertEqual(fin(self.S2)["items"], [])
        self.assertEqual(self.code("patch", f"/api/assignments/{x}", {"kind": "assignment"}), 409)

    def test_07_excel_and_removing_a_student(self):
        import openpyxl
        self.ready_arabic(); self.ok("post", f"/api/results/{self.a}/publish", {})
        r = self.c.get(f"/api/batches/{self.a}/gradebook.xlsx", headers=self.H); v = list(openpyxl.load_workbook(io.BytesIO(r.data)).active.iter_rows(values_only=True))
        self.assertIn("Final mark", v[0]); self.assertIn(55, [x[v[0].index("Final mark")] for x in v[1:]]); self.assertEqual(self.c.get(f"/api/batches/{self.a}/gradebook.pdf", headers=self.H).status_code, 200)
        import removeperson; self.assertIn(("final_results", "student_id"), removeperson.PLAN)

    def test_08_an_older_database_gets_the_columns(self):
        import dbx
        con = sqlite3.connect(self.path); con.executescript("DROP TABLE final_results; DROP TABLE course_result_parts; ALTER TABLE assignments DROP COLUMN result_part; ALTER TABLE courses DROP COLUMN pass_mark; UPDATE schema_meta SET version='old';"); con.close()
        from app import create_app
        self.c = create_app({"DATABASE_PATH": self.path, "FILE_STORAGE": "db"}).test_client()
        self.assertEqual(self.ok("get", f"/api/courses/{self.ara}/results-setup"), {"parts": {}, "pass_mark": 50})


if __name__ == "__main__":
    unittest.main()
