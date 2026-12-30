"""v0.8.92: after handing in, the invigilator checks the pages; only after her OK can the student press Finish."""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v0886 as V
CL, JPG = V.CL, V.JPG


class V0892(V.V0886):
    for _n in [n for n in dir(V.V0886) if n.startswith("test_")]: locals()[_n] = None
    del _n

    def act(self, a, h=None, code=200, sid=None, **k):
        r = self.call("post", f"{self.u}/students/{sid or self.s1}/action", {"action": a, **k}, h or self.I); self.assertEqual(r.status_code, code, r.get_data(as_text=True)); return r.get_json()
    def post(self, p, code=200, h=None):
        r = self.call("post", self.u + p, {"client": CL}, h or self.S1); self.assertEqual(r.status_code, code, r.get_data(as_text=True)); return r.get_json()
    def page(self, code=201): return self.up("/files", JPG, "p.jpg", self.S1, code, client=CL)
    def writing(self): self.ready(); self.enter(); self.beat(); self.at(15, 11); self.beat()

    def test_21_finish_only_after_the_ok(self):
        self.writing(); self.post("/finish", 409); self.act("pages_ok", code=409)   # nothing handed in yet
        f = self.page()["files"]; self.post("/hand-in"); self.post("/hand-in")   # twice is harmless
        b = self.beat(cam=False); self.assertEqual((b["status"], b["check"], len(b["files"])), ("in", "waiting", 1))
        self.assertIn("check your pages first", self.post("/finish", 409)["error"]); self.page(409); self.no(409, "delete", f"{self.u}/files/{f[0]['id']}?client={CL}", h=self.S1)
        self.assertEqual(self.c.get(f"{self.u}/files/{f[0]['id']}", headers=self.I).status_code, 200); self.no(404, "get", f"{self.u}/files/{f[0]['id']}", h=self.T)   # she opens the pages; the teacher still cannot
        m = self.ok("get", self.u + "/monitor", h=self.I); self.assertEqual([(s["check_state"], s["pages"]) for s in m["students"] if s["id"] == self.s1], [("waiting", 1)]); self.assertIn("handed_in", [e["kind"] for e in m["events"]])
        self.act("pages_ok", self.T, 403); self.act("pages_ok", self.I2, 404); self.act("pages_ok", self.S1, 403)
        self.act("pages_ok"); self.assertEqual(self.beat()["check"], "ok"); self.assertEqual(self.post("/finish")["status"], "finished")
        s = self.st(); self.assertEqual((s["state"], s["checked"], s["status"]), ("submitted", True, "finished")); self.move("send", self.I)

    def test_22_sent_back_and_handed_in_again(self):
        self.writing(); self.page(); self.at(15, 19); self.beat(); self.post("/hand-in"); self.act("pages_back", code=400); self.act("pages_back", reason="Page 2 is missing")
        b = self.beat(); self.assertEqual((b["check"], b["check_note"], b["phase"]), ("back", "Page 2 is missing", "handin")); self.assertGreaterEqual(b["closes_at"] - b["now"], 300)
        self.post("/finish", 409); self.act("pages_ok", code=409); self.page(); self.post("/hand-in"); self.assertIsNone(self.beat()["check_note"]); self.act("pages_ok"); self.post("/finish")
        self.assertEqual(len(self.st()["files"]), 2)

    def test_23_a_slow_check_shuts_nobody_out(self):
        self.writing(); self.page(); self.post("/hand-in"); self.at(15, 25)   # the hand-in time ended at 15:20
        b = self.beat(); self.assertEqual((b["status"], b["check"]), ("in", "waiting"))
        t = self.ok("get", "/api/final-tests", h=self.I)["tests"][0]; self.assertEqual((t["phase"], t["room"]), ("over", True))   # she can still open the room
        self.enter(client=CL); self.assertEqual(self.beat()["check"], "waiting")   # a reload changes nothing
        self.act("pages_back", reason="Not clear"); b = self.beat(); self.assertTrue(300 <= b["closes_at"] - b["now"] <= 360, b); self.page(); self.post("/hand-in"); self.act("pages_ok"); self.post("/finish")
        self.assertFalse(self.ok("get", "/api/final-tests", h=self.I)["tests"][0]["room"])

    def test_24_no_check_at_all_and_letting_back_in(self):
        self.writing(); self.page(); self.post("/hand-in"); self.at(15, 51); self.assertEqual(self.beat()["status"], "finished")
        s = self.st(); self.assertEqual((s["state"], s["checked"], s["handed_in_at"]), ("submitted", False, "2027-03-10 10:11:00"))   # counts from when it was handed in
        self.act("allow"); self.assertIsNone(self.app.extensions and next(x for x in self.ok("get", self.u + "/monitor", h=self.I)["students"] if x["id"] == self.s1)["check_state"])

    def test_25_a_test_without_pages_finishes_as_before(self):
        self.new(uploads=False); self.access(self.s1); self.at(14, 30); self.now = self.now.replace(hour=14, minute=5); self.enter(); self.beat()
        self.post("/hand-in", 409); self.assertEqual(self.post("/finish")["status"], "finished")


if __name__ == "__main__": unittest.main()
