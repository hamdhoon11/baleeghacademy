"""v0.8.72: Fees -> Record payment -> Fee status by batch reaches months billed ahead (January 2027's fees made in December 2026), and
?months=all shows every month that has a batch invoice. `available` lists those months for the Fee month filter."""
import datetime as dt, os, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MVT = dt.timezone(dt.timedelta(hours=5))
PW = "Password123"


class V0872(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp(); cls.path = os.path.join(tmp, "t.db")
        old = os.environ.get("SEED_DEMO")
        os.environ.update(DATABASE_PATH=cls.path, ADMIN_EMAIL="admin@v72.test", ADMIN_PASSWORD="AdminPass123", SEED_DEMO="0")
        import importlib; importlib.reload(sys.modules["seed"]) if "seed" in sys.modules else importlib.import_module("seed")
        os.environ.pop("SEED_DEMO") if old is None else os.environ.update(SEED_DEMO=old)
        from app import create_app
        cls.app = create_app({"DATABASE_PATH": cls.path}); cls.c = cls.app.test_client()
        cls.app.config["NOW"] = lambda: dt.datetime(2026, 12, 14, 12, 0, tzinfo=MVT)
        con = sqlite3.connect(cls.path); con.execute("UPDATE users SET must_change_password=0"); con.commit(); con.close()
        cls.H = {"Authorization": "Bearer " + cls.c.post("/api/auth/login", json={"login": "admin@v72.test", "password": "AdminPass123"}).get_json()["token"]}
        P = lambda p, j: cls.c.post(p, json=j, headers=cls.H)
        co = P("/api/courses", {"name": "Grid Test", "code": "GT1", "monthly_fee_mvr": 350, "registration_fee_mvr": 0, "status": "open"}).get_json()["id"]
        cls.b = P("/api/batches", {"course_id": co, "code": "B1", "capacity": 9}).get_json()["id"]
        cls.empty = P("/api/batches", {"course_id": co, "code": "B2", "capacity": 9}).get_json()["id"]
        sid = P("/api/users", {"email": "s@v72.test", "password": PW, "full_name": "Student S", "role": "student", "phone": "7771234"}).get_json()["id"]
        eid = P("/api/enrollments", {"student_id": sid, "batch_id": cls.b}).get_json()["id"]
        # September paid late, and January 2027 paid ahead: both have invoices
        r = P("/api/fees/pay-months", {"enrollment_id": eid, "months": "2026-09,2027-01", "method": "cash", "paid_on": "2026-12-10"})
        assert r.status_code == 201, r.data[:300]

    def grid(self, q=""):
        r = self.c.get("/api/fees/status-grid" + q, headers=self.H); self.assertEqual(r.status_code, 200, r.data[:200]); return r.get_json()

    def test_01_default_reaches_january(self):
        g = self.grid()
        self.assertEqual(g["months"][-1], "2027-01"); self.assertEqual(len(g["months"]), 6)
        cells = g["batches"][0]["students"][0]["cells"]
        self.assertEqual(cells["2027-01"]["status"], "paid")

    def test_02_all_months(self):
        g = self.grid("?months=all")
        self.assertEqual(g["months"][0], g["available"][0]); self.assertEqual(g["months"][-1], "2027-01")
        self.assertIn("2026-09", g["months"]); self.assertIn("2026-09", g["available"]); self.assertIn("2027-01", g["available"])
        idx = [int(m[:4]) * 12 + int(m[5:7]) for m in g["months"]]
        self.assertEqual(idx, list(range(idx[0], idx[-1] + 1)))   # no gaps between months

    def test_03_last_n_and_one_month(self):
        self.assertEqual(self.grid("?months=3")["months"], ["2026-11", "2026-12", "2027-01"])
        g = self.grid("?end=2027-01&months=1")
        self.assertEqual(g["months"], ["2027-01"]); self.assertEqual(len(g["batches"]), 1)

    def test_04_empty_batch_and_bad_input(self):
        g = self.grid(f"?months=all&batch_id={self.empty}")
        self.assertEqual((g["months"], g["batches"], g["available"]), (["2026-12"], [], []))
        self.assertEqual(self.c.get("/api/fees/status-grid?months=lots", headers=self.H).status_code, 400)
        self.assertEqual(self.c.get("/api/fees/status-grid?months=all&end=2026-1", headers=self.H).status_code, 400)

    def test_05_downloads_follow(self):
        for ext in ("pdf", "xlsx"):
            r = self.c.get(f"/api/fees/status-grid.{ext}?months=all", headers=self.H)
            self.assertEqual(r.status_code, 200, (ext, r.data[:200]))


if __name__ == "__main__":
    unittest.main()
