"""v0.8.93: one final test for several batches, further question papers for a batch or a student, each teacher only with their own students, and an
older database upgraded without a change."""
import io, os, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_v0886 as V
CL, CL2, JPG, PDF = V.CL, "client0003", V.JPG, V.PDF


class V0893(V.V0886):
    for _n in [n for n in dir(V.V0886) if n.startswith("test_")]: locals()[_n] = None
    del _n

    def setUp(self):
        super().setUp(); self.sql("UPDATE batches SET teacher_id=? WHERE id=?", (self.t2, self.b2))   # Aisha, Binta: B1 with Teach. Cala: B2 with Other

    def sql(self, q, a=()):
        import dbx
        con = dbx.Conn(os.environ.get("TEST_PG_URL", ""), self.path, {"users"})
        try:
            cur = con.execute(q, a); r = [tuple(x.values()) if isinstance(x, dict) else tuple(x) for x in cur.fetchall()] if q.startswith("SELECT") else None; con.commit(); return r
        finally: con.close()

    def both(self, **k): self.new(test_url="", batch_ids=[self.b2], **k); self.up("/paper", PDF + b"MAIN"); self.access(self.s1, self.s2, self.s3)
    def extra(self, label="Paper B", data=PDF + b"OTHER", code=201, **k): return self.up("/question-papers", data, "b.pdf", None, code, label=label, **k)
    def paper(self, h, cl=CL): r = self.c.get(f"{self.u}/paper?client={cl}", headers=h); return r.status_code, r.get_data()
    def assign(self, pid, code=200, **k): r = self.call("post", self.u + "/assign-paper", {"paper_id": pid, **k}); self.assertEqual(r.status_code, code, r.get_data(as_text=True)); return r.get_json()

    def test_31_two_batches_in_one_room(self):
        self.new(test_url=""); self.no(400, "post", self.u + "/access", {"student_ids": [self.s3], "on": True}); self.assertEqual(self.ok("get", "/api/final-tests", h=self.S3)["tests"], [])
        self.ok("patch", self.u, {"batch_ids": [self.b2]}); x = self.ok("get", self.u); self.assertEqual(([b["code"] for b in x["batches"]], x["batch_code"], [(s["full_name"], s["batch_code"]) for s in x["students"]]), (["B1", "B2"], "B1, B2", [("Aisha", "B1"), ("Binta", "B1"), ("Cala", "B2")]))
        self.access(self.s1, self.s3); self.at(13, 50); self.enter(); self.enter(self.S3, CL2); self.beat(); self.beat(self.S3, CL2)
        t = self.ok("get", "/api/final-tests", h=self.S3)["tests"][0]; self.assertEqual((t["batch_code"], len(t["batches"])), ("B2", 1))   # a student sees their own batch only
        room = lambda h: [(s["full_name"], s["batch_code"]) for s in self.ok("get", self.u + "/monitor", h=h)["students"]]
        self.assertEqual(room(self.I), [("Aisha", "B1"), ("Cala", "B2")]); self.assertEqual((room(self.T), room(self.T2)), ([("Aisha", "B1")], [("Cala", "B2")]))
        # each teacher: only their own students, also when they ask for another one directly
        self.assertEqual([s["full_name"] for s in self.ok("get", self.u, h=self.T2)["students"]], ["Cala"]); self.assertEqual([len(self.ok("get", f"/api/final-tests?batch_id={b}", h=h)["tests"]) for b, h in ((self.b1, self.T), (self.b2, self.T2), (self.b2, self.T))], [1, 1, 1])
        peer = f"v:{self.t2}:abcdef123456"
        self.no(404, "post", f"{self.u}/students/{self.s1}/action", {"action": "hand_down"}, self.T2); self.no(404, "get", f"{self.u}/students/{self.s1}/frame", h=self.T2); self.no(404, "post", self.u + "/messages", {"body": "x", "student_id": self.s1}, self.T2)
        self.no(400, "post", self.u + "/signal", {"peer": peer, "to": f"s:{self.s1}", "kind": "want"}, self.T2); self.no(400, "post", self.u + "/signal", {"client": CL, "to": peer, "kind": "offer", "data": "x"}, self.S1)
        self.ok("post", self.u + "/signal", {"peer": peer, "to": f"s:{self.s3}", "kind": "want"}, self.T2); self.ok("post", self.u + "/signal", {"client": CL2, "to": peer, "kind": "offer", "data": "x"}, self.S3)
        # "to everyone": a teacher's own class, the invigilator's whole room
        self.ok("post", self.u + "/messages", {"body": "From Other"}, self.T2); self.ok("post", self.u + "/messages", {"body": "From Inv"}, self.I)
        self.assertEqual([[m["body"] for m in b["messages"]] for b in (self.beat(), self.beat(self.S3, CL2))], [["From Inv"], ["From Other", "From Inv"]])
        got = lambda h: [m["body"] for m in self.ok("get", self.u + "/monitor", h=h)["messages"]]; self.assertEqual((got(self.I), got(self.T)), (["From Other", "From Inv"], ["From Inv"]))
        self.assertEqual({e["student"] for e in self.ok("get", self.u + "/monitor", h=self.T)["events"]}, {"Aisha"})
        # a batch cannot leave while its students have access
        self.no(409, "patch", self.u, {"batch_ids": []}); self.assertEqual(len(self.ok("get", self.u)["batches"]), 2)

    def test_32_different_papers(self):
        self.both(); self.up("/question-papers", code=403, h=self.T, label="x"); self.extra("", code=400); b = self.extra()["id"]; c = self.extra("Paper C", PDF + b"THIRD")["id"]
        self.assertEqual(self.up("/question-papers", b"<html>", "a.pdf", code=400, label="D") and len(self.ok("get", self.u)["papers"]), 2)
        self.assign(b, batch_id=self.b2); self.assign(c, student_ids=[self.s2]); self.assign(999, 400, batch_id=self.b2); self.assign(b, 400, student_ids=[9999]); self.assign(b, 404, batch_id=9999)
        self.at(14, 0); cls = {}
        for h, cl, want in ((self.S1, CL, b"MAIN"), (self.S2, CL2, b"THIRD"), (self.S3, "client0004", b"OTHER")):
            self.enter(h, cl); r = self.beat(h, cl); self.assertTrue(r["paper"]); cls[cl] = r["paper"]; code, data = self.paper(h, cl); self.assertEqual((code, data.endswith(want)), (200, True))
        self.assertEqual(len(set(cls.values())), 3)
        self.assertTrue(self.c.get(f"{self.u}/paper?client={CL}&paper_id={b}", headers=self.S1).get_data().endswith(b"MAIN"))   # asking for another paper gives their own
        self.assertEqual([s["paper"] for s in self.ok("get", self.u + "/monitor", h=self.I)["students"]], [None, "Paper C", "Paper B"]); self.assertTrue(self.c.get(f"{self.u}/paper?paper_id={b}", headers=self.I).get_data().endswith(b"OTHER"))
        self.assertNotIn("Paper", str(self.beat(self.S3, "client0004")["paper"])); self.assertNotIn("Paper B", self.c.get("/api/final-tests", headers=self.S3).get_data(as_text=True))
        # changed during the test: they get the other one, and it is in the log. A paper somebody has cannot be removed
        self.no(409, "delete", f"{self.u}/question-papers/{b}"); self.no(409, "delete", self.u + "/paper"); self.assign(0, batch_id=self.b2); self.assertTrue(self.paper(self.S3, "client0004")[1].endswith(b"MAIN")); self.assertEqual(self.beat(self.S3, "client0004")["paper"], cls[CL])
        self.assertIn(("paper_changed", "main paper"), [(e["kind"], e["detail"]) for e in self.ok("get", self.u)["events"]]); self.ok("delete", f"{self.u}/question-papers/{b}")
        self.up(f"/question-papers/{c}", PDF + b"FIXED", "c2.pdf", code=200, label="Paper C"); self.assertTrue(self.paper(self.S2, CL2)[1].endswith(b"FIXED"))
        self.no(403, "get", f"{self.u}/paper?paper_id={c}", h=self.T); self.at(16, 0); self.ok("get", "/api/final-tests")
        self.assertEqual([self.c.get(f"{self.u}/paper?paper_id={c}", headers=h).status_code for h in (self.T, self.T2)], [200, 404])   # after the test: the papers of their own students
        self.assign(0, 409, batch_id=self.b2)
        # late access gets the paper of the batch; deleting takes every file
        self.assertEqual(self.ok("get", "/api/admin/storage/missing")["missing"], 0); self.ok("delete", self.u); self.assertEqual(self.sql("SELECT COUNT(*) FROM final_test_papers")[0][0], 0)

    def test_33_access_given_later_gets_the_papers_of_the_batch_and_links_differ(self):
        self.new(batch_ids=[self.b2]); self.up("/question-papers", code=400, label="B"); e = self.call("post", self.u + "/question-papers"); self.assertEqual(e.status_code, 400)
        r = self.c.post(self.u + "/question-papers", data={"label": "B", "test_url": "https://docs.google.com/forms/d/e/zzz/viewform"}, headers=self.A, content_type="multipart/form-data"); self.assertEqual(r.status_code, 201, r.get_json())
        for bad in ("http://x.test/a", "https://forms.gle/x"): self.assertEqual(self.c.post(self.u + "/question-papers", data={"label": "C", "test_url": bad}, headers=self.A, content_type="multipart/form-data").status_code, 400)
        self.assign(r.get_json()["id"], batch_id=self.b2); self.assign(r.get_json()["id"], batch_id=self.b1); self.assign(0, batch_id=self.b1); self.access(self.s1, self.s3); self.at(14, 1)
        self.enter(); self.enter(self.S3, CL2); self.assertIn("/abc/", self.beat()["url"]); self.assertIn("/zzz/", self.beat(self.S3, CL2)["url"])

    def test_34_grades_go_to_each_batch(self):
        self.both(); self.at(14, 0); ids = [self.s1, self.s3]
        for h, cl in ((self.S1, CL), (self.S3, CL2)): self.enter(h, cl)
        self.at(16, 0); self.ok("get", "/api/final-tests"); self.assertEqual(self.move("send", self.I, ids)["changed"], 2); self.move("approve", ids=ids)
        self.assertEqual([(self.bell(h)["link"], self.bell(h)["body"]) for h in (self.T, self.T2)], [(f"classroom:{self.b1}:final", "1 papers"), (f"classroom:{self.b2}:final", "1 papers")])
        see = lambda h: [s["full_name"] for s in self.ok("get", self.u + "/papers", h=h)["students"]]; self.assertEqual((see(self.T), see(self.T2)), (["Aisha"], ["Cala"]))
        self.no(404, "post", f"{self.u}/papers/{self.s3}/grade", {"grade": 1}, self.T)
        for h, s, n in ((self.T, self.s1, 80), (self.T2, self.s3, 60)): self.ok("post", f"{self.u}/papers/{s}/grade", {"grade": n}, h)
        self.assertEqual(self.move("submit", self.T, ids)["changed"], 1); self.move("submit", self.T2, [self.s3]); self.move("publish", ids=ids)
        gb = lambda b: {r["student_id"]: r["avg_pct"] for r in self.ok("get", f"/api/batches/{b}/gradebook")}; self.assertEqual((gb(self.b1)[self.s1], gb(self.b2)), (80, {self.s3: 60}))
        self.assertEqual([[i["grade"] for b in self.ok("get", "/api/my/grades", h=h) for i in b["items"]] for h in (self.S1, self.S3)], [[80], [60]]); self.assertEqual(self.ok("get", "/api/final-tests", h=self.S3)["tests"][0]["result"]["grade"], 60)
        a = [r[0] for r in self.sql("SELECT id FROM assignments ORDER BY id")]; self.assertEqual(len(a), 2)
        for i in a: self.no(409, "delete", f"/api/assignments/{i}")   # neither can go around the approval
        self.no(409, "patch", self.u, {"max_points": 50}); self.ok("patch", self.u, {"title": "New name"}); self.assertEqual({r[0] for r in self.sql("SELECT title FROM assignments")}, {"New name"})
        self.no(409, "delete", f"/api/batches/{self.b2}"); self.ok("delete", self.u); self.assertEqual(self.sql("SELECT COUNT(*) FROM assignments")[0][0], 0)


@unittest.skipIf(os.environ.get("TEST_PG_URL"), "SQLite only")
class OldDatabase(unittest.TestCase):
    def test_a_v0892_test_goes_on_unchanged(self):
        import subprocess, dbx
        t = V0893("test_31_two_batches_in_one_room"); t.setUp(); t.new(); t.access(t.s1); t.at(14, 5); t.enter(); t.beat()
        con = sqlite3.connect(t.path)
        for tbl, col in (("final_test_students", "batch_id"), ("final_test_students", "paper_id"), ("final_test_messages", "batch_id")): con.execute(f"ALTER TABLE {tbl} DROP COLUMN {col}")
        con.execute("DROP TABLE final_test_batches"); con.execute("DROP TABLE final_test_papers"); con.execute("UPDATE schema_meta SET version='old'"); con.commit(); con.close()
        from app import create_app
        t.app = create_app({"DATABASE_PATH": t.path, "SECRET_KEY": "k" * 40, "DATABASE_URL": ""}); t.c = t.app.test_client(); t.at(14, 6)
        b = t.beat(); self.assertEqual((b["status"], bool(b["url"])), ("in", True)); self.assertEqual([s["full_name"] for s in t.ok("get", t.u + "/monitor", h=t.T)["students"]], ["Aisha"])


if __name__ == "__main__": unittest.main()
