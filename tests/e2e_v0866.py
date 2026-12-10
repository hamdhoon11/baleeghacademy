"""Optional browser test, v0.8.66: Fees -> Payment report with One month / From - to (range) / All months: month-by-month table and chart,
by student, tapping a month, downloads. At 390 px and 1280 px. Run: python tests/e2e_v0866.py"""
import os, sys, time, subprocess, tempfile, json, sqlite3, urllib.request
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import e2e_shim  # noqa: F401
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(); DB = os.path.join(tmp, "v.db")
env = dict(os.environ, DATABASE_PATH=DB, ADMIN_EMAIL="admin@v.test", ADMIN_PASSWORD="AdminPass123", PORT="5097", SECRET_KEY="x" * 32, SEED_DEMO="0")
subprocess.run([sys.executable, "seed.py"], cwd=ROOT, env=env, check=True, capture_output=True)
def sql(q, a=()):
    c = sqlite3.connect(DB)
    try: r = c.execute(q, a).fetchall(); c.commit(); return r
    finally: c.close()
sql("UPDATE users SET must_change_password=0")
srv = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(2)
BASE = "http://127.0.0.1:5097"; errors = []
OUT = os.environ.get("E2E_SHOTS") or tempfile.gettempdir()
def check(ok, m):
    print("PASS" if ok else "FAIL", m)
    if not ok: errors.append(m)
def api(path, body=None, tok=None):
    r = urllib.request.Request(BASE + "/api" + path, data=json.dumps(body).encode() if body is not None else None,
                               headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    return json.load(urllib.request.urlopen(r))
try:
    adm = api("/auth/login", {"login": "admin@v.test", "password": "AdminPass123"})["token"]
    co = api("/courses", {"name": "Range E2E", "code": "RE1", "monthly_fee_mvr": 300, "status": "open"}, adm)["id"]
    b = api("/batches", {"course_id": co, "code": "R1", "capacity": 9}, adm)["id"]
    for n in ("Student A", "Student B"):
        sid = api("/users", {"email": n.replace(" ", "").lower() + "@v.test", "password": "Password123", "full_name": n, "role": "student", "phone": "7771234"}, adm)["id"]
        api("/enrollments", {"student_id": sid, "batch_id": b}, adm)
    this = sql("SELECT MAX(period) FROM invoices")[0][0]
    y, m = int(this[:4]), int(this[5:])
    prev = [f"{y - (m - k <= 0):04d}-{(m - k - 1) % 12 + 1:02d}" for k in (1, 2)]   # the two months before
    for p_ in prev:
        sql("INSERT INTO invoices(enrollment_id,student_id,course_id,batch_id,period,description,kind,amount_mvr,discount_mvr,amount_due_mvr,due_date,status,created_at) "
            "SELECT enrollment_id,student_id,course_id,batch_id,?,description,kind,amount_mvr,discount_mvr,amount_due_mvr,?,'unpaid',created_at FROM invoices WHERE period=? AND kind='monthly'", (p_, p_ + "-10", this))
    first = sql("SELECT id FROM invoices WHERE period=? ORDER BY id LIMIT 1", (prev[1],))[0][0]
    api("/payments", {"invoice_id": first, "amount_mvr": 300, "method": "cash", "paid_on": prev[1] + "-05"}, adm)
    with sync_playwright() as p:
        br = p.chromium.launch()
        for w in (390, 1280):
            pg = br.new_context(viewport={"width": w, "height": 900}, accept_downloads=True).new_page(); pg.on("pageerror", lambda e: errors.append(str(e)))
            e2e_shim.login(pg, BASE, "admin@v.test", "AdminPass123", db=DB)
            pg.goto(BASE + "/#fees"); pg.wait_for_selector("[data-tabs=fees]"); pg.click("[data-tabs=fees] [data-key=payrep]"); pg.wait_for_selector("#fxp_mode")
            check(pg.locator("#fxp_m").count() == 1, f"One month is the default ({w})")
            pg.select_option("#fxp_mode", "range"); pg.wait_for_selector("#fxp_f")
            pg.fill("#fxp_f", prev[1]); pg.fill("#fxp_t", this); pg.click("#fxpr button.btn:not(.alt)"); pg.wait_for_selector("text=Month by month")
            txt = pg.locator("main").inner_text()
            check(pg.locator("table.nostack tbody tr").count() == 3, f"One line per month in the range ({w})")
            check("By student over these months" in txt and "Student B" in txt, f"By student over the range ({w})")
            check(pg.locator(".cols .col").count() == 3, f"Month-by-month chart, one bar per month ({w})")
            pg.screenshot(path=os.path.join(OUT, f"v0866-range-{w}.png"), full_page=True)
            with pg.expect_download() as dl: pg.click("[data-do=fxPrXlsx]")
            check(dl.value.suggested_filename == f"payments-{prev[1]}_to_{this}.xlsx", f"Excel for the range ({w}): {dl.value.suggested_filename}")
            pg.locator("[data-do=fxPrOne]").first.click(); pg.wait_for_selector("#fxp_m")
            check(pg.input_value("#fxp_m") == prev[1] and pg.locator("text=Month by month").count() == 0, f"Tapping a month shows it alone ({w})")
            pg.select_option("#fxp_mode", "all"); pg.wait_for_selector("text=Month by month")
            check(pg.locator("table.nostack tbody tr").count() == 3, f"All months: from the first invoice to this month ({w})")
            sw = pg.evaluate("document.documentElement.scrollWidth"); check(sw <= w + 1, f"No sideways scrolling of the page ({w}): {sw}")
        br.close()
finally:
    srv.terminate()
print("FAILURES:", errors) if errors else print("ALL PASS")
