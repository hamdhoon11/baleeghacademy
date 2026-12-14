"""Optional browser test, v0.8.75: Fees -> Record payment -> Fee status by batch shows the Registration fee after the months; other fee types
(Books) stay off the grid. At 390 px and 1280 px. Run: python tests/e2e_v0875.py"""
import os, sys, time, subprocess, tempfile, json, sqlite3, urllib.request, datetime as dt
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import e2e_shim  # noqa: F401
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(); DB = os.path.join(tmp, "v.db")
env = dict(os.environ, DATABASE_PATH=DB, ADMIN_EMAIL="admin@v.test", ADMIN_PASSWORD="AdminPass123", PORT="5095", SECRET_KEY="w" * 32, SEED_DEMO="0")
subprocess.run([sys.executable, "seed.py"], cwd=ROOT, env=env, check=True, capture_output=True)
def sql(q, a=()):
    c = sqlite3.connect(DB)
    try: r = c.execute(q, a).fetchall(); c.commit(); return r
    finally: c.close()
sql("UPDATE users SET must_change_password=0")
srv = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(2)
BASE = "http://127.0.0.1:5095"; errors = []
OUT = os.environ.get("E2E_SHOTS") or tempfile.gettempdir()
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
now = dt.datetime.now(dt.timezone(dt.timedelta(hours=5))); k = now.year * 12 + now.month   # next month, and four months ago
nxt = f"{k // 12:04d}-{k % 12 + 1:02d}"; old = f"{(k - 5) // 12:04d}-{(k - 5) % 12 + 1:02d}"
lab = lambda m: f"{MON[int(m[5:]) - 1]} {m[:4]}"
def check(ok, m):
    print("PASS" if ok else "FAIL", m)
    if not ok: errors.append(m)
def api(path, body=None, tok=None):
    r = urllib.request.Request(BASE + "/api" + path, data=json.dumps(body).encode() if body is not None else None,
                               headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    return json.load(urllib.request.urlopen(r))
try:
    adm = api("/auth/login", {"login": "admin@v.test", "password": "AdminPass123"})["token"]
    co = api("/courses", {"name": "Dhivehi E2E", "code": "DV1", "monthly_fee_mvr": 350, "registration_fee_mvr": 150, "status": "open"}, adm)["id"]
    b = api("/batches", {"course_id": co, "code": "001", "capacity": 10}, adm)["id"]
    sid = api("/users", {"email": "s@v.test", "password": "Password123", "full_name": "Student Ahead", "role": "student", "phone": "7771234"}, adm)["id"]
    eid = api("/enrollments", {"student_id": sid, "batch_id": b}, adm)["id"]
    api("/fees/pay-months", {"enrollment_id": eid, "months": f"{old},{nxt}", "method": "cash", "paid_on": now.date().isoformat()}, adm)
    books = api("/revenue-types", {"name": "Books"}, adm)["id"]
    d0 = now.date().isoformat()
    api("/invoices/manual", {"student_id": sid, "revenue_type_id": books, "amount_mvr": 80, "description": "Textbook", "invoice_date": d0, "due_date": d0, "batch_id": b}, adm)
    api("/invoices/manual", {"customer_name": "Walk-in Hassan", "revenue_type_id": books, "amount_mvr": 25, "description": "Notebook", "invoice_date": d0, "due_date": d0}, adm)
    with sync_playwright() as p:
        br = p.chromium.launch()
        for w in (390, 1280):
            ctx = br.new_context(viewport={"width": w, "height": 900}); pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append(str(e)))
            e2e_shim.login(pg, BASE, "admin@v.test", "AdminPass123", db=DB)
            pg.goto(BASE + "/#fees"); pg.wait_for_selector("[data-tabs=fees]"); pg.click(e2e_shim.subtab("fees", "record")); pg.wait_for_selector("#fxrf")
            det = pg.locator("details.sub", has_text="Dhivehi E2E 001").first
            if det.get_attribute("open") is None: det.locator("summary").click()
            heads = [x.strip() for x in det.locator("table.fg thead th").all_text_contents()]
            check(heads[-1] == "Registration fee" and "Books" not in heads, f"Registration fee column after the months, no Books ({w}): {heads[-3:]}")
            row = det.locator("table.fg tbody tr").first
            tds = row.locator("td")
            check("150" in tds.nth(tds.count() - 1).inner_text(), f"Unpaid registration 150 shown ({w})")
            check(pg.locator("details.sub", has_text="Not linked to a batch").count() == 0, f"No extra section for invoices with no batch ({w})")
            tds.nth(tds.count() - 1).locator("button").click(); pg.wait_for_timeout(500)
            sel = pg.locator("#fxp_i").input_value() if pg.locator("#fxp_i").count() else ""
            reg = sql("SELECT id FROM invoices WHERE kind='registration'")[0][0]
            check(sel == str(reg), f"Tapping the registration fee fills the payment form ({w})")
            pg.screenshot(path=os.path.join(OUT, f"v0875-record-{w}.png"), full_page=True)
            ctx.close()
        br.close()
finally:
    srv.terminate()
check(not [e for e in errors if "Error" in e or "error" in e], "No page errors")
print("ALL PASS" if not errors else f"{len(errors)} FAILED: {errors}")
sys.exit(1 if errors else 0)
