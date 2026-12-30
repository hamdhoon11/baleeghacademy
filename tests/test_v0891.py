"""v0.8.91: a teacher joins the room of their own class's final test to see, listen, talk and write; running the test stays with the invigilator."""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v0885 as B
import settings_schema as SS
CL, JPG = B.CL, B.JPG


class V0891(B.V0885):
    def setUp(self):
        super().setUp(); self.new(camera="required", mic=True); self.access(self.s1, self.s2)
        self.at(13, 50); self.enter(); self.beat(hand=True); self.peer = f"v:{self.t1}:abcdef123456"

    def test_01_the_own_teacher_joins(self):
        ls = self.ok("get", f"/api/final-tests?batch_id={self.b1}", h=self.T)["tests"]; self.assertTrue(ls[0]["can_join"])
        r = self.ok("get", f"{self.u}/monitor?peer={self.peer}", h=self.T)
        self.assertIs(r["can_control"], False); self.assertEqual([s["status"] for s in r["students"]], ["in", "allowed"])
        self.assertIs(self.ok("get", self.u + "/monitor", h=self.I)["can_control"], True); self.assertIs(self.ok("get", self.u + "/monitor")["can_control"], True)
        self.assertNotIn("docs.google.com", self.c.get(self.u + "/monitor", headers=self.T).get_data(as_text=True))   # never the link
        self.ok("post", self.u + "/frame", {"client": CL, "image": JPG}, self.S1); self.assertEqual(self.call("get", f"{self.u}/students/{self.s1}/frame", h=self.T).status_code, 200)

    def test_02_talks_and_writes(self):
        self.ok("post", self.u + "/messages", {"body": "Question 3: use the dual"}, self.T); self.ok("post", self.u + "/messages", {"body": "Only you", "student_id": self.s2}, self.T)
        self.ok("post", self.u + "/messages", {"body": "From Inv"}, self.I)
        m = self.beat()["messages"]; self.assertEqual([(x["body"], x["teacher"]) for x in m], [("Question 3: use the dual", "Teach"), ("From Inv", None)])
        self.assertIn("Teach", [x["author"] for x in self.ok("get", self.u + "/monitor", h=self.I)["messages"]])   # the invigilator sees it too
        # the voice and the picture: want -> offer -> answer
        self.ok("post", self.u + "/signal", {"peer": self.peer, "to": f"s:{self.s1}", "kind": "want", "data": "{}"}, self.T)
        self.assertEqual(self.beat()["signals"][0]["from"], self.peer); self.ok("post", self.u + "/signal", {"client": CL, "to": self.peer, "kind": "offer", "data": "x"}, self.S1)
        self.assertEqual(len(self.ok("get", f"{self.u}/monitor?peer={self.peer}", h=self.T)["signals"]), 1)
        self.ok("post", self.u + "/signal", {"peer": self.peer, "to": f"s:{self.s1}", "kind": "answer", "data": "y"}, self.T)
        self.ok("post", f"{self.u}/students/{self.s1}/action", {"action": "hand_down"}, self.T); self.assertFalse(self.beat()["hand"])

    def test_03_does_not_run_the_test(self):
        self.at(14, 5); self.beat()
        for a in ({"action": "remove", "reason": "x"}, {"action": "allow"}, {"action": "add_time", "minutes": 5}): self.no(403, "post", f"{self.u}/students/{self.s1}/action", a, self.T)
        self.no(403, "post", self.u + "/add-time", {"minutes": 5}, self.T); self.no(403, "post", self.u + "/end", {}, self.T); self.no(403, "patch", self.u, {"title": "x"}, self.T)
        self.assertEqual(self.beat()["status"], "in")
        self.no(404, "post", self.u + "/papers/move", {"step": "send", "student_ids": [self.s1]}, self.T2)
        self.assertGreaterEqual(self.call("post", self.u + "/papers/move", {"step": "send", "student_ids": [self.s1]}, self.T).status_code, 400)   # checking papers is not theirs

    def test_04_only_tests_of_their_own_class(self):
        def refused(h, uid, code=404):
            p = f"v:{uid}:abcdef123456"
            self.no(code, "get", self.u + "/monitor", h=h); self.no(code, "get", f"{self.u}/students/{self.s1}/frame", h=h); self.no(code, "post", self.u + "/messages", {"body": "x"}, h)
            self.no(code, "post", self.u + "/signal", {"peer": p, "to": f"s:{self.s1}", "kind": "want"}, h); self.no(code, "post", f"{self.u}/students/{self.s1}/action", {"action": "hand_down"}, h)
            self.no(400, "post", self.u + "/signal", {"client": CL, "to": p, "kind": "offer", "data": "x"}, self.S1)   # and no student's camera is offered to them
        refused(self.T2, self.t2)
        every = [a for a in SS.ROLE_AREAS["teacher"] if a not in SS.OPT_IN["teacher"]]
        self.ok("patch", f"/api/users/{self.t2}", {"permissions": every + ["all_classes"]})   # "All classes" looks at the test, but does not join it
        self.assertIs(self.ok("get", f"/api/final-tests?batch_id={self.b1}", h=self.T2)["tests"][0]["can_join"], False); refused(self.T2, self.t2)
        self.ok("patch", f"/api/users/{self.t1}", {"permissions": ["tutorials"]}); refused(self.T, self.t1, 403)   # without Classroom


for n in [n for n in dir(B.V0885) if n.startswith("test_") and n not in V0891.__dict__]: setattr(V0891, n, None)   # only the tests above
del B.V0885
if __name__ == "__main__": unittest.main()
