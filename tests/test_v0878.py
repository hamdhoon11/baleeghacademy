"""v0.8.78: Office -> Updates. The list of versions is read from the CHANGES files; admins with the Office area are told once per new
version (bell notification), new versions count on the Office badge until the admin opens Updates; teachers and students are refused."""
import datetime as dt, os, shutil, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import portalupdates as P
MVT = dt.timezone(dt.timedelta(hours=5)); PW = "Password123"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def write(folder, v, text):
    with open(os.path.join(folder, f"CHANGES-v{v}.md"), "w", encoding="utf-8") as f: f.write(text)


class Markdown(unittest.TestCase):
    def test_01_lists_wrapped_lines_and_paragraphs(self):
        h = P.md_html("- **Bold:** one\n  more\n- two\n  - nested `x<y>`\n\n  After the list.\n\nPlain <b>text</b>.")
        self.assertEqual(h, "<ul><li><b>Bold:</b> one more</li><li>two<ul><li>nested <code>x&lt;y&gt;</code></li></ul>"
                            "<p>After the list.</p></li></ul><p>Plain &lt;b&gt;text&lt;/b&gt;.</p>")

    def test_02_nothing_unsafe_gets_through(self):
        h = P.md_html('<script>alert(1)</script> [x](javascript:alert(1)) [ok](https://a.test/x?a=1&b=2) "q"')
        self.assertNotIn("<script", h); self.assertNotIn('href="javascript', h)
        self.assertIn('<a href="https://a.test/x?a=1&amp;b=2" target="_blank" rel="noopener noreferrer">ok</a>', h)

    def test_03_every_real_file_reads(self):
        items = P.load(ROOT)
        self.assertGreaterEqual(len(items), 40)
        self.assertEqual(items[-1]["version"], "0.8.33")                        # CORRECTIONS-v0.8.33.md is the oldest
        self.assertEqual([i["version"] for i in items], sorted([i["version"] for i in items], key=P.vkey, reverse=True))
        p = P.parse(os.path.join(ROOT, "CHANGES-v0.8.71.md"))
        heads = {s["heading"]: s["technical"] for s in p["sections"]}
        self.assertFalse(heads["The chat list"]); self.assertTrue(heads["For the next session"]); self.assertTrue(heads["Checks run"])


class V0878(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp(); cls.path = os.path.join(tmp, "t.db")
        cls.dir = os.path.join(tmp, "changes"); os.makedirs(cls.dir)
        write(cls.dir, "0.8.76", "# v0.8.76: Office notes\n\nAsked: notes.\n\n## Notes\n- one\n")
        write(cls.dir, "0.8.78", "# v0.8.78: Office updates\n\nIntro <here>.\n\n## Office → Updates\n- **New** tab\n\n## Checks run\n- tests\n")
        old = os.environ.get("SEED_DEMO")
        os.environ.update(DATABASE_PATH=cls.path, ADMIN_EMAIL="admin@v78.test", ADMIN_PASSWORD="AdminPass123", SEED_DEMO="0")
        import importlib; importlib.reload(sys.modules["seed"]) if "seed" in sys.modules else importlib.import_module("seed")
        os.environ.pop("SEED_DEMO") if old is None else os.environ.update(SEED_DEMO=old)
        from app import create_app
        cls.app = create_app({"DATABASE_PATH": cls.path, "UPDATES_DIR": cls.dir}); cls.c = cls.app.test_client()
        cls.app.config["NOW"] = lambda: dt.datetime(2026, 12, 14, 12, 0, tzinfo=MVT)
        con = sqlite3.connect(cls.path); con.execute("UPDATE users SET must_change_password=0"); con.commit(); con.close()
        cls.A = cls.login("admin@v78.test", "AdminPass123")
        mk = lambda e, n, role, **kw: cls.c.post("/api/users", json={"email": e, "password": PW, "full_name": n, "role": role, "phone": "7771234", **kw}, headers=cls.A).get_json()["id"]
        cls.a2 = mk("a2@v78.test", "Second Admin", "admin")
        cls.a3 = mk("a3@v78.test", "Fees Admin", "admin", permissions=["fees"])
        mk("t@v78.test", "Teacher Tee", "teacher")
        cls.A2, cls.A3, cls.T = cls.login("a2@v78.test", PW), cls.login("a3@v78.test", PW), cls.login("t@v78.test", PW)

    @classmethod
    def login(cls, who, pw):
        r = cls.c.post("/api/auth/login", json={"login": who, "password": pw}); assert r.status_code == 200, r.data[:200]
        return {"Authorization": "Bearer " + r.get_json()["token"]}

    @classmethod
    def sql(cls, q, a=()):
        con = sqlite3.connect(cls.path)
        try: return con.execute(q, a).fetchall()
        finally: con.close()

    def get(self, path, h):
        r = self.c.get("/api" + path, headers=h); self.assertEqual(r.status_code, 200, r.data[:200]); return r.get_json()

    def test_01_new_version_tells_office_admins_once(self):
        s = self.get("/office/summary", self.A)
        self.assertEqual(s["updates_new"], 1)
        n = self.sql("SELECT user_id, title, link FROM notifications WHERE kind='portal_update'")
        users = {r[0] for r in n}
        self.assertIn(self.a2, users); self.assertNotIn(self.a3, users)              # the Fees-only admin has no Office
        self.assertTrue(all(r[1] == "Portal updated: v0.8.78" and r[2] == "office:u0.8.78" for r in n))
        for _ in range(3): self.get("/office/summary", self.A2)
        self.assertEqual(len(self.sql("SELECT id FROM notifications WHERE kind='portal_update'")), len(n))   # once per version
        self.assertTrue(self.sql("SELECT notified_at FROM office_updates WHERE version='0.8.78'")[0][0])

    def test_02_list_marks_seen_and_badge_drops(self):
        before = self.get("/office/summary", self.A2)
        j = self.get("/office/updates", self.A2)
        self.assertEqual(j["current"], "0.8.78"); self.assertEqual([i["version"] for i in j["items"]], ["0.8.78", "0.8.76"])
        self.assertEqual([i["new"] for i in j["items"]], [True, False])                # first visit: only the running version is new
        self.assertEqual(j["items"][1]["date"], "2026-12-14")                            # from DATES
        self.assertTrue(j["items"][0]["date"])                                           # first seen here
        after = self.get("/office/summary", self.A2)
        self.assertEqual(after["updates_new"], 0); self.assertEqual(after["badge"], before["badge"] - 1)
        self.assertFalse(any(i["new"] for i in self.get("/office/updates", self.A2)["items"]))

    def test_03_detail_sections(self):
        d = self.get("/office/updates/0.8.78", self.A)
        self.assertEqual(d["title"], "Office updates"); self.assertEqual(d["intro"], "<p>Intro &lt;here&gt;.</p>")
        self.assertEqual([(s["heading"], s["technical"]) for s in d["sections"]], [("Office → Updates", False), ("Checks run", True)])
        self.assertIn("<b>New</b> tab", d["sections"][0]["html"])
        self.assertEqual(self.c.get("/api/office/updates/9.9.9", headers=self.A).status_code, 404)

    def test_04_who_is_refused(self):
        for h in (self.T, self.A3):
            self.assertEqual(self.c.get("/api/office/updates", headers=h).status_code, 403)
            self.assertEqual(self.c.get("/api/office/updates/0.8.78", headers=h).status_code, 403)
        self.assertEqual(self.get("/office/summary", self.T)["updates_new"], 0)

    def test_05_a_later_version_is_new_again(self):
        self.get("/office/updates", self.A)                                              # admin has now seen 0.8.78
        write(self.dir, "0.8.79", "# v0.8.79: Next thing\n")
        write(self.dir, "0.8.80", "# v0.8.80: And another\n")
        P._CACHE.pop(self.dir, None)                                                     # as after a new deployment
        s = self.get("/office/summary", self.A)
        self.assertEqual(s["updates_new"], 2)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM notifications WHERE kind='portal_update' AND title='Portal updated: v0.8.80'")[0][0], 2)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM office_updates WHERE version IN ('0.8.79','0.8.80')")[0][0], 2)   # both get a date
        j = self.get("/office/updates", self.A)
        self.assertEqual([i["version"] for i in j["items"] if i["new"]], ["0.8.80", "0.8.79"]); self.assertEqual(j["seen_before"], "0.8.78")

    def test_06_removing_an_admin_removes_their_seen_mark(self):
        self.get("/office/updates", self.A2)
        self.assertTrue(self.sql("SELECT 1 FROM office_update_reads WHERE user_id=?", (self.a2,)))
        r = self.c.delete(f"/api/users/{self.a2}", json={"password": "AdminPass123"}, headers=self.A)
        self.assertIn(r.status_code, (200, 204), r.data[:300])
        self.assertFalse(self.sql("SELECT 1 FROM office_update_reads WHERE user_id=?", (self.a2,)))

    @classmethod
    def tearDownClass(cls):
        P._CACHE.pop(cls.dir, None); shutil.rmtree(os.path.dirname(cls.path), ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
