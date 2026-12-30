"""v0.8.85: final tests with an invigilator (finaltest.py)."""
import base64, datetime as dt, json, os, sqlite3, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
PW = "Passw0rd!x1"; MVT = dt.timezone(dt.timedelta(hours=5)); CL, CL2 = "client0001", "client0002"
FORM = "https://docs.google.com/forms/d/e/abc/viewform?usp=sf_link"
JPG = base64.b64encode(b"\xff\xd8\xff\xe0" + b"x" * 200).decode()


class V0885(unittest.TestCase):
    def setUp(self):
        os.environ.update(PORTAL_SKIP_FORCED_CHANGE="1", PORTAL_PHONE_OPTIONAL="1", ADMIN_EMAIL="admin@m.test", ADMIN_PASSWORD="AdminPass123")
        self.path = os.path.join(tempfile.mkdtemp(), "t.db"); os.environ["DATABASE_PATH"] = self.path
        url = os.environ.get("TEST_PG_URL", "")   # run the same tests on PostgreSQL: TEST_PG_URL=postgresql://... (the database is emptied)
        cfg = {"DATABASE_PATH": self.path, "SECRET_KEY": "k" * 40, "DATABASE_URL": url}
        if url:
            import psycopg
            with psycopg.connect(url, autocommit=True) as p: p.execute("DROP SCHEMA public CASCADE"); p.execute("CREATE SCHEMA public")
        from app import create_app
        from werkzeug.security import generate_password_hash
        self.app = create_app(cfg); self.c = self.app.test_client()
        import dbx
        con = dbx.Conn(url, self.path, {"users"})
        con.execute("INSERT INTO users(email,password_hash,full_name,role,login_id) VALUES(?,?,?,?,?)", ("admin@m.test", generate_password_hash("AdminPass123"), "Admin", "admin", "BAL/A/001")); con.commit(); con.close()
        self.at(12, 0); self.A = self.tok("admin@m.test", "AdminPass123")
        self.course = self.ok("post", "/api/courses", {"name": "Arabic", "status": "open"})["id"]
        self.t1, self.T = self.mk("teacher", "Teach"); self.t2, self.T2 = self.mk("teacher", "Other")
        self.b1 = self.ok("post", "/api/batches", {"course_id": self.course, "code": "B1", "capacity": 9, "teacher_id": self.t1})["id"]
        self.b2 = self.ok("post", "/api/batches", {"course_id": self.course, "code": "B2", "capacity": 9})["id"]
        self.s1, self.S1 = self.mk("student", "Aisha"); self.s2, self.S2 = self.mk("student", "Binta"); self.s3, self.S3 = self.mk("student", "Cala")
        for s, b in ((self.s1, self.b1), (self.s2, self.b1), (self.s3, self.b2)): self.ok("post", "/api/enrollments", {"student_id": s, "batch_id": b})
        self.i1, self.I = self.mk("invigilator", "Inv One"); self.i2, self.I2 = self.mk("invigilator", "Inv Two")

    def at(self, h, m, s=0): self.now = dt.datetime(2027, 3, 10, h, m, s, tzinfo=MVT); self.app.config["NOW"] = lambda: self.now
    def tok(self, login, pw=PW): return {"Authorization": "Bearer " + self.c.post("/api/auth/login", json={"login": login, "password": pw}).get_json()["token"]}
    def call(self, m, u, body=None, h=None): return getattr(self.c, m)(u, headers=h or self.A, **({"json": body or {}} if m != "get" else {}))
    def ok(self, m, u, body=None, h=None):
        r = self.call(m, u, body, h); self.assertLess(r.status_code, 300, f"{m} {u}: {r.get_data(as_text=True)[:300]}"); return r.get_json()
    def no(self, code, m, u, body=None, h=None):
        r = self.call(m, u, body, h); self.assertEqual(r.status_code, code, f"{m} {u}: {r.get_data(as_text=True)[:300]}"); return (r.get_json() or {}).get("error", "")
    def mk(self, role, name):
        e = name.lower().replace(" ", "") + "@m.test"; uid = self.ok("post", "/api/users", {"email": e, "password": PW, "full_name": name, "role": role})["id"]; return uid, self.tok(e)
    def new(self, **k):
        d = {"batch_id": self.b1, "title": "Final", "test_url": FORM, "date": "2027-03-10", "time": "14:00", "duration_min": 60, "invigilator_ids": [self.i1], **k}
        self.t = self.ok("post", "/api/final-tests", d)["id"]; self.u = f"/api/final-tests/{self.t}"; return self.t
    def access(self, *ids): return self.ok("post", self.u + "/access", {"student_ids": list(ids), "on": True})
    def enter(self, h=None, client=CL): return self.ok("post", self.u + "/enter", {"client": client, "accept_rules": True}, h or self.S1)
    def beat(self, h=None, client=CL, **k): return self.ok("post", self.u + "/beat", {"client": client, "cam": True, **k}, h or self.S1)

    def test_01_the_position(self):
        me = self.ok("get", "/api/auth/me", h=self.I)["user"]
        self.assertEqual((me["role"], me["tabs"], me["login_id"]), ("invigilator", ["final_test", "meeting_room"], "BAL/I/001"))
        self.assertEqual(self.ok("get", "/api/auth/me", h=self.I2)["user"]["login_id"], "BAL/I/002")
        # everything else in the portal is closed to an invigilator, also the routes open to "everyone signed in"
        allowed = ("/api/auth/", "/api/notifications", "/api/push/", "/api/final-tests", "/api/meetings")   # v0.8.87: meetings meant for staff or everyone
        n = 0
        for rule in self.app.url_map.iter_rules():
            f = self.app.view_functions[rule.endpoint]
            if not hasattr(f, "auth_roles") or rule.rule.startswith(allowed): continue
            for m in rule.methods - {"HEAD", "OPTIONS"}:
                u = __import__("re").sub(r"<[^>]+>", "1", rule.rule)
                self.assertEqual(self.call(m.lower(), u, h=self.I).status_code, 403, f"{m} {u}"); n += 1
        self.assertGreater(n, 250)
        self.no(400, "patch", f"/api/users/{self.i1}", {"permissions": ["fees"]})
        self.ok("get", "/api/admin/presence")   # who's online counts the new role

    def test_02_setting_up_checks_and_who_sees_it(self):
        base = {"batch_id": self.b1, "title": "F", "date": "2027-03-10", "time": "14:00"}
        for bad, word in (({"title": " "}, "title"), ({"batch_id": 99}, "Batch"), ({"time": "25:00"}, "date"), ({"date": "2027-03-01"}, "past"), ({"duration_min": 2}, "between"), ({"camera": "x"}, "camera"),
                          ({"test_url": "http://x.com/a"}, "https"), ({"test_url": "https://docs.google.com/forms/d/1/edit"}, "editing"), ({"test_url": "https://forms.gle/abc"}, "forms.gle"),
                          ({"test_url": "https://localhost/x"}, "https"), ({"invigilator_ids": [self.t1]}, "Invigilator")):
            self.assertIn(word, self.no(400, "post", "/api/final-tests", {**base, **bad}))
        self.assertEqual(self.ok("get", "/api/final-tests")["tests"], [])   # a refused test leaves nothing behind
        self.ok("post", "/api/final-tests", {**base, "test_url": "https://forms.gle/abc", "embed": False})
        self.new()
        self.assertEqual([x["id"] for x in self.ok("get", "/api/final-tests", h=self.I)["tests"]], [self.t]); self.assertEqual(self.ok("get", "/api/final-tests", h=self.I2)["tests"], [])
        self.no(404, "get", self.u + "/monitor", h=self.I2); self.no(404, "post", self.u + "/end", h=self.I2)
        self.assertEqual(len(self.ok("get", "/api/final-tests", h=self.T)["tests"]), 2); self.no(404, "get", self.u, h=self.T2)
        # nobody but an admin ever gets the link before the start
        for h in (self.T, self.S1, self.I): self.assertNotIn("docs.google.com", self.c.get("/api/final-tests", headers=h).get_data(as_text=True))
        self.assertNotIn("docs.google.com", self.c.get(self.u, headers=self.T).get_data(as_text=True)); self.assertNotIn("docs.google.com", self.c.get(self.u + "/monitor", headers=self.I).get_data(as_text=True))
        self.no(403, "post", "/api/final-tests", base, self.T); self.no(403, "post", "/api/final-tests", base, self.I); self.no(403, "post", self.u + "/access", {"student_ids": [self.s1], "on": True}, self.I)
        self.assertEqual(self.ok("get", "/api/notifications", h=self.I)["items"][0]["link"], f"final_test:{self.t}")

    def test_03_access_times_and_the_link(self):
        self.new(handin_min=2); self.at(13, 50)
        x = [t for t in self.ok("get", "/api/final-tests", h=self.S1)["tests"]][0]; self.assertFalse(x["access"])
        self.no(403, "post", self.u + "/enter", {"client": CL, "accept_rules": True}, self.S1); self.no(404, "post", self.u + "/enter", {"client": CL, "accept_rules": True}, self.S3)
        self.no(400, "post", self.u + "/access", {"student_ids": [self.s3], "on": True})
        self.access(self.s1); self.assertEqual(self.ok("get", "/api/notifications", h=self.S1)["items"][0]["kind"], "final_test")
        self.at(13, 30); self.assertIn("opens at", self.no(409, "post", self.u + "/enter", {"client": CL, "accept_rules": True}, self.S1))
        self.at(13, 50); self.assertIn("rules", self.no(400, "post", self.u + "/enter", {"client": CL}, self.S1)); self.enter()
        b = self.beat(); self.assertEqual((b["phase"], b["url"]), ("waiting", None))
        self.at(14, 1); self.assertIsNone(self.beat(cam=False)["url"])   # the camera is required
        b = self.beat(); self.assertEqual(b["url"], "https://docs.google.com/forms/d/e/abc/viewform?embedded=true"); self.assertEqual(b["ends_at"] - b["now"], 59 * 60)
        self.at(15, 0, 30); self.assertEqual((self.beat()["phase"], bool(self.beat()["url"])), ("handin", True))
        self.at(15, 2, 1); self.assertEqual(self.beat()["status"], "finished"); self.assertEqual(self.ok("get", self.u)["students"][0]["status"], "finished")
        self.no(409, "post", self.u + "/enter", {"client": CL, "accept_rules": True}, self.S1)

    def test_04_late_entry_and_letting_in(self):
        self.new(late_min=10); self.access(self.s1, self.s2); self.at(14, 11)
        self.assertIn("too late", self.no(409, "post", self.u + "/enter", {"client": CL, "accept_rules": True}, self.S1))
        self.ok("post", f"{self.u}/students/{self.s1}/action", {"action": "allow"}, self.I); self.enter()
        self.assertEqual(self.beat()["ends_at"] - self.beat()["now"], 49 * 60)   # no extra time for coming late
        # access cannot be taken away from someone inside, nor from someone who took it
        self.no(409, "post", self.u + "/access", {"student_ids": [self.s1], "on": False}); self.assertEqual(self.ok("post", self.u + "/access", {"student_ids": [self.s2], "on": False})["changed"], 1)

    def test_05_the_room_sees_what_happens(self):
        self.new(uploads=False); self.access(self.s1, self.s2); self.at(14, 0); self.enter()
        self.beat(); self.beat(away=True); self.beat(away=True); self.beat(hand=True); self.beat(cam=False)
        m = self.ok("get", self.u + "/monitor", h=self.I); s = m["students"][0]
        self.assertEqual((s["online"], s["away_count"], s["hand"], s["cam"], m["students"][1]["status"]), (True, 1, True, False, "allowed"))
        self.assertEqual([e["kind"] for e in m["events"]], ["entered", "cam_on", "left_page", "back", "hand", "cam_off"])
        self.ok("post", f"{self.u}/students/{self.s1}/action", {"action": "hand_down"}, self.I); self.assertFalse(self.beat()["hand"])
        self.at(14, 5); self.assertFalse(self.ok("get", self.u + "/monitor", h=self.I)["students"][0]["online"]); self.beat()
        self.assertIn(("gap", "300"), [(e["kind"], e["detail"]) for e in self.ok("get", self.u + "/monitor", h=self.I)["events"]])
        # one device at a time
        self.enter(client=CL2); self.assertEqual(self.beat()["status"], "elsewhere"); self.no(409, "post", self.u + "/finish", {"client": CL}, self.S1); self.assertEqual(self.beat(client=CL2)["status"], "in")
        # time for one and for all, then the end
        self.ok("post", f"{self.u}/students/{self.s1}/action", {"action": "add_time", "minutes": 5}, self.I); self.ok("post", self.u + "/add-time", {"minutes": 10}, self.I); self.no(400, "post", self.u + "/add-time", {"minutes": 999}, self.I)
        b = self.beat(client=CL2); self.assertEqual(b["ends_at"] - b["now"], 70 * 60); self.assertEqual(self.ok("get", self.u + "/monitor", h=self.I)["test"]["ends_at"] - b["now"], 65 * 60)
        self.no(409, "delete", self.u)
        self.no(400, "post", f"{self.u}/students/{self.s1}/action", {"action": "remove"}, self.I); self.ok("post", f"{self.u}/students/{self.s1}/action", {"action": "remove", "reason": "phone"}, self.I)
        self.assertEqual(self.beat(client=CL2)["status"], "removed"); self.no(403, "post", self.u + "/enter", {"client": CL, "accept_rules": True}, self.S1)
        self.ok("post", f"{self.u}/students/{self.s1}/action", {"action": "allow"}, self.I); self.enter()
        self.ok("post", self.u + "/end", h=self.I); self.assertEqual(self.beat()["phase"], "handin"); self.no(403, "post", self.u + "/reopen", h=self.I); self.ok("post", self.u + "/reopen"); self.assertEqual(self.beat()["phase"], "running")
        self.assertEqual(self.ok("post", self.u + "/finish", {"client": CL}, self.S1)["status"], "finished")

    def test_06_messages_pictures_and_camera_notes(self):
        self.new(); self.access(self.s1, self.s2); self.at(14, 0); self.enter(); self.enter(self.S2); self.beat(); self.beat(self.S2)
        self.ok("post", self.u + "/messages", {"body": "All well"}, self.I); self.ok("post", self.u + "/messages", {"body": "Only you", "student_id": self.s1}, self.I); self.ok("post", self.u + "/messages", {"client": CL, "body": "Help"}, self.S1)
        self.assertEqual([m["body"] for m in self.beat()["messages"]], ["All well", "Only you", "Help"]); self.assertEqual([m["body"] for m in self.beat(self.S2)["messages"]], ["All well"])
        self.no(400, "post", self.u + "/frame", {"client": CL, "image": base64.b64encode(b"<html>").decode()}, self.S1); self.no(413, "post", self.u + "/frame", {"client": CL, "image": "A" * 90000}, self.S1)
        self.ok("post", self.u + "/frame", {"client": CL, "image": JPG}, self.S1)
        f = f"{self.u}/students/{self.s1}/frame"; r = self.c.get(f, headers=self.I); self.assertEqual((r.status_code, r.mimetype, r.data[:3]), (200, "image/jpeg", b"\xff\xd8\xff")); self.no(403, "get", f, h=self.S2); self.no(404, "get", f, h=self.I2)
        peer = f"v:{self.i1}:abcdef123456"
        self.ok("post", self.u + "/signal", {"peer": peer, "to": f"s:{self.s1}", "kind": "want", "data": "{}"}, self.I)
        self.assertEqual(self.beat(self.S2)["signals"], []); self.assertEqual(self.beat()["signals"], [{"from": peer, "kind": "want", "data": "{}"}]); self.assertEqual(self.beat()["signals"], [])
        self.ok("post", self.u + "/signal", {"client": CL, "to": peer, "kind": "offer", "data": "x"}, self.S1)
        self.assertEqual(self.ok("get", f"{self.u}/monitor?peer={peer}", h=self.A)["signals"], [])   # another person's page name gives nothing
        self.assertEqual(self.ok("get", f"{self.u}/monitor?peer={peer}", h=self.I)["signals"], [{"from": f"s:{self.s1}", "kind": "offer", "data": "x"}])
        for h, d in ((self.S1, {"client": CL, "to": f"s:{self.s2}", "kind": "offer"}), (self.S1, {"client": CL, "to": f"v:{self.i2}:abcdef123456", "kind": "offer"}), (self.S1, {"client": CL, "to": peer, "kind": "want"}),
                     (self.I, {"peer": f"v:{self.i2}:abcdef123456", "to": f"s:{self.s1}", "kind": "want"}), (self.I, {"peer": peer, "to": f"s:{self.s3}", "kind": "want"})): self.no(400, "post", self.u + "/signal", d, h)
        # nothing of the camera is left when the test has closed
        self.at(16, 0); self.ok("get", "/api/final-tests"); self.no(404, "get", f, h=self.I)

    def test_07_removing_people_and_the_test(self):
        self.new(uploads=False); self.access(self.s1, self.s2); self.at(14, 0); self.enter(); self.beat(); self.ok("post", self.u + "/messages", {"body": "Hi", "student_id": self.s1}, self.I)
        self.ok("post", self.u + "/finish", {"client": CL}, self.S1)
        for uid in (self.s1, self.i1): self.ok("delete", f"/api/users/{uid}", {"password": "AdminPass123"})
        self.assertEqual([s["id"] for s in self.ok("get", self.u)["students"]], [self.s2]); self.no(409, "delete", f"/api/batches/{self.b1}")
        self.ok("post", self.u + "/end"); self.at(14, 10); self.ok("delete", self.u); self.no(404, "get", self.u)

    def test_08_a_limited_admin_needs_the_area(self):
        self.new(); uid = self.mk("admin", "Lim")[0]; self.ok("patch", f"/api/users/{uid}", {"permissions": ["classroom"]}); h = self.tok("lim@m.test")
        self.no(403, "get", "/api/final-tests", h=h); self.no(403, "get", self.u + "/monitor", h=h)
        self.ok("patch", f"/api/users/{uid}", {"permissions": ["final_test"]}); self.ok("get", self.u + "/monitor", h=h)


class Upgrade(unittest.TestCase):
    def test_an_older_database_accepts_the_new_position(self):
        from app import create_app
        old = open(os.path.join(ROOT, "tests/fixtures/schema_v0_8_8.sql"), encoding="utf-8").read(); self.assertNotIn("invigilator", old)
        p = os.path.join(tempfile.mkdtemp(), "o.db"); c = sqlite3.connect(p); c.executescript(old)
        c.execute("INSERT INTO users(email,password_hash,full_name,role) VALUES('a@a.a','x','A','teacher')"); c.commit(); c.close()
        create_app({"DATABASE_PATH": p}); create_app({"DATABASE_PATH": p})
        c = sqlite3.connect(p); c.execute("INSERT INTO users(email,password_hash,full_name,role) VALUES('i@a.a','x','I','invigilator')")
        with self.assertRaises(sqlite3.IntegrityError): c.execute("INSERT INTO users(email,password_hash,full_name,role) VALUES('z@a.a','x','Z','boss')")
        self.assertEqual(c.execute("SELECT full_name,role FROM users WHERE id=1").fetchone(), ("A", "teacher")); self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(), [])


if __name__ == "__main__": unittest.main()
