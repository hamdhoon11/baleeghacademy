"""v0.8.83: scripts are asked for with the release version in their address, and pages, scripts and texts are always rechecked with the
server, so a browser never keeps running an old version after an update."""
import os, re, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class ScriptCache(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p = os.path.join(tempfile.mkdtemp(), "t.db")
        os.environ.update(DATABASE_PATH=p, ADMIN_EMAIL="admin@s83.test", ADMIN_PASSWORD="AdminPass123", SEED_DEMO="0")
        from app import create_app
        cls.c = create_app({"DATABASE_PATH": p}).test_client()
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        cls.v = re.search(r'const VERSION = "([^"]+)"', open(os.path.join(root, "static", "sw.js")).read()).group(1)

    def test_scripts_carry_the_version(self):
        for path in ("/", "/index.html"):
            html = self.c.get(path).get_data(as_text=True)
            srcs = re.findall(r'<script src="([^"]+)"', html)
            self.assertGreaterEqual(len(srcs), 9)
            self.assertTrue(all(s.endswith("?v=" + self.v) for s in srcs), srcs)
            self.assertEqual(self.c.get("/" + srcs[0]).status_code, 200)

    def test_rechecked_every_time(self):
        for path in ("/", "/admin.js", "/admin.js?v=" + self.v, "/apply.html", "/i18n/en.json", "/sw.js"):
            self.assertEqual(self.c.get(path).headers.get("Cache-Control"), "no-cache", path)
        r = self.c.get("/admin.js")
        self.assertEqual(self.c.get("/admin.js", headers={"If-None-Match": r.headers["ETag"]}).status_code, 304)
        self.assertNotEqual(self.c.get("/api/public/batches").headers.get("Cache-Control"), "no-cache")


if __name__ == "__main__":
    unittest.main()
