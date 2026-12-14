"""Optional browser test, v0.8.72: Fees -> Record payment -> Fee status by batch shows a month billed ahead (next month), "All months with
invoices" is the default, and the Fee month list offers every month that has an invoice. At 390 px and 1280 px. Run: python tests/e2e_v0872.py"""
import os, sys, time, subprocess, tempfile, json, sqlite3, urllib.request, datetime as dt
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import e2e_shim  # noqa: F401
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(); DB = os.path.join(tmp, "v.db")
env = dict(os.environ, DATABASE_PATH=DB, ADMIN_EMAIL="admin@v.test", ADMIN_PASSWORD="AdminPass123", PORT="5097", SECRET_KEY="w" * 32, SEED_DEMO="0")
subprocess.run([sys.executable, "seed.py"], cwd=ROOT, env=env, check=True, capture_output=True)
def sql(q, a=()):
    c = sqlite3.connect(DB)
    try: r = c.execute(q, a).fetchall(); c.commit(); return r
    finally: c.close()
sql("UPDATE users SET must_change_password=0")
srv = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(2)
BASE = "http://127.0.0.1:5097"; errors = []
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
    co = api("/courses", {"name": "Dhivehi E2E", "code": "DV1", "monthly_fee_mvr": 350, "registration_fee_mvr": 0, "status": "open"}, adm)["id"]
    b = api("/batches", {"course_id": co, "code": "001", "capacity": 10}, adm)["id"]
    sid = api("/users", {"email": "s@v.test", "password": "Password123", "full_name": "Student Ahead", "role": "student", "phone": "7771234"}, adm)["id"]
    eid = api("/enrollments", {"student_id": sid, "batch_id": b}, adm)["id"]
    api("/fees/pay-months", {"enrollment_id": eid, "months": f"{old},{nxt}", "method": "cash", "paid_on": now.date().isoformat()}, adm)
    with sync_playwright() as p:
        br = p.chromium.launch()
        for w in (390, 1280):
            ctx = br.new_context(viewport={"width": w, "height": 900}); pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append(str(e)))
            e2e_shim.login(pg, BASE, "admin@v.test", "AdminPass123", db=DB)
            pg.goto(BASE + "/#fees"); pg.wait_for_selector("[data-tabs=fees]"); pg.click(e2e_shim.subtab("fees", "record")); pg.wait_for_selector("#fxrf")
            check(pg.locator("#fxrf_s").input_value() == "all", f"'All months with invoices' is the default ({w})")
            heads = [x.strip() for x in pg.locator("table.fg thead th").all_text_contents()]
            check(lab(nxt) in heads and lab(old) in heads, f"Grid shows {lab(old)} to {lab(nxt)} ({w}): {heads}")
            opts = pg.locator("#fxrf_m option").all_inner_texts()
            check(lab(nxt) in opts and lab(old) in opts, f"Fee month list has every invoiced month ({w})")
            pg.screenshot(path=os.path.join(OUT, f"v0872-record-{w}.png"), full_page=True)
            pg.select_option("#fxrf_s", "3"); pg.click("#fxrf button.alt"); pg.wait_for_timeout(700)
            heads = [x.strip() for x in pg.locator("table.fg thead th").all_text_contents()]
            check(heads[-1] == lab(nxt) and len(heads) == 4, f"Last 3 months ends at {lab(nxt)} ({w}): {heads}")
            pg.select_option("#fxrf_m", nxt); pg.click("#fxrf button.alt"); pg.wait_for_timeout(700)
            check(lab(nxt) in pg.locator("main").inner_text(), f"Choosing {lab(nxt)} alone works ({w})")
            ctx.close()
        br.close()
finally:
    srv.terminate()
check(not [e for e in errors if "Error" in e or "error" in e], "No page errors")
print("ALL PASS" if not errors else f"{len(errors)} FAILED: {errors}")
sys.exit(1 if errors else 0)
