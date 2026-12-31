"""v0.8.94: the staff in the test room (invigilator, teacher, admin) reach each other for a private talk; no student is ever part of it."""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v0885 as B
CL = B.CL


class V0894(B.V0885):
    def setUp(self):
        super().setUp(); self.new(camera="required"); self.access(self.s1, self.s2); self.at(14, 5); self.enter(); self.beat()
        self.pt, self.pi = f"v:{self.t1}:teacher00001", f"v:{self.i1}:invigil00001"

    def look(self, peer, h): return self.ok("get", f"{self.u}/monitor?peer={peer}", h=h)
    def sig(self, frm, to, kind, h, code=None):
        b = {"peer": frm, "to": to, "kind": kind, "data": "{}"}
        return self.no(code, "post", self.u + "/signal", b, h) if code else self.ok("post", self.u + "/signal", b, h)

    def test_01_staff_see_who_is_in_the_room(self):
        self.assertEqual(self.look(self.pi, self.I)["staff"], [])
        self.assertEqual(self.look(self.pt, self.T)["staff"], [{"peer": self.pi, "id": self.i1, "full_name": "Inv One", "role": "invigilator"}])
        self.assertEqual([(s["peer"], s["role"]) for s in self.look(self.pi, self.I)["staff"]], [(self.pt, "teacher")])
        self.assertEqual(self.look(f"v:{self.i1}:invigil00002", self.I)["staff"][0]["id"], self.t1)   # their own second tab is not "somebody else"
        self.assertEqual(self.look(self.pt, self.A)["staff"], [])   # with the page name of someone else: not put on record, and told nothing
        self.at(14, 5, 40); self.assertEqual(self.look(self.pi, self.I)["staff"], [])   # left, or no connection
        self.look(self.pt, self.T); self.at(14, 6); self.look(self.pt, self.T); self.at(14, 6, 25); self.assertEqual(len(self.look(self.pi, self.I)["staff"]), 1)   # still there
        self.assertNotIn("staff", self.beat())   # students are not told

    def test_02_notes_between_staff(self):
        self.look(self.pi, self.I); self.look(self.pt, self.T)
        self.sig(self.pt, self.pi, "offer", self.T); s = self.look(self.pi, self.I)["signals"]; self.assertEqual([(x["from"], x["kind"]) for x in s], [(self.pt, "offer")])
        self.sig(self.pi, self.pt, "answer", self.I); self.assertEqual(self.look(self.pt, self.T)["signals"][0]["kind"], "answer")
        self.sig(self.pi, self.pt, "offer", self.T, 400)                                 # as someone else
        self.sig(self.pt, self.pt, "offer", self.T, 400)                                 # to oneself
        self.sig(self.pt, self.pi, "want", self.T, 400); self.sig(self.pt, self.pi, "snap", self.T, 400)
        self.sig(self.pt, f"v:{self.i2}:invigil00001", "offer", self.T, 400)             # not in the room
        self.sig(f"v:{self.t2}:teacher00001", self.pi, "offer", self.T2, 404)            # not their class: no room at all
        self.sig(f"v:{self.i2}:invigil00001", self.pi, "offer", self.I2, 404)            # not their test
        self.at(14, 7); self.sig(self.pt, self.pi, "offer", self.T, 400)                 # has left

    def test_03_a_student_cannot_get_in_between(self):
        self.look(self.pi, self.I); self.look(self.pt, self.T); self.sig(self.pt, self.pi, "offer", self.T)
        self.assertEqual(self.beat()["signals"], [])
        self.no(400, "post", self.u + "/signal", {"client": CL, "peer": self.pt, "to": self.pi, "kind": "answer", "data": "{}"}, self.S1)
        self.ok("post", self.u + "/signal", {"client": CL, "peer": self.pt, "to": self.pi, "kind": "offer", "data": "{}"}, self.S1)
        self.assertEqual([x["from"] for x in self.look(self.pi, self.I)["signals"]], [self.pt, f"s:{self.s1}"])   # a student's note always carries the student's name
        self.no(400, "post", self.u + "/signal", {"client": CL, "to": f"s:{self.s2}", "kind": "offer", "data": "{}"}, self.S1)   # and never goes to another student

    def test_04_nothing_is_left_behind(self):
        import sqlite3
        self.look(self.pi, self.I); self.look(self.pt, self.T)
        self.at(18, 0); self.ok("delete", self.u)
        if not os.environ.get("TEST_PG_URL"):
            con = sqlite3.connect(self.path); self.assertEqual(con.execute("SELECT COUNT(*) FROM final_test_staff").fetchone()[0], 0); con.close()


for n in [n for n in dir(B.V0885) if n.startswith("test_") and n not in V0894.__dict__]: setattr(V0894, n, None)   # only the tests above
if __name__ == "__main__": unittest.main()
