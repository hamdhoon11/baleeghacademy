"""v0.8.86: final tests: question paper, reading time, handing in scans, and grading with two approvals (finalpapers.py)."""
import io, os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "tests"))
import test_v0885 as base
CL = base.CL
PDF, JPG = b"%PDF-1.4 " + b"x" * 300, b"\xff\xd8\xff\xe0" + b"y" * 300


class V0886(base.V0885):
    # only this file's tests; the setup and helpers are v0.8.85's
    for _n in [n for n in dir(base.V0885) if n.startswith("test_")]: locals()[_n] = None
    del _n

    def up(self, path, data=PDF, name="a.pdf", h=None, code=201, **form):
        r = self.c.post(self.u + path, data={"file": (io.BytesIO(data), name), **form}, headers=h or self.A, content_type="multipart/form-data")
        self.assertEqual(r.status_code, code, r.get_data(as_text=True)[:300]); return r.get_json()
    def st(self, sid=None): return next(s for s in self.ok("get", self.u + "/papers")["students"] if s["id"] == (sid or self.s1))
    def move(self, step, h=None, ids=None, code=200, note=None):
        r = self.call("post", self.u + "/papers/move", {"step": step, "student_ids": ids or [self.s1], "note": note}, h); self.assertEqual(r.status_code, code, r.get_data(as_text=True)); return r.get_json()
    def bell(self, h): return self.ok("get", "/api/notifications", h=h)["items"][0]
    def ready(self, **k): self.new(test_url="", **k); self.up("/paper"); self.access(self.s1, self.s2); self.at(14, 0)
    def handed_in(self):
        self.ready(); self.enter(); self.beat(); self.at(15, 11); self.beat(); self.up("/files", JPG, "p1.jpg", self.S1, client=CL); self.up("/files", PDF, "p2.pdf", self.S1, client=CL)
        self.ok("post", self.u + "/hand-in", {"client": CL}, self.S1); self.ok("post", f"{self.u}/students/{self.s1}/action", {"action": "pages_ok"}, self.I)   # v0.8.92
        self.assertEqual(self.ok("post", self.u + "/finish", {"client": CL}, self.S1)["status"], "finished"); self.at(15, 30)

    def test_11_reading_then_writing_then_hand_in(self):
        self.new(test_url=""); x = self.ok("get", self.u); self.assertEqual((x["reading_min"], x["handin_min"], x["uploads"], x["max_points"], x["has_paper"]), (0, 10, True, 100, False))   # no paper: no reading time
        self.up("/paper", b"PK\x03\x04", "a.docx", code=400); self.up("/paper", b"<html>", "a.pdf", code=400); self.up("/paper", h=self.T, code=403); self.up("/paper")
        x = self.ok("get", self.u); self.assertEqual((x["reading_min"], x["writes_at"] - x["starts_at"], x["ends_at"] - x["writes_at"], x["closes_at"] - x["ends_at"]), (10, 600, 3600, 600))
        self.access(self.s1); get = lambda h=self.S1, cl=CL: self.c.get(f"{self.u}/paper?client={cl}", headers=h).status_code
        self.at(13, 50); self.enter(); self.assertIsNone(self.beat()["paper"]); self.assertEqual(get(), 403); self.assertEqual(get(self.T), 403)
        self.at(14, 0); b = self.beat(cam=False); self.assertEqual((b["phase"], b["paper"]), ("reading", None)); self.assertEqual(get(), 403)   # the camera first
        b = self.beat(); self.assertTrue(b["paper"]); self.assertEqual((get(), get(cl="other0000"), get(self.S2), get(self.I), get(self.I2)), (200, 409, 404, 200, 404))
        self.up("/files", JPG, "p.jpg", self.S1, 409, client=CL); self.no(409, "post", self.u + "/stop-writing", {"client": CL}, self.S1)
        self.at(14, 10); self.assertEqual(self.beat()["phase"], "running"); self.no(409, "delete", self.u + "/paper"); self.up("/paper", JPG, "new.jpg")   # a wrong paper can be replaced
        self.assertNotEqual(self.beat()["paper"], b["paper"]); self.up("/files", JPG, "p.jpg", self.S1, 409, client=CL)
        self.at(15, 10); b = self.beat(cam=False, away=True); self.assertEqual((b["phase"], b["paper"], b["files"]), ("handin", None, [])); self.assertEqual(get(), 403)
        ev = [e["kind"] for e in self.ok("get", self.u + "/monitor", h=self.I)["events"]]; self.assertNotIn("left_page", ev); self.assertNotIn("cam_off", ev[-2:]); self.assertIn("paper_replaced", ev)   # scanning with the phone is not "leaving"
        f = self.up("/files", JPG, "Page 1.JPG", self.S1, client=CL)["files"]; self.up("/files", b"no", "x.jpg", self.S1, 400, client=CL); self.up("/files", JPG, "p.jpg", self.S2, 404, client=CL)
        f = self.up("/files", PDF, "p2.pdf", self.S1, client=CL)["files"]; self.assertEqual(len(f), 2)
        self.assertEqual(len(self.ok("delete", f"{self.u}/files/{f[1]['id']}?client={CL}", h=self.S1)["files"]), 1)
        self.at(15, 21); self.assertEqual(self.beat()["status"], "finished"); self.assertEqual((self.st()["state"], len(self.st()["files"])), ("submitted", 1))   # not pressed Hand in: the pages count all the same
        self.up("/files", JPG, "late.jpg", self.S1, 409, client=CL); self.assertEqual((get(self.T), get(self.T2)), (200, 404))

    def test_12_stopping_early_and_extra_time(self):
        self.ready(); self.enter(); self.at(14, 30); self.beat(); self.ok("post", self.u + "/stop-writing", {"client": CL}, self.S1)
        b = self.beat(); self.assertEqual((b["phase"], b["closes_at"] - b["now"], b["paper"]), ("handin", 600, None))
        self.ok("post", f"{self.u}/students/{self.s1}/action", {"action": "add_time", "minutes": 5}, self.I); b = self.beat(); self.assertEqual((b["phase"], b["closes_at"] - b["now"]), ("handin", 900))
        self.at(14, 42); self.enter(client="again00001"); self.assertEqual(self.beat(client="again00001")["phase"], "handin")   # the phone reloaded the page after taking a photo
        m = next(s for s in self.ok("get", self.u + "/monitor", h=self.I)["students"] if s["id"] == self.s1); self.assertEqual((m["stage"], m["pages"]), ("handin", 0))

    def test_13_check_approve_grade_approve(self):
        self.handed_in(); f = self.st()["files"]; page = f"{self.u}/files/{f[0]['id']}"
        # with the invigilator: the teacher sees nothing yet
        t = self.ok("get", self.u + "/papers", h=self.T); self.assertEqual((t["students"], t["waiting"]), ([], 1)); self.no(404, "get", page, h=self.T); self.no(404, "get", page, h=self.S2); self.assertEqual(self.c.get(page, headers=self.S1).status_code, 200)
        self.move("send", self.T, code=403); self.move("approve", code=409); self.move("approve", self.I, code=403); self.no(404, "get", self.u + "/papers", h=self.I2); self.no(403, "get", self.u + "/papers", h=self.S1)
        self.assertEqual(self.move("send", self.I)["changed"], 1); self.assertIn("approve", self.bell(self.A)["title"]); self.assertEqual(self.ok("get", "/api/admin/todo")["items"][0]["key"], "todo_final_test")
        self.up("/files", JPG, "x.jpg", self.I, 409, student_id=self.s1); self.no(404, "get", page, h=self.T)
        # sent back to the invigilator, then approved for the teacher
        self.move("return", code=400); self.move("return", note="Page 2 is missing"); self.assertEqual(next(s for s in self.ok("get", self.u + "/papers", h=self.I)["students"] if s["id"] == self.s1)["note"], "Page 2 is missing")
        self.up("/files", JPG, "p3.jpg", self.I, student_id=self.s1); self.move("send", self.I); self.move("approve")
        n = self.bell(self.T); self.assertEqual(n["link"], f"classroom:{self.b1}:final"); self.assertEqual(self.c.get(page, headers=self.T).status_code, 200); self.no(404, "get", self.u + "/papers", h=self.T2)
        # the grade: a draft, then to the admin, and only after the approval in the gradebook
        g = f"{self.u}/papers/{self.s1}/grade"; self.move("submit", self.T, code=400); self.no(400, "post", g, {"grade": 101}, self.T); self.no(403, "post", g, {"grade": 80}, self.I); self.no(404, "post", g, {"grade": 80}, self.T2)
        self.ok("post", g, {"grade": 81.5, "feedback": "Good work"}, self.T); self.move("submit", self.T); self.no(409, "post", g, {"grade": 90}, self.T); self.move("publish", self.T, code=403)
        self.assertNotIn("grade", next(s for s in self.ok("get", self.u + "/papers", h=self.I)["students"] if s["id"] == self.s1))
        seen = lambda: [i for b in self.ok("get", "/api/my/grades", h=self.S1) for i in b["items"]]
        self.assertEqual(seen(), []); self.assertNotIn("81.5", self.c.get("/api/final-tests", headers=self.S1).get_data(as_text=True)); self.assertNotIn("81.5", self.c.get("/api/assignments", headers=self.S1).get_data(as_text=True))
        self.move("publish"); i = seen(); self.assertEqual([(x["title"], x["kind"], x["grade"], x["max_points"], x["feedback"], x["status"]) for x in i], [("Final", "test", 81.5, 100, "Good work", "graded")])
        self.assertEqual(self.ok("get", "/api/final-tests", h=self.S1)["tests"][0]["result"]["grade"], 81.5); self.assertIn("81.5 / 100", self.bell(self.S1)["body"])
        gb = {r["student_id"]: r["avg_pct"] for r in self.ok("get", f"/api/batches/{self.b1}/gradebook", h=self.T)}; self.assertEqual((gb[self.s1], gb[self.s2]), (81.5, None))
        # a student without an approved grade does not see the test there, and nobody goes around the approval
        self.assertEqual(self.ok("get", "/api/my/grades", h=self.S2)[0]["items"], []); self.assertEqual(self.ok("get", "/api/assignments", h=self.S2), [])
        a = i[0]["id"]
        for h in (self.T, self.A): self.no(409, "post", f"/api/assignments/{a}/grades", {"student_id": self.s2, "grade": 99}, h); self.no(409, "delete", f"/api/assignments/{a}", h=h); self.no(409, "patch", f"/api/assignments/{a}", {"title": "x"}, h)
        r = self.c.post(f"/api/assignments/{a}/submit", data={"text": "hi"}, headers=self.S2); self.assertEqual(r.status_code, 409)
        # a correction: the old grade stays until the new one is approved
        self.no(409, "patch", self.u, {"max_points": 50}); self.move("return_grades", note="Question 3 is worth 5 more"); self.assertEqual(seen()[0]["grade"], 81.5)
        self.ok("post", g, {"grade": 86.5}, self.T); self.assertEqual(seen()[0]["grade"], 81.5); self.move("submit", self.T); self.move("publish"); self.assertEqual([x["grade"] for x in seen()], [86.5])
        # deleting the test takes its pages, its paper and its grades with it
        db = self.app.extensions; self.ok("delete", self.u); self.assertEqual(seen(), []); self.assertEqual(self.ok("get", f"/api/batches/{self.b1}/gradebook")[0]["avg_pct"], None)

    def test_14_someone_who_could_not_upload_and_letting_back_in(self):
        self.ready(); self.enter(); self.beat(); self.at(15, 0); self.up("/files", JPG, "x.jpg", self.I, 409, student_id=self.s1)   # still writing
        self.at(15, 30); self.ok("get", "/api/final-tests"); self.up("/files", JPG, "viber.jpg", self.I, student_id=self.s1); self.up("/files", JPG, "viber2.jpg", self.I, student_id=self.s2)
        self.assertEqual([(s["full_name"], s["state"], [f["by_staff"] for f in s["files"]]) for s in self.ok("get", self.u + "/papers")["students"]], [("Aisha", "submitted", [True]), ("Binta", "submitted", [True])])
        self.assertEqual(self.move("send", self.I, [self.s1, self.s2])["changed"], 2); self.no(409, "post", f"{self.u}/students/{self.s1}/action", {"action": "allow"}, self.I)
        self.move("approve", ids=[self.s1, self.s2]); self.ok("post", f"{self.u}/papers/{self.s1}/grade", {"grade": 50}, self.T); self.move("submit", self.T, [self.s1, self.s2], 400)   # one has no grade yet

    def test_15_a_link_test_from_before_works_as_it_did_and_can_be_graded(self):
        self.new(uploads=False, handin_min=2); self.access(self.s1); self.at(14, 0); self.enter(); b = self.beat(); self.assertEqual((b["phase"], b["uploads"], bool(b["url"])), ("running", False, True))
        self.no(409, "post", self.u + "/stop-writing", {"client": CL}, self.S1); self.ok("post", self.u + "/finish", {"client": CL}, self.S1)
        self.move("send", self.I); self.move("approve"); self.ok("post", f"{self.u}/papers/{self.s1}/grade", {"grade": 70}, self.T); self.move("submit", self.T); self.move("publish")
        self.assertEqual(self.ok("get", "/api/my/grades", h=self.S1)[0]["items"][0]["grade"], 70)

    def test_16_removing_a_student_and_clearing_data(self):
        self.handed_in(); self.move("send", self.I); self.move("approve"); self.ok("post", f"{self.u}/papers/{self.s1}/grade", {"grade": 70}, self.T); self.move("submit", self.T); self.move("publish")
        self.ok("delete", f"/api/users/{self.s1}", {"password": "AdminPass123"}); self.assertEqual([s["id"] for s in self.ok("get", self.u + "/papers")["students"]], [self.s2])
        self.assertEqual(self.ok("get", "/api/admin/storage/missing")["missing"], 0)
        r = self.ok("post", "/api/admin/reset-data", {"apply": True, "confirm": self.ok("post", "/api/admin/reset-data", {})["phrase"], "password": "AdminPass123"}); self.assertIn("final_tests", r["deleted"])


if __name__ == "__main__": unittest.main()
