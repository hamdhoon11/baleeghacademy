"""v0.8.68: the income statement counts a fee in the month it is for (an April fee paid in November counts in April); ?basis=paid keeps the
day it was paid. Registration fees (no fee month) count in the month paid. Excel and PDF follow the choice."""
import datetime as dt, io, os, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MVT = dt.timezone(dt.timedelta(hours=5))
PW = "Password123"


class V0868(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp(); cls.path = os.path.join(tmp, "t.db")
        old = os.environ.get("SEED_DEMO")
        os.environ.update(DATABASE_PATH=cls.path, ADMIN_EMAIL="admin@v68.test", ADMIN_PASSWORD="AdminPass123", SEED_DEMO="0")
        import importlib; importlib.reload(sys.modules["seed"]) if "seed" in sys.modules else importlib.import_module("seed")
        os.environ.pop("SEED_DEMO") if old is None else os.environ.update(SEED_DEMO=old)
        from app import create_app
        cls.app = create_app({"DATABASE_PATH": cls.path}); cls.c = cls.app.test_client()
        cls.app.config["NOW"] = lambda: dt.datetime(2026, 12, 10, 12, 0, tzinfo=MVT)
        con = sqlite3.connect(cls.path); con.execute("UPDATE users SET must_change_password=0"); con.commit(); con.close()
        cls.H = {"Authorization": "Bearer " + cls.c.post("/api/auth/login", json={"login": "admin@v68.test", "password": "AdminPass123"}).get_json()["token"]}
        P = lambda p, j: cls.c.post(p, json=j, headers=cls.H)
        co = P("/api/courses", {"name": "Basis Test", "code": "BT1", "monthly_fee_mvr": 350, "registration_fee_mvr": 100, "status": "open"}).get_json()["id"]
        b = P("/api/batches", {"course_id": co, "code": "B1", "capacity": 9}).get_json()["id"]
        sid = P("/api/users", {"email": "s@v68.test", "password": PW, "full_name": "Student S", "role": "student", "phone": "7771234"}).get_json()["id"]
        eid = P("/api/enrollments", {"student_id": sid, "batch_id": b}).get_json()["id"]
        # April and May paid together in November; December paid in December; the registration fee paid in November
        assert P("/api/fees/pay-months", {"enrollment_id": eid, "months": "2026-04,2026-05", "method": "cash", "paid_on": "2026-11-15"}).status_code == 201
        assert P("/api/fees/pay-months", {"enrollment_id": eid, "months": "2026-12", "method": "cash", "paid_on": "2026-12-02"}).status_code == 201
        con = sqlite3.connect(cls.path); reg = con.execute("SELECT id FROM invoices WHERE kind='registration'").fetchone()[0]; con.close()
        assert P("/api/payments", {"invoice_id": reg, "amount_mvr": 100, "method": "cash", "paid_on": "2026-11-15"}).status_code == 201

    def st(self, q=""):
        r = self.c.get("/api/finance/income-statement?year=2026" + q, headers=self.H); self.assertEqual(r.status_code, 200, r.data[:200]); return r.get_json()

    def test_01_fee_month_is_the_default(self):
        s = self.st()
        rev = {x["code"]: x["months"] for x in s["revenue"]}
        self.assertEqual(s["basis"], "fee_month")
        self.assertEqual((rev["1002"]["2026-04"], rev["1002"]["2026-05"], rev["1002"]["2026-11"], rev["1002"]["2026-12"]), (350, 350, 0, 350))
        self.assertEqual(rev["1001"]["2026-11"], 100)                                           # registration: the month it was paid
        self.assertEqual(s["totals"]["revenue"]["2026-04"], 350); self.assertIn("April paid in November counts in April", s["note"])

    def test_02_by_date_paid(self):
        s = self.st("&basis=paid")
        rev = {x["code"]: x["months"] for x in s["revenue"]}
        self.assertEqual((rev["1002"]["2026-04"], rev["1002"]["2026-11"], rev["1002"]["2026-12"]), (0, 700, 350))
        self.assertEqual(sum(self.st()["totals"]["revenue"].values()), sum(s["totals"]["revenue"].values()))   # the same money, other months
        self.assertEqual(self.c.get("/api/finance/income-statement?year=2026&basis=weird", headers=self.H).status_code, 400)

    def test_03_downloads_follow(self):
        from openpyxl import load_workbook
        for b, apr in (("fee_month", 350), ("paid", 0)):
            ws = load_workbook(io.BytesIO(self.c.get(f"/api/finance/income-statement.xlsx?year=2026&basis={b}", headers=self.H).data))["Monthly Report"]
            row = [r for r in ws.iter_rows(min_row=5, values_only=True) if r[1] == 1002][0]
            self.assertEqual(row[3 + 3], apr, b)                                                # column G = April
            self.assertIn("fee month" if b == "fee_month" else "date paid", ws["B2"].value)
        self.assertEqual(self.c.get("/api/finance/income-statement.pdf?year=2026&basis=paid", headers=self.H).status_code, 200)
        self.assertEqual(self.c.get("/api/finance/registry.xlsx?year=2026&basis=fee_month", headers=self.H).status_code, 200)


if __name__ == "__main__":
    unittest.main()
