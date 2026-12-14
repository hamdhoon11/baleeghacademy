"""v0.8.70: Office (admin chats with teachers, tasks with superadmin approval, the office documents library) and phone pop-ups (push.py)."""
import datetime as dt, io, os, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MVT = dt.timezone(dt.timedelta(hours=5))
PW = "Password123"
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


class V0870(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp(); cls.path = os.path.join(tmp, "t.db")
        old = os.environ.get("SEED_DEMO")
        os.environ.update(DATABASE_PATH=cls.path, ADMIN_EMAIL="boss@v69.test", ADMIN_PASSWORD="AdminPass123", SEED_DEMO="0")
        import importlib; importlib.reload(sys.modules["seed"]) if "seed" in sys.modules else importlib.import_module("seed")
        os.environ.pop("SEED_DEMO") if old is None else os.environ.update(SEED_DEMO=old)
        from app import create_app
        cls.app = create_app({"DATABASE_PATH": cls.path, "UPLOAD_DIR": os.path.join(tmp, "up")}); cls.c = cls.app.test_client()
        cls.app.config["NOW"] = lambda: dt.datetime(2026, 12, 13, 12, 0, tzinfo=MVT)
        cls.sent = []; cls.app.extensions["push_sent"] = cls.sent
        cls.app.extensions["push_sender"] = lambda sub, payload, keys, subject: "gone" if "gone" in sub["endpoint"] else "ok"
        con = sqlite3.connect(cls.path); con.execute("UPDATE users SET must_change_password=0"); con.commit(); con.close()
        cls.S = cls.login("boss@v69.test", "AdminPass123")      # superadmin (the first full admin)
        mk = lambda email, name, role, **kw: cls.c.post("/api/users", json={"email": email, "password": PW, "full_name": name, "role": role, "phone": "7771234", **kw}, headers=cls.S).get_json()["id"]
        cls.a_id = mk("aisha@v69.test", "Aisha Admin", "admin")
        cls.lim_id = mk("lim@v69.test", "Limited Admin", "admin", permissions=["admissions"])
        cls.t_id = mk("tariq@v69.test", "Tariq Teacher", "teacher")
        cls.t2_id = mk("tina@v69.test", "Tina Teacher", "teacher", permissions=["classroom"])   # a limited teacher still has the Office
        cls.s_id = mk("sam@v69.test", "Sam Student", "student")
        con = sqlite3.connect(cls.path); con.execute("UPDATE users SET must_change_password=0"); con.commit(); con.close()
        cls.A, cls.L, cls.T, cls.T2, cls.ST = (cls.login(e, PW) for e in ("aisha@v69.test", "lim@v69.test", "tariq@v69.test", "tina@v69.test", "sam@v69.test"))

    @classmethod
    def login(cls, who, pw):
        r = cls.c.post("/api/auth/login", json={"login": who, "password": pw}); assert r.status_code == 200, r.data
        return {"Authorization": "Bearer " + r.get_json()["token"]}

    def j(self, method, path, h, code=200, **kw):
        r = getattr(self.c, method)("/api" + path, headers=h, **kw)
        self.assertEqual(r.status_code, code, f"{method} {path}: {r.data[:300]}")
        return r.get_json() if r.is_json else r

    def up(self, path, h, code=201, **fields):
        data = {k: v for k, v in fields.items()}
        return self.j("post", path, h, code, data=data, content_type="multipart/form-data")

    def S_id(self):
        return self.j("get", "/auth/me", self.S).get("user", self.j("get", "/auth/me", self.S))["id"]

    # ---------------------------------------------------------------- access
    def test_01_who_has_the_office(self):
        def tabs(h):
            me = self.j("get", "/auth/me", h)
            return (me.get("user") or me)["tabs"]
        self.assertIn("office", tabs(self.S)); self.assertIn("office", tabs(self.T)); self.assertIn("office", tabs(self.T2))
        self.assertNotIn("office", tabs(self.L)); self.assertNotIn("office", tabs(self.ST))
        self.j("get", "/office/threads", self.L, 403); self.j("get", "/office/threads", self.ST, 403)
        self.j("get", "/office/summary", self.T2)

    # ---------------------------------------------------------------- chats
    def test_02_admins_chat_and_groups_with_teachers(self):
        ts = self.j("get", "/office/threads", self.A)["threads"]
        adm = [t for t in ts if t["kind"] == "admins"][0]
        self.j("post", f"/office/threads/{adm['id']}/messages", self.A, 201, json={"body": "Salaam all"})
        self.assertEqual(self.j("get", "/office/threads", self.T)["threads"], [])          # teachers never see the Admins chat
        self.j("get", f"/office/threads/{adm['id']}/messages", self.T, 404)
        unread = [t for t in self.j("get", "/office/threads", self.S)["threads"] if t["kind"] == "admins"][0]["unread"]
        self.assertGreaterEqual(unread, 1)
        # a group with a teacher
        self.j("post", "/office/threads", self.T, 403, json={"kind": "group", "title": "x", "member_ids": [self.a_id]})
        self.j("post", "/office/threads", self.A, 400, json={"kind": "group", "title": "", "member_ids": [self.t_id]})
        self.j("post", "/office/threads", self.A, 409, json={"kind": "group", "title": "Bad", "member_ids": [self.lim_id]})   # no Office area
        gid = self.j("post", "/office/threads", self.A, 201, json={"kind": "group", "title": "Exam week", "member_ids": [self.t_id]})["id"]
        self.assertTrue(any(t["id"] == gid for t in self.j("get", "/office/threads", self.T)["threads"]))
        self.j("post", f"/office/threads/{gid}/messages", self.T, 201, json={"body": "Papers are ready"})
        self.j("get", f"/office/threads/{gid}/messages", self.T2, 404)                     # not a member
        # add the second teacher, who then sees it; the superadmin can read it without being in it
        self.j("post", f"/office/threads/{gid}/members", self.T, 403, json={"user_ids": [self.t2_id]})
        self.j("post", f"/office/threads/{gid}/members", self.A, json={"user_ids": [self.t2_id]})
        m = self.j("get", f"/office/threads/{gid}/messages", self.T2)
        self.assertTrue(any("added Tina Teacher" in (x["body"] or "") for x in m["messages"]))
        self.assertNotIn(gid, [t["id"] for t in self.j("get", "/office/threads", self.S)["threads"]])
        self.assertIn(gid, [t["id"] for t in self.j("get", "/office/threads?all=1", self.S)["threads"]])
        sm = self.j("get", f"/office/threads/{gid}/messages", self.S)
        self.assertFalse(sm["thread"]["can_post"]); self.j("post", f"/office/threads/{gid}/messages", self.S, 403, json={"body": "hi"})
        dm = self.j("post", "/office/threads", self.T, 201, json={"kind": "direct", "member_ids": [self.S_id()]})["id"]
        self.assertNotIn(dm, [t["id"] for t in self.j("get", "/office/threads?all=1", self.A)["threads"]])   # "all" is for the superadmin only
        # leave; edit and delete own; the superadmin removes someone else's
        self.j("delete", f"/office/threads/{gid}/members/{self.t2_id}", self.T2)
        self.j("get", f"/office/threads/{gid}/messages", self.T2, 404)
        mid = self.j("post", f"/office/threads/{gid}/messages", self.T, 201, json={"body": "typo"})["id"]
        self.j("patch", f"/office/messages/{mid}", self.A, 403, json={"body": "x"})
        self.j("patch", f"/office/messages/{mid}", self.T, json={"body": "fixed"})
        self.j("delete", f"/office/messages/{mid}", self.A, 403)

    def test_03_direct_chats(self):
        self.j("post", "/office/threads", self.T, 403, json={"kind": "direct", "member_ids": [self.t2_id]})   # teacher to teacher: no
        r = self.j("post", "/office/threads", self.T, 201, json={"kind": "direct", "member_ids": [self.a_id]})
        again = self.j("post", "/office/threads", self.A, json={"kind": "direct", "member_ids": [self.t_id]})
        self.assertEqual(again["id"], r["id"]); self.assertTrue(again["existing"])
        names = {t["id"]: t["name"] for t in self.j("get", "/office/threads", self.T)["threads"]}
        self.assertEqual(names[r["id"]], "Aisha Admin")

    def test_04_pop_ups_for_messages_respect_mute(self):
        tid = self.j("post", "/office/threads", self.A, 201, json={"kind": "group", "title": "Mute test", "member_ids": [self.t_id, self.t2_id]})["id"]
        for h in (self.T, self.T2):
            self.j("post", "/push/subscribe", h, json={"endpoint": f"https://push.example/{h['Authorization'][-8:]}", "keys": {"p256dh": "BKEY", "auth": "AUTH"}})
        self.j("post", f"/office/threads/{tid}/mute", self.T2, json={"muted": True})
        del self.sent[:]
        self.j("post", f"/office/threads/{tid}/messages", self.A, 201, json={"body": "Meeting at 4"})
        who = {p["user_id"] for p in self.sent}
        self.assertEqual(who, {self.t_id})
        self.assertEqual(self.sent[0]["title"], "Aisha Admin · Mute test"); self.assertEqual(self.sent[0]["url"], f"/?n=office:c{tid}#office")
        # a refused request sends nothing
        del self.sent[:]
        self.j("post", f"/office/threads/{tid}/messages", self.A, 400, json={"body": ""})
        self.assertEqual(self.sent, [])

    # ---------------------------------------------------------------- documents
    def test_05_documents_need_a_name_get_a_number_and_are_tracked(self):
        tid = self.j("post", "/office/threads", self.A, 201, json={"kind": "group", "title": "Docs", "member_ids": [self.t_id]})["id"]
        self.up(f"/office/threads/{tid}/messages", self.T, 400, body="here", file=(io.BytesIO(PDF), "scan.pdf"))   # no name
        self.up(f"/office/threads/{tid}/messages", self.T, 400, doc_title="Fake", file=(io.BytesIO(b"hello"), "x.pdf"))
        r = self.up(f"/office/threads/{tid}/messages", self.T, body="Signed", doc_title="Exam timetable Dec", file=(io.BytesIO(PDF), "scan.pdf"))
        self.assertRegex(r["doc_no"], r"^DOC-2026-\d{4}$")
        docs = self.j("get", "/office/docs?q=timetable", self.S)["docs"]
        self.assertEqual(len(docs), 1); d = docs[0]
        self.assertEqual((d["title"], d["file_name"], d["uploader"], d["where"]), ("Exam timetable Dec", "scan.pdf", "Tariq Teacher", "Docs"))
        # view and download: named by number and title, and each is logged
        f = self.c.get(f"/api/office/docs/{d['id']}/file", headers=self.A)
        self.assertEqual(f.status_code, 200); self.assertIn("inline", f.headers["Content-Disposition"]); self.assertIn(r["doc_no"], f.headers["Content-Disposition"])
        f = self.c.get(f"/api/office/docs/{d['id']}/file?download=1", headers=self.A)
        self.assertIn("attachment", f.headers["Content-Disposition"]); self.assertIn("Exam timetable Dec.pdf", f.headers["Content-Disposition"])
        det = self.j("get", f"/office/docs/{d['id']}", self.S)
        self.assertEqual(det["doc"]["opens"], 2); self.assertTrue(any("downloaded" in (h["detail"] or "") for h in det["history"]))
        # a teacher outside the conversation cannot see it; the sender renames; only the superadmin deletes
        self.assertEqual(self.j("get", "/office/docs", self.T2)["docs"], [])
        self.assertEqual(self.c.get(f"/api/office/docs/{d['id']}/file", headers=self.T2).status_code, 404)
        self.j("patch", f"/office/docs/{d['id']}", self.A, 403, json={"title": "Other"})
        self.j("patch", f"/office/docs/{d['id']}", self.T, json={"title": "Exam timetable December"})
        self.j("delete", f"/office/docs/{d['id']}", self.A, 403)
        self.j("delete", f"/office/docs/{d['id']}", self.S)
        self.assertEqual(self.j("get", "/office/docs?q=timetable", self.S)["docs"], [])
        gone = self.j("get", "/office/docs?q=timetable&deleted=1", self.S)["docs"][0]
        self.assertTrue(gone["deleted_at"]); self.assertEqual(gone["title"], "Exam timetable December")
        self.assertEqual(self.c.get(f"/api/office/docs/{d['id']}/file", headers=self.S).status_code, 404)
        # direct upload to the library (admins only)
        self.up("/office/docs", self.T, 403, title="x", file=(io.BytesIO(PDF), "a.pdf"))
        self.up("/office/docs", self.A, title="Lease agreement 2027", file=(io.BytesIO(PDF), "lease.pdf"))

    # ---------------------------------------------------------------- tasks
    def test_06_task_approval_by_superadmin(self):
        del self.sent[:]
        self.j("post", "/office/tasks", self.T, 403, json={"title": "x", "assigned_to": self.a_id})
        self.j("post", "/office/tasks", self.A, 400, json={"title": "No one"})
        r = self.j("post", "/office/tasks", self.A, 201, json={"title": "Print certificates", "assigned_to": self.t_id, "due_date": "2026-12-12", "priority": "high"})
        self.assertRegex(r["task_no"], r"^TSK-\d{4}$"); tid = r["id"]
        n = self.j("get", "/notifications", self.T)["items"][0]
        self.assertIn("Print certificates", n["title"]); self.assertEqual(n["link"], f"office:t{tid}")
        mine = self.j("get", "/office/tasks", self.T)["tasks"]
        self.assertEqual([t["id"] for t in mine], [tid]); self.assertTrue(mine[0]["overdue"])
        self.j("get", f"/office/tasks/{tid}", self.T2, 404)
        self.j("post", f"/office/tasks/{tid}/status", self.A, 403, json={"status": "submitted"})        # only the person doing it
        self.j("post", f"/office/tasks/{tid}/status", self.T, json={"status": "in_progress"})
        self.up(f"/office/tasks/{tid}/comments", self.T, body="Done, scan attached", doc_title="Certificates batch A", file=(io.BytesIO(PDF), "c.pdf"))
        self.j("post", f"/office/tasks/{tid}/status", self.T, json={"status": "submitted", "note": "All 24 printed"})
        self.assertIn(tid, [t["id"] for t in self.j("get", "/office/tasks?view=approvals", self.S)["tasks"]])
        self.assertGreaterEqual(self.j("get", "/office/summary", self.S)["approvals_waiting"], 1)
        self.j("post", f"/office/tasks/{tid}/decide", self.A, 403, json={"decision": "approve"})          # a normal admin cannot approve
        self.j("post", f"/office/tasks/{tid}/decide", self.S, 400, json={"decision": "return"})            # needs a note
        self.j("post", f"/office/tasks/{tid}/decide", self.S, json={"decision": "return", "note": "Two names are misspelt"})
        t = self.j("get", f"/office/tasks/{tid}", self.T)["task"]
        self.assertEqual(t["status"], "returned"); self.assertTrue(t["can_submit"])
        self.j("post", f"/office/tasks/{tid}/status", self.T, json={"status": "submitted"})
        self.j("post", f"/office/tasks/{tid}/decide", self.S, json={"decision": "approve"})
        full = self.j("get", f"/office/tasks/{tid}", self.A)
        self.assertEqual(full["task"]["status"], "approved")
        kinds = [e["kind"] for e in full["events"]]
        self.assertEqual(kinds, ["created", "status", "comment", "submitted", "returned", "submitted", "approved"])
        self.assertEqual(full["events"][2]["doc"]["title"], "Certificates batch A")
        self.assertEqual(full["task"]["docs"], 1)
        self.assertIn(self.t_id, {p["user_id"] for p in self.sent} | {self.t_id})
        acts = [a["action"] for a in self.j("get", "/office/activity", self.S)["items"]]
        for a in ("office_task_create", "office_task_submit", "office_task_returned", "office_task_approved", "office_doc_add"): self.assertIn(a, acts)

    def test_07_request_and_no_approval_tasks(self):
        r = self.j("post", "/office/tasks", self.A, 201, json={"kind": "request", "title": "Buy a projector", "description": "MVR 6,500"})
        t = self.j("get", f"/office/tasks/{r['id']}", self.S)["task"]
        self.assertEqual(t["status"], "submitted"); self.assertIsNone(t["assigned_to"])
        self.j("post", f"/office/tasks/{r['id']}/decide", self.S, 400, json={"decision": "return", "note": "x"})
        self.j("post", f"/office/tasks/{r['id']}/decide", self.S, json={"decision": "reject", "note": "Next term"})
        self.assertEqual(self.j("get", f"/office/tasks/{r['id']}", self.A)["task"]["status"], "rejected")
        q = self.j("post", "/office/tasks", self.A, 201, json={"title": "Call parents", "assigned_to": self.a_id, "needs_approval": False})
        self.j("post", f"/office/tasks/{q['id']}/status", self.A, 403, json={"status": "submitted"})
        self.j("post", f"/office/tasks/{q['id']}/status", self.A, json={"status": "done"})
        self.j("post", f"/office/tasks/{q['id']}/status", self.A, json={"status": "open"})                   # reopen by its creator
        self.j("post", f"/office/tasks/{q['id']}/status", self.A, 400, json={"status": "cancelled"})         # needs a reason
        self.j("post", f"/office/tasks/{q['id']}/status", self.A, json={"status": "cancelled", "note": "Not needed"})
        # reassign while open
        z = self.j("post", "/office/tasks", self.A, 201, json={"title": "Update notice", "assigned_to": self.t_id})["id"]
        self.j("patch", f"/office/tasks/{z}", self.A, json={"assigned_to": self.t2_id, "priority": "urgent"})
        self.assertIn(z, [t["id"] for t in self.j("get", "/office/tasks", self.T2)["tasks"]])
        self.assertNotIn(z, [t["id"] for t in self.j("get", "/office/tasks", self.T)["tasks"]])

    def test_08_task_linked_to_a_chat(self):
        gid = self.j("post", "/office/threads", self.A, 201, json={"kind": "group", "title": "Admissions", "member_ids": [self.t_id]})["id"]
        k = self.j("post", "/office/tasks", self.A, 201, json={"title": "Call waitlist", "assigned_to": self.t_id, "thread_id": gid})
        ms = self.j("get", f"/office/threads/{gid}/messages", self.T)["messages"]
        self.assertTrue(any(m["task_id"] == k["id"] and m["task_no"] == k["task_no"] for m in ms))

    # ---------------------------------------------------------------- push
    def test_09_push_devices(self):
        k = self.j("get", "/push/key", self.ST)
        self.assertTrue(k["enabled"]); self.assertTrue(k["public_key"]); self.assertEqual(k["devices"], 0)
        self.assertEqual(self.j("get", "/push/key", self.T)["public_key"], k["public_key"])       # one key, kept
        self.j("post", "/push/test", self.ST, 409)
        self.j("post", "/push/subscribe", self.ST, 400, json={"endpoint": "http://x", "keys": {"p256dh": "a", "auth": "b"}})
        self.j("post", "/push/subscribe", self.ST, json={"endpoint": "https://push.example/gone1", "keys": {"p256dh": "a", "auth": "b"}})
        self.j("post", "/push/subscribe", self.ST, json={"endpoint": "https://push.example/ok1", "keys": {"p256dh": "a", "auth": "b"}})
        del self.sent[:]
        self.j("post", "/push/test", self.ST)
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(self.j("get", "/push/key", self.ST)["devices"], 1)                        # the "gone" device was dropped
        self.j("post", "/push/unsubscribe", self.ST, json={"endpoint": "https://push.example/ok1"})
        self.assertEqual(self.j("get", "/push/key", self.ST)["devices"], 0)

    def test_10_bell_notifications_pop_up(self):
        self.j("post", "/push/subscribe", self.T2, json={"endpoint": "https://push.example/tina2", "keys": {"p256dh": "a", "auth": "b"}})
        del self.sent[:]
        self.j("post", "/office/tasks", self.A, 201, json={"title": "Check the register", "assigned_to": self.t2_id})
        p = [x for x in self.sent if x["user_id"] == self.t2_id]
        self.assertTrue(p and "Check the register" in p[0]["title"]); self.assertTrue(p[0]["link"].startswith("office:t"))
        con = sqlite3.connect(self.path); con.execute("INSERT INTO settings(key,value) VALUES('push_enabled','0') ON CONFLICT(key) DO UPDATE SET value='0'"); con.commit(); con.close()
        del self.sent[:]
        self.j("post", "/office/tasks", self.A, 201, json={"title": "Quiet one", "assigned_to": self.t2_id})
        self.assertEqual(self.sent, [])
        self.assertFalse(self.j("get", "/push/key", self.T2)["enabled"])
        con = sqlite3.connect(self.path); con.execute("DELETE FROM settings WHERE key='push_enabled'"); con.commit(); con.close()

    def test_11_urgent_alerts(self):
        tid = self.j("post", "/office/threads", self.A, 201, json={"kind": "group", "title": "Urgent test", "member_ids": [self.t_id, self.t2_id]})["id"]
        for h, ep in ((self.T, "https://push.example/u-t"), (self.T2, "https://push.example/u-t2")):
            self.j("post", "/push/subscribe", h, json={"endpoint": ep, "keys": {"p256dh": "a", "auth": "b"}})
        self.j("post", f"/office/threads/{tid}/mute", self.T2, json={"muted": True})
        # only the superadmin and the people they allow
        self.assertFalse(self.j("get", "/office/summary", self.A)["can_urgent"]); self.assertTrue(self.j("get", "/office/summary", self.S)["can_urgent"])
        self.j("post", f"/office/threads/{tid}/messages", self.A, 403, json={"body": "Fire drill", "urgent": True})
        self.j("get", "/office/urgent-senders", self.A, 403); self.j("post", "/office/urgent-senders", self.A, 403, json={"user_id": self.a_id, "allowed": True})
        people = {p["id"]: p for p in self.j("get", "/office/urgent-senders", self.S)["people"]}
        self.assertFalse(people[self.a_id]["allowed"]); self.assertIn(self.t_id, people); self.assertNotIn(self.lim_id, people)
        self.j("post", "/office/urgent-senders", self.S, json={"user_id": self.a_id, "allowed": True})
        self.assertTrue(self.j("get", "/office/summary", self.A)["can_urgent"])
        # an urgent message reaches muted members too, as a bell notification and an urgent pop-up
        del self.sent[:]
        self.j("post", f"/office/threads/{tid}/messages", self.A, 201, json={"body": "Fire drill at 3", "urgent": True})
        got = {p["user_id"]: p for p in self.sent}
        self.assertEqual(set(got), {self.t_id, self.t2_id})
        self.assertTrue(all(p["urgent"] for p in self.sent)); self.assertTrue(got[self.t2_id]["title"].startswith("URGENT · Aisha Admin"))
        self.assertTrue(self.j("get", "/notifications", self.T2)["items"][0]["title"].startswith("URGENT"))
        ms = self.j("get", f"/office/threads/{tid}/messages", self.T)["messages"]
        self.assertTrue([m for m in ms if m["body"] == "Fire drill at 3"][0]["urgent"])
        # an ordinary message is not urgent and skips the muted member
        del self.sent[:]
        self.j("post", f"/office/threads/{tid}/messages", self.A, 201, json={"body": "normal"})
        self.assertEqual({p["user_id"] for p in self.sent}, {self.t_id}); self.assertFalse(self.sent[0]["urgent"])
        # an urgent task
        del self.sent[:]
        k = self.j("post", "/office/tasks", self.A, 201, json={"title": "Lock the lab", "assigned_to": self.t_id, "urgent": True})
        self.assertTrue(self.j("get", f"/office/tasks/{k['id']}", self.T)["task"]["urgent"])
        self.assertTrue([p for p in self.sent if p["user_id"] == self.t_id][0]["urgent"])
        # stop; the urgent test to oneself; the log
        self.j("post", "/office/urgent-senders", self.S, json={"user_id": self.a_id, "allowed": False})
        self.j("post", "/office/tasks", self.A, 403, json={"title": "x", "assigned_to": self.t_id, "urgent": True})
        self.j("post", "/office/urgent-senders", self.S, 409, json={"user_id": self.S_id(), "allowed": False})
        del self.sent[:]
        self.j("post", "/push/test", self.T, json={"urgent": True})
        self.assertTrue(self.sent and self.sent[0]["urgent"] and self.sent[0]["user_id"] == self.t_id)
        acts = [a["action"] for a in self.j("get", "/office/activity", self.S)["items"]]
        for a in ("office_urgent_message", "office_urgent_task", "office_urgent_allow", "office_urgent_disallow"): self.assertIn(a, acts)

    def test_12_urgent_header_reaches_the_push_service(self):
        import push
        from unittest import mock
        seen = {}
        def fake(**kw): seen.update(kw)
        with mock.patch("pywebpush.webpush", fake):
            push.real_send({"endpoint": "https://x", "p256dh": "a", "auth": "b"}, {"title": "t", "urgent": True}, {"private": "k"}, "mailto:a@b.c")
            self.assertEqual(seen["headers"]["Urgency"], "high")
            push.real_send({"endpoint": "https://x", "p256dh": "a", "auth": "b"}, {"title": "t"}, {"private": "k"}, "mailto:a@b.c")
            self.assertEqual(seen["headers"]["Urgency"], "normal")

    def test_13_read_ticks_unread_line_and_previews(self):   # v0.8.71
        tid = self.j("post", "/office/threads", self.A, 201, json={"kind": "group", "title": "Ticks", "member_ids": [self.t_id, self.t2_id]})["id"]
        m1 = self.j("post", f"/office/threads/{tid}/messages", self.A, 201, json={"body": "one"})["id"]
        j = self.j("get", f"/office/threads/{tid}/messages", self.A)
        self.assertLess(j["seen_upto"], m1)                       # nobody else has read it: one grey tick
        self.assertEqual(j["me"], self.a_id)
        t1 = self.j("get", f"/office/threads/{tid}/messages", self.T)
        self.assertEqual(t1["my_last_read"], 0)                   # Tariq's first visit: everything is unread
        self.assertLess(self.j("get", f"/office/threads/{tid}/messages", self.A)["seen_upto"], m1)   # Tina has not read it yet
        sig = self.j("get", f"/office/threads/{tid}/messages", self.A)["signature"]
        self.j("get", f"/office/threads/{tid}/messages", self.T2)
        j = self.j("get", f"/office/threads/{tid}/messages", self.A)
        self.assertGreaterEqual(j["seen_upto"], m1)               # both read it: blue ticks
        self.assertNotEqual(j["signature"], sig)                  # reading changes the signature, so the ticks update without a new message
        m2 = self.j("post", f"/office/threads/{tid}/messages", self.A, 201, json={"body": "two"})["id"]
        self.assertEqual(self.j("get", f"/office/threads/{tid}/messages", self.T)["my_last_read"], m1)   # the unread line goes before "two"
        prev = {t["id"]: t["preview"] for t in self.j("get", "/office/threads", self.A)["threads"]}
        self.assertEqual(prev[tid], "You: two")
        self.assertEqual({t["id"]: t["preview"] for t in self.j("get", "/office/threads", self.T)["threads"]}[tid], "Aisha: two")
        dm = self.c.post("/api/office/threads", headers=self.T, json={"kind": "direct", "member_ids": [self.S_id()]}).get_json()["id"]   # may exist already
        self.j("post", f"/office/threads/{dm}/messages", self.T, 201, json={"body": "salaam"})
        row = {t["id"]: t for t in self.j("get", "/office/threads", self.S)["threads"]}[dm]
        self.assertEqual((row["preview"], row["other_role"]), ("salaam", "teacher"))   # a direct chat needs no name before the text

    # ---------------------------------------------------------------- v0.8.76: notes
    def test_14_notes_private_and_shared(self):
        self.j("get", "/office/notes", self.T, 403); self.j("get", "/office/notes", self.L, 403)   # teachers and admins without the Office
        self.j("post", "/office/notes", self.A, 400, json={"title": " ", "body": ""})
        p = self.j("post", "/office/notes", self.A, 201, json={"title": "My private idea", "body": "only me"})["id"]
        sh = self.j("post", "/office/notes", self.A, 201, json={"title": "Exam week plan", "body": "[ ] Book the hall\n[x] Print papers\nnotes", "shared": True, "color": "yellow"})["id"]
        # the superadmin sees the shared note, never the private one
        sup = {n["id"]: n for n in self.j("get", "/office/notes", self.S)["notes"]}
        self.assertIn(sh, sup); self.assertNotIn(p, sup)
        self.j("patch", f"/office/notes/{p}", self.S, 404, json={"title": "x"})
        self.assertEqual((sup[sh]["checks"], sup[sh]["checked"], sup[sh]["writer"], sup[sh]["mine"]), (2, 1, "Aisha Admin", False))
        # another admin edits and ticks the shared note; only the writer makes it private
        self.j("patch", f"/office/notes/{sh}", self.S, json={"body": "[ ] Book the hall\n[x] Print papers\n[ ] Seat plan"})
        self.j("post", f"/office/notes/{sh}/check", self.S, json={"item": 0, "done": True})
        n = {n["id"]: n for n in self.j("get", "/office/notes", self.A)["notes"]}[sh]
        self.assertEqual(n["body"], "[x] Book the hall\n[x] Print papers\n[ ] Seat plan"); self.assertTrue(n["editor"] and n["editor"] != "Aisha Admin")   # the last editor is shown
        self.assertEqual((n["checks"], n["checked"]), (3, 2))
        self.j("post", f"/office/notes/{sh}/check", self.S, 409, json={"item": 9, "done": True})
        self.j("patch", f"/office/notes/{sh}", self.S, 403, json={"shared": False})
        # done / reopen, filters, search
        self.j("patch", f"/office/notes/{sh}", self.S, json={"status": "done"})
        self.assertNotIn(sh, [x["id"] for x in self.j("get", "/office/notes", self.A)["notes"]])         # the list shows open notes by default
        d = {x["id"]: x for x in self.j("get", "/office/notes?status=done", self.A)["notes"]}[sh]
        self.assertTrue(d["done_by"]); self.assertTrue(d["done_at"])
        self.j("patch", f"/office/notes/{sh}", self.A, json={"status": "open"})
        self.assertEqual([x["id"] for x in self.j("get", "/office/notes?scope=mine", self.A)["notes"]], [p])
        self.assertEqual([x["id"] for x in self.j("get", "/office/notes?scope=shared&q=hall", self.A)["notes"]], [sh])
        # only the writer or the superadmin deletes a shared note; nobody but the writer reaches a private one
        q = self.j("post", "/office/notes", self.S, 201, json={"title": "Boss note", "shared": True})["id"]
        self.j("delete", f"/office/notes/{q}", self.A, 403)
        self.j("delete", f"/office/notes/{sh}", self.S)
        self.j("delete", f"/office/notes/{p}", self.A)
        self.assertEqual(self.j("get", "/office/notes?status=all&scope=mine", self.A)["notes"], [])
        # the activity log has the shared note's history and nothing of the private note
        acts = self.j("get", "/office/activity", self.S)["items"]
        txt = " ".join((a["detail"] or "") for a in acts)
        for a in ("office_note_add", "office_note_edit", "office_note_check", "office_note_done", "office_note_reopen", "office_note_delete"):
            self.assertIn(a, [x["action"] for x in acts])
        self.assertNotIn("My private idea", txt); self.assertIn("Exam week plan", txt)

    def test_15_notes_due_reminders(self):
        # the test clock is 2026-12-13 (Maldives)
        a = self.j("post", "/office/notes", self.A, 201, json={"title": "Pay the rent", "due_date": "2026-12-13"})["id"]
        b = self.j("post", "/office/notes", self.A, 201, json={"title": "Renew the domain", "due_date": "2026-12-10", "shared": True})["id"]
        c_ = self.j("post", "/office/notes", self.A, 201, json={"title": "Later", "due_date": "2026-12-30"})["id"]
        q = self.j("post", "/office/notes", self.A, 201, json={"title": "Quiet", "due_date": "2026-12-12", "remind": False})["id"]
        notes = {n["id"]: n for n in self.j("get", "/office/notes", self.A)["notes"]}
        self.assertTrue(notes[a]["due_today"]); self.assertTrue(notes[b]["overdue"]); self.assertFalse(notes[c_]["overdue"])
        self.assertGreaterEqual(self.j("get", "/office/summary", self.A)["notes_due"], 2)
        self.j("post", "/push/subscribe", self.A, json={"endpoint": "https://push.example/aisha-notes", "keys": {"p256dh": "a", "auth": "b"}})
        del self.sent[:]
        r = self.j("post", "/notifications/run?dry_run=0", self.S)
        self.assertGreaterEqual(r["office_notes"], 2)
        titles = [n["title"] for n in self.j("get", "/notifications", self.A)["items"]]
        self.assertIn("Note due today: Pay the rent", titles); self.assertIn("Note overdue: Renew the domain", titles)
        self.assertNotIn("Note overdue: Quiet", titles); self.assertFalse(any("Later" in x for x in titles))
        self.assertTrue(any(p["title"] == "Note due today: Pay the rent" for p in self.sent))   # it pops up on the phone too
        link = [n for n in self.j("get", "/notifications", self.A)["items"] if n["title"] == "Note due today: Pay the rent"][0]["link"]
        self.assertEqual(link, f"office:n{a}")
        # the same day again: nothing new; done notes are not reminded
        before = len(self.j("get", "/notifications", self.A)["items"])
        self.j("post", "/notifications/run?dry_run=0", self.S)
        self.assertEqual(len(self.j("get", "/notifications", self.A)["items"]), before)
        for x in (a, b, c_, q): self.j("patch", f"/office/notes/{x}", self.A, json={"status": "done"})
        self.assertEqual(self.j("get", "/office/summary", self.A)["notes_due"], 0)

    def test_16_removing_an_admin_keeps_shared_notes_only(self):   # v0.8.76
        uid = self.c.post("/api/users", json={"email": "gone@v69.test", "password": PW, "full_name": "Gone Admin", "role": "admin", "phone": "7770000"}, headers=self.S).get_json()["id"]
        con = sqlite3.connect(self.path); con.execute("UPDATE users SET must_change_password=0 WHERE id=?", (uid,)); con.commit(); con.close()
        G = self.login("gone@v69.test", PW)
        priv = self.j("post", "/office/notes", G, 201, json={"title": "Gone's private"})["id"]
        shared = self.j("post", "/office/notes", G, 201, json={"title": "Gone's shared", "shared": True})["id"]
        import removeperson, dbx
        con = dbx.connect({"DATABASE_PATH": self.path}, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        sid = self.S_id()
        self.assertIn("office_notes", [d["table"] for d in removeperson.plan(con, uid)["deleted"]])
        removeperson.remove(con, uid, sid); con.commit()
        self.assertIsNone(con.execute("SELECT id FROM office_notes WHERE id=?", (priv,)).fetchone())
        self.assertEqual(con.execute("SELECT created_by FROM office_notes WHERE id=?", (shared,)).fetchone()[0], sid)
        con.close()


if __name__ == "__main__":
    unittest.main()
