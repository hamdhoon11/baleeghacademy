"""v0.8.87: Meeting room (meetings.py)."""
import datetime as dt, os, sqlite3, sys, tempfile, unittest
import jwt
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import tests.test_v0885 as T85   # not "from": its tests would run again here
C1, C2, C3 = "clientaaa1", "clientbbb2", "clientccc3"
LK = {"LIVEKIT_URL": "wss://x.livekit.cloud", "LIVEKIT_API_KEY": "APIkey", "LIVEKIT_API_SECRET": "s" * 40}


class V0887(unittest.TestCase):
    setUp = T85.V0885.setUp; at = T85.V0885.at; tok = T85.V0885.tok; call = T85.V0885.call; ok = T85.V0885.ok; no = T85.V0885.no; mk = T85.V0885.mk

    def new(self, h=None, **k):
        self.m = self.ok("post", "/api/meetings", {"title": "Orientation", "audience": "batch", "batch_id": self.b1, "date": "2027-03-10", "time": "14:00", "duration_min": 60, **k}, h)["id"]; self.u = f"/api/meetings/{self.m}"; return self.m
    def enter(self, h, cl): return self.ok("post", self.u + "/enter", {"client": cl}, h)
    def beat(self, h, cl, **k): return self.ok("post", self.u + "/beat", {"client": cl, **k}, h)
    def ids(self, h): return [x["id"] for x in self.ok("get", "/api/meetings", h=h)["meetings"]]
    def notes(self, h): return [x["title"] for x in self.ok("get", "/api/notifications", h=h)["items"] if x["kind"] == "meeting"]

    def test_01_setting_up_and_who_sees_it(self):
        base = {"title": "M", "audience": "batch", "batch_id": self.b1, "date": "2027-03-10", "time": "14:00"}
        for bad, word in (({"title": " "}, "title"), ({"audience": "x"}, "who"), ({"batch_id": None}, "batch"), ({"batch_id": 99}, "Batch"), ({"time": "x"}, "date"), ({"date": "2027-03-01"}, "past"), ({"duration_min": 1}, "between"), ({"present": "x"}, "present"), ({"host_ids": [self.s1]}, "staff")):
            self.assertIn(word, self.no(400, "post", "/api/meetings", {**base, **bad}))
        self.assertEqual(self.ids(None), [])
        a = self.new(host_ids=[self.i1])
        self.assertEqual([self.ids(h) for h in (self.A, self.T, self.S1, self.I)], [[a]] * 4); self.assertEqual([self.ids(h) for h in (self.T2, self.S3, self.I2)], [[]] * 3)
        for h in (self.T2, self.S3, self.I2): self.no(404, "post", self.u + "/enter", {"client": C1}, h); self.no(404, "get", self.u, h=h); self.no(404, "post", self.u + "/end", h=h)
        self.assertEqual(self.notes(self.S1), ["Meeting: Orientation"]); self.assertEqual(self.notes(self.I), ["Meeting: Orientation"]); self.assertEqual(self.notes(self.S3), [])
        self.assertEqual(self.ok("get", "/api/notifications", h=self.S1)["items"][0]["link"], f"meeting_room:{a}")
        # a teacher: the staff or their own batch; students and invigilators cannot set one up
        self.no(400, "post", "/api/meetings", {**base, "batch_id": self.b2}, self.T); self.no(400, "post", "/api/meetings", {**base, "audience": "everyone"}, self.T)
        for h in (self.S1, self.I): self.no(403, "post", "/api/meetings", base, h)
        b = self.new(self.T, audience="staff"); self.assertIn(b, self.ids(self.T2)); self.assertIn(b, self.ids(self.I2)); self.assertNotIn(b, self.ids(self.S1))
        self.no(404, "patch", self.u, {"title": "x"}, self.T2); self.no(404, "delete", self.u, {}, self.T2); self.ok("patch", self.u, {"title": "Staff"}, self.T)
        self.new(audience="students"); self.assertIn(self.m, self.ids(self.S3)); self.assertNotIn(self.m, self.ids(self.T))
        self.new(audience="everyone"); self.assertIn(self.m, self.ids(self.S3)); self.assertIn(self.m, self.ids(self.I2))
        self.assertEqual([b["id"] for b in self.ok("get", "/api/meetings/options", h=self.T)["batches"]], [self.b1])
        self.ok("patch", f"/api/users/{self.t1}", {"permissions": ["classroom"]}); self.no(403, "post", "/api/meetings", base, self.T); self.assertIn("meeting_room", self.ok("get", "/api/auth/me", h=self.T)["user"]["tabs"])

    def test_02_times_start_and_change(self):
        self.new(); self.at(13, 30)
        self.assertIn("opens at", self.no(409, "post", self.u + "/enter", {"client": C1}, self.S1)); self.no(400, "post", self.u + "/enter", {"client": "x"}, self.A)
        self.enter(self.A, C1); self.assertEqual(self.notes(self.S1)[0], "Meeting now: Orientation")   # a host is in: the room is open, and people are told once
        self.enter(self.S1, C2); self.enter(self.A, C3); self.assertEqual(self.notes(self.S2).count("Meeting now: Orientation"), 1)
        self.no(409, "delete", self.u)
        self.at(16, 59); self.beat(self.A, C3); self.at(17, 0); self.assertEqual(self.beat(self.A, C3)["state"], "ended"); self.no(409, "post", self.u + "/enter", {"client": C1}); self.no(409, "patch", self.u, {"duration_min": 90})
        self.at(18, 0); self.new(date="2027-03-11"); self.ok("patch", self.u, {"time": "15:00"}); self.assertEqual(self.notes(self.S1)[0], "New time: Orientation")
        self.ok("delete", self.u); self.assertEqual(self.notes(self.S1)[0], "Cancelled: Orientation"); self.assertNotIn(self.m, self.ids(self.S1))
        self.new(now=True); self.assertEqual(self.notes(self.S1)[0], "Meeting now: Orientation"); n = len(self.notes(self.S1)); self.enter(self.A, C1); self.assertEqual(len(self.notes(self.S1)), n); self.enter(self.S1, C2)
        self.ok("patch", self.u, {**{k: self.ok("get", self.u)[k] for k in ("date", "time")}, "title": "Now"}); self.assertEqual(len(self.notes(self.S1)), n)   # nothing about the time changed

    def test_03_in_the_room(self):
        self.new(); self.at(14, 0)
        e = self.enter(self.A, C1); self.assertEqual((e["mode"], e["host"]), ("direct", True)); self.assertFalse(self.enter(self.S1, C2)["host"])
        j = self.beat(self.S1, C2, mic=True, cam=True, hand=True)
        self.assertEqual([(p["name"], p["host"], p["mic"], p["cam"], p["hand"]) for p in j["people"]], [("Admin", True, False, False, False), ("Aisha", False, True, True, True)])
        self.assertTrue(self.beat(self.S1, C2, mic=True)["hand"])   # stays up until lowered
        # messages
        self.no(400, "post", self.u + "/messages", {"client": C2, "body": " "}, self.S1); self.no(409, "post", self.u + "/messages", {"client": C3, "body": "x"}, self.S1)
        self.ok("post", self.u + "/messages", {"client": C2, "body": "Salaam"}, self.S1); m = self.beat(self.A, C1)["messages"]; self.assertEqual([(x["who"], x["body"]) for x in m], [("Aisha", "Salaam")]); self.assertEqual(self.beat(self.A, C1, after=m[0]["id"])["messages"], [])
        # connection notes: only between people inside, read once, never as someone else
        note = {"client": C1, "to": self.s1, "to_client": C2, "kind": "offer", "data": "sdp"}
        self.ok("post", self.u + "/signal", note); self.no(409, "post", self.u + "/signal", note, self.S2); self.no(400, "post", self.u + "/signal", {**note, "kind": "x"}); self.assertFalse(self.ok("post", self.u + "/signal", {**note, "to_client": C3})["ok"])
        s = self.beat(self.S1, C2)["signals"]; self.assertEqual([(x["kind"], x["data"], x["client"]) for x in s], [("offer", "sdp", C1)]); self.assertEqual(self.beat(self.S1, C2)["signals"], [])
        # another device takes the place; leaving; not heard from
        self.enter(self.S1, C3); self.assertEqual(self.beat(self.S1, C2)["state"], "moved"); self.ok("post", self.u + "/leave", {"client": C2}, self.S1); self.assertEqual(self.beat(self.S1, C3)["state"], "ok")
        self.ok("post", self.u + "/leave", {"client": C3}, self.S1); self.assertEqual(len(self.beat(self.A, C1)["people"]), 1); self.assertEqual(self.beat(self.S1, C3)["state"], "out")
        self.enter(self.S1, C3); self.at(14, 0, 15); self.beat(self.A, C1); self.at(14, 0, 30); self.assertEqual(len(self.beat(self.A, C1)["people"]), 1)

    def test_04_presenting_and_hosts(self):
        self.new(host_ids=[self.i1]); self.at(14, 0); self.enter(self.A, C1); self.enter(self.S1, C2); self.enter(self.I, C3)
        P = lambda h, cl, on=True: ("post", self.u + "/present", {"client": cl, "on": on}, h)
        self.no(403, *P(self.S1, C2)); self.ok(*P(self.I, C3)); self.assertEqual(self.beat(self.S1, C2)["presenter"], self.i1)
        self.ok(*P(self.A, C1)); self.assertNotEqual(self.beat(self.S1, C2)["presenter"], self.i1); self.ok(*P(self.I, C3, False)); self.assertIsNotNone(self.beat(self.S1, C2)["presenter"])   # stopping does not stop someone else
        self.no(403, "post", self.u + "/control", {"action": "present_rule", "value": "everyone"}, self.S1); self.ok("post", self.u + "/control", {"action": "present_rule", "value": "everyone"}, self.I)
        self.assertIn("presenting now", self.no(409, *P(self.S1, C2))); self.ok("post", self.u + "/control", {"action": "stop_present"}); self.ok(*P(self.S1, C2)); self.assertEqual(self.beat(self.A, C1)["presenter"], self.s1)
        # mute: the page is told once
        self.beat(self.S1, C2, mic=True); self.ok("post", self.u + "/control", {"action": "mute_all"}); j = self.beat(self.S1, C2, mic=True); self.assertTrue(j["mute"]); self.assertFalse(next(p for p in j["people"] if p["id"] == self.s1)["mic"]); self.assertFalse(self.beat(self.S1, C2, mic=False)["mute"])
        self.beat(self.S1, C2, hand=True); self.ok("post", self.u + "/control", {"action": "lower", "user_id": self.s1}); self.assertFalse(self.beat(self.S1, C2)["hand"])
        # remove and let back in; a host cannot be removed
        self.no(409, "post", self.u + "/control", {"action": "remove", "user_id": self.i1}); self.no(404, "post", self.u + "/control", {"action": "remove", "user_id": self.s2}); self.no(400, "post", self.u + "/control", {"action": "x"})
        self.ok("post", self.u + "/control", {"action": "remove", "user_id": self.s1}); self.assertEqual(self.beat(self.S1, C2)["state"], "removed"); self.no(403, "post", self.u + "/enter", {"client": C2}, self.S1)
        j = self.beat(self.A, C1); self.assertEqual([x["id"] for x in j["removed"]], [self.s1]); self.assertIsNone(j["presenter"]); self.ok("post", self.u + "/control", {"action": "allow", "user_id": self.s1}); self.enter(self.S1, C2)
        # attendance, for hosts only
        self.at(14, 0, 10); self.beat(self.S1, C2); self.no(403, "get", self.u, h=self.S1); x = self.ok("get", self.u, h=self.I); self.assertEqual({p["full_name"]: p["seconds"] for p in x["came"]}["Aisha"], 10); self.assertEqual([p["full_name"] for p in x["missing"]], ["Binta"])
        self.no(403, "post", self.u + "/end", h=self.S1); self.ok("post", self.u + "/end", h=self.I); self.assertEqual(self.beat(self.S1, C2)["state"], "ended"); self.no(409, "post", self.u + "/enter", {"client": C1})

    def test_05_direct_is_limited_livekit_is_not(self):
        self.new(audience="everyone"); self.at(14, 0); self.enter(self.A, C1)
        hs = [self.mk("student", f"Stu {i}")[1] for i in range(8)]
        for h in hs[:7]: self.enter(h, C2)
        self.assertIn("full", self.no(409, "post", self.u + "/enter", {"client": C2}, hs[7]))
        self.app.config.update(LK); self.assertEqual(self.no(409, "post", self.u + "/enter", {"client": C2}, hs[7])[:12], "This meeting")   # the people inside are connected the other way
        self.at(14, 1); sent = []; self.app.extensions["livekit_send"] = lambda *a: sent.append(a)
        e = self.enter(self.A, C1); self.assertEqual((e["mode"], e["url"]), ("livekit", LK["LIVEKIT_URL"])); self.assertNotIn("ice", e)
        t = jwt.decode(e["token"], LK["LIVEKIT_API_SECRET"], algorithms=["HS256"]); self.assertEqual((t["iss"], t["sub"].split("-")[1], t["name"]), ("APIkey", C1, "Admin")); self.assertEqual((t["video"]["room"], t["video"]["roomJoin"]), (f"baleegh-meeting-{self.m}", True)); self.assertNotIn("roomAdmin", t["video"])
        self.assertLess(t["exp"] - dt.datetime.now().timestamp(), 601)
        for h in hs: self.enter(h, C2)
        uid = self.ok("get", "/api/auth/me", h=hs[0])["user"]["id"]
        self.ok("post", self.u + "/control", {"action": "remove", "user_id": uid}); self.ok("post", self.u + "/end")
        self.assertEqual([(a[0], a[2]) for a in sent], [("https://x.livekit.cloud/twirp/livekit.RoomService/RemoveParticipant", {"room": f"baleegh-meeting-{self.m}", "identity": f"{uid}-{C2}"}), ("https://x.livekit.cloud/twirp/livekit.RoomService/DeleteRoom", {"room": f"baleegh-meeting-{self.m}"})])
        for h in (self.A, hs[1]): self.assertNotIn("s" * 40, self.c.get("/api/meetings", headers=h).get_data(as_text=True))
        self.assertTrue(self.ok("get", "/api/meetings")["big"])

    def test_06_removing_people_and_clearing(self):
        self.new(self.T, host_ids=[self.i1]); self.at(14, 0); self.enter(self.T, C1); self.enter(self.S1, C2); self.ok("post", self.u + "/messages", {"client": C2, "body": "hi"}, self.S1)
        import dbx, removeperson
        con = dbx.Conn(os.environ.get("TEST_PG_URL", ""), self.path, {"users"}); adm = con.execute("SELECT id FROM users WHERE role='admin'").fetchone()[0]
        for x in (self.s1, self.i1): removeperson.remove(con, x, adm)
        con.commit()
        self.assertEqual(con.execute("SELECT COUNT(*) FROM meeting_people WHERE user_id=?", (self.s1,)).fetchone()[0], 0); self.assertEqual(con.execute("SELECT user_id FROM meeting_messages").fetchone()[0], None); con.close()
        self.assertEqual(self.beat(self.T, C1)["messages"][0]["who"], None)
        self.ok("post", "/api/admin/reset-data", {}); 


if __name__ == "__main__": unittest.main()
