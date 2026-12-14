"""v0.8.75: Fees -> Record payment -> Fee status by batch shows the registration fee as well as the monthly fees: the month columns, then
a Registration fee column. Other fee types (books) and invoices with no batch stay off the grid. The Excel and PDF follow."""
import datetime as dt, io, os, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MVT = dt.timezone(dt.timedelta(hours=5)); PW = "Password123"


class V0875(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp(); cls.path = os.path.join(tmp, "t.db")
        old = os.environ.get("SEED_DEMO")
        os.environ.update(DATABASE_PATH=cls.path, ADMIN_EMAIL="admin@v75.test", ADMIN_PASSWORD="AdminPass123", SEED_DEMO="0")
        import importlib; importlib.reload(sys.modules["seed"]) if "seed" in sys.modules else importlib.import_module("seed")
        os.environ.pop("SEED_DEMO") if old is None else os.environ.update(SEED_DEMO=old)
        from app import create_app
        cls.app = create_app({"DATABASE_PATH": cls.path}); cls.c = cls.app.test_client()
        cls.app.config["NOW"] = lambda: dt.datetime(2026, 12, 14, 12, 0, tzinfo=MVT)
        con = sqlite3.connect(cls.path); con.execute("UPDATE users SET must_change_password=0"); con.commit(); con.close()
        cls.H = {"Authorization": "Bearer " + cls.c.post("/api/auth/login", json={"login": "admin@v75.test", "password": "AdminPass123"}).get_json()["token"]}
        P = lambda p, j: cls.c.post(p, json=j, headers=cls.H)
        co = P("/api/courses", {"name": "Quran", "code": "QR", "monthly_fee_mvr": 300, "registration_fee_mvr": 150, "status": "open"}).get_json()["id"]
        cls.b = P("/api/batches", {"course_id": co, "code": "Q1", "capacity": 9}).get_json()["id"]
        mk = lambda e, n: P("/api/users", {"email": e, "password": PW, "full_name": n, "role": "student", "phone": "7771234"}).get_json()["id"]
        cls.s1, cls.s2 = mk("a@v75.test", "Aisha"), mk("b@v75.test", "Bilal")
        for s in (cls.s1, cls.s2):
            r = P("/api/enrollments", {"student_id": s, "batch_id": cls.b}); assert r.status_code == 201, r.data[:200]
        cls.books = P("/api/revenue-types", {"name": "Books"}).get_json()["id"]
        ok = lambda r: (r.status_code in (200, 201)) or (_ for _ in ()).throw(AssertionError(r.data[:300]))
        ok(P("/api/invoices/manual", {"student_id": cls.s1, "revenue_type_id": cls.books, "amount_mvr": 80, "description": "Textbook", "invoice_date": "2026-12-05", "due_date": "2026-12-20", "batch_id": cls.b}))
        ok(P("/api/invoices/manual", {"student_id": cls.s2, "revenue_type_id": cls.books, "amount_mvr": 40, "description": "Workbook", "invoice_date": "2026-12-06", "due_date": "2026-12-20"}))
        cls.walkin = P("/api/invoices/manual", {"customer_name": "Walk-in Hassan", "revenue_type_id": cls.books, "amount_mvr": 25, "description": "Notebook", "invoice_date": "2026-12-07", "due_date": "2026-12-20"})
        ok(cls.walkin)
        # pay Aisha's registration fee
        reg = cls.sql("SELECT id FROM invoices WHERE student_id=? AND kind='registration'", (cls.s1,))[0][0]
        ok(P("/api/payments", {"invoice_id": reg, "amount_mvr": 150, "method": "cash", "paid_on": "2026-12-10"}))

    @classmethod
    def sql(cls, q, a=()):
        con = sqlite3.connect(cls.path)
        try: return con.execute(q, a).fetchall()
        finally: con.close()

    def grid(self, q=""):
        r = self.c.get("/api/fees/status-grid" + q, headers=self.H); self.assertEqual(r.status_code, 200, r.data[:200]); return r.get_json()

    def batch(self, g, bid):
        return next(b for b in g["batches"] if b["batch_id"] == bid)

    def test_01_registration_column_only(self):
        g = self.grid()
        b = self.batch(g, self.b)
        self.assertEqual(b["extras"], [{"key": "reg", "label": "Registration fee"}])
        people = {p["name"]: p for p in b["students"]}
        self.assertEqual((people["Aisha"]["cells"]["reg"]["status"], people["Aisha"]["cells"]["reg"]["paid"]), ("paid", 150))
        self.assertEqual(people["Bilal"]["cells"]["reg"]["status"], "unpaid")
        self.assertEqual(b["months"]["reg"], {"due": 300, "collected": 150, "outstanding": 150})
        self.assertEqual(b["counts"]["reg"], {"paid": 1, "not_paid": 1})
        # books are not on the grid, and are not added into the month either
        self.assertEqual(set(people["Aisha"]["cells"]), {"2026-12", "reg"})
        self.assertEqual(people["Aisha"]["cells"]["2026-12"]["due"], 300)

    def test_02_no_batch_invoices_stay_off(self):
        g = self.grid()
        self.assertEqual([b["batch_id"] for b in g["batches"]], [self.b])
        self.assertNotIn("Walk-in Hassan", [p["name"] for b in g["batches"] for p in b["students"]])
        self.assertEqual(self.grid("?batch_id=none")["batches"], [self.batch(g, self.b)] and self.grid("?batch_id=none")["batches"])

    def test_03_registration_outside_the_months_shown(self):
        # a month with no fees for anyone: Bilal's unpaid registration still shows, Aisha's paid one does not
        g = self.grid("?end=2026-06&months=1")
        b = self.batch(g, self.b)
        self.assertEqual([p["name"] for p in b["students"]], ["Bilal"])
        self.assertEqual(b["students"][0]["cells"]["reg"]["status"], "unpaid")

    def test_04_downloads(self):
        from openpyxl import load_workbook
        r = self.c.get("/api/fees/status-grid.xlsx", headers=self.H); self.assertEqual(r.status_code, 200)
        wb = load_workbook(io.BytesIO(r.data))
        ws = next(w for w in wb.worksheets if "Q1" in w.title)
        head = [c.value for c in ws[2]]
        self.assertIn("Registration fee", head); self.assertNotIn("Books", head)
        self.assertEqual(ws.cell(row=3, column=head.index("Registration fee") + 1).value, "Paid")   # Aisha
        self.assertEqual(self.c.get("/api/fees/status-grid.pdf", headers=self.H).status_code, 200)


if __name__ == "__main__":
    unittest.main()
