"""Optional browser test, v0.8.67: Fees -> Record payment -> Pay for months (tick months with no invoice yet, total, record) and Move a payment
to another month. At 390 px and 1280 px. Run: python tests/e2e_v0867.py"""
import os, sys, time, subprocess, tempfile, json, sqlite3, urllib.request
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import e2e_shim  # noqa: F401
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(); DB = os.path.join(tmp, "v.db")
env = dict(os.environ, DATABASE_PATH=DB, ADMIN_EMAIL="admin@v.test", ADMIN_PASSWORD="AdminPass123", PORT="5096", SECRET_KEY="y" * 32, SEED_DEMO="0")
subprocess.run([sys.executable, "seed.py"], cwd=ROOT, env=env, check=True, capture_output=True)
def sql(q, a=()):
    c = sqlite3.connect(DB)
    try: r = c.execute(q, a).fetchall(); c.commit(); return r
    finally: c.close()
sql("UPDATE users SET must_change_password=0")
srv = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(2)
BASE = "http://127.0.0.1:5096"; errors = []
OUT = os.environ.get("E2E_SHOTS") or tempfile.gettempdir()
def check(ok, m):
    print("PASS" if ok else "FAIL", m)
    if not ok: errors.append(m)
def api(path, body=None, tok=None):
    r = urllib.request.Request(BASE + "/api" + path, data=json.dumps(body).encode() if body is not None else None,
                               headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    return json.load(urllib.request.urlopen(r))
shift = lambda p, n: f"{(int(p[:4]) * 12 + int(p[5:]) - 1 + n) // 12:04d}-{(int(p[:4]) * 12 + int(p[5:]) - 1 + n) % 12 + 1:02d}"
try:
    adm = api("/auth/login", {"login": "admin@v.test", "password": "AdminPass123"})["token"]
    co = api("/courses", {"name": "Months E2E", "code": "ME1", "monthly_fee_mvr": 350, "status": "open"}, adm)["id"]
    b = api("/batches", {"course_id": co, "code": "M1", "capacity": 9}, adm)["id"]
    sids = {}
    for n in ("Student A", "Student B"):
        sids[n] = api("/users", {"email": n.replace(" ", "").lower() + "@v.test", "password": "Password123", "full_name": n, "role": "student", "phone": "7771234"}, adm)["id"]
        api("/enrollments", {"student_id": sids[n], "batch_id": b}, adm)
    this = sql("SELECT MAX(period) FROM invoices")[0][0]
    with sync_playwright() as p:
        br = p.chromium.launch()
        for w in (390, 1280):
            who = "Student A" if w == 390 else "Student B"
            pg = br.new_context(viewport={"width": w, "height": 900}).new_page(); pg.on("pageerror", lambda e: errors.append(str(e)))
            e2e_shim.login(pg, BASE, "admin@v.test", "AdminPass123", db=DB)
            pg.goto(BASE + "/#fees"); pg.wait_for_selector("[data-tabs=fees]"); pg.click("[data-tabs=fees] [data-key=record]"); pg.wait_for_selector("#pm_s")
            pg.select_option("#pm_s", str(sids[who])); pg.wait_for_selector("#pm_f")
            m1, m2 = shift(this, -2), shift(this, -1)
            check(pg.locator(f".pmm.none input[value='{m1}']").count() == 1, f"A month with no invoice can be ticked ({w})")
            pg.check(f".pmchk[value='{m1}']"); pg.check(f".pmchk[value='{m2}']")
            check(pg.inner_text("#pm_tot") == "MVR 700", f"Total adds up the ticked months ({w}): {pg.inner_text('#pm_tot')}")
            pg.screenshot(path=os.path.join(OUT, f"v0867-pay-{w}.png"), full_page=True)
            pg.fill("#pm_r", "BML-" + str(w)); pg.click("#pm_f button.btn"); pg.wait_for_selector("text=Recorded MVR 700")
            got = sql("SELECT i.period FROM payments p JOIN invoices i ON i.id=p.invoice_id WHERE p.reference=? ORDER BY i.period", ("BML-" + str(w),))
            check([x[0] for x in got] == [m1, m2], f"Paid on the months ticked, not on this month ({w}): {got}")
            pg.wait_for_selector(f".pmm.paid input[value='{m1}']")
            check(pg.locator(f".pmm.paid input[value='{m1}']").is_disabled(), f"Paid months can no longer be ticked ({w})")
            # a payment recorded on this month, moved to the month before the ones above
            inv = sql("SELECT id FROM invoices WHERE student_id=? AND period=?", (sids[who], this))[0][0]
            pid = api("/payments", {"invoice_id": inv, "amount_mvr": 350, "method": "cash", "paid_on": time.strftime("%Y-%m-%d")}, adm)["payment"]["id"]
            pg.reload(); pg.wait_for_selector("[data-tabs=fees]"); pg.click("[data-tabs=fees] [data-key=record]"); pg.wait_for_selector(f"[data-do=fxMove][data-id='{pid}']"); pg.click(f"[data-do=fxMove][data-id='{pid}']")
            d = pg.locator("dialog[open]"); d.wait_for(); d.locator("input[type=month]").fill(shift(this, -3)); d.locator("button.btn:not(.alt)").last.click()
            pg.wait_for_selector("text=Moved from")
            check(sql("SELECT i.period FROM payments p JOIN invoices i ON i.id=p.invoice_id WHERE p.id=?", (pid,))[0][0] == shift(this, -3), f"Payment moved to its real month ({w})")
            check(sql("SELECT status FROM invoices WHERE id=?", (inv,))[0][0] == "unpaid", f"This month is owed again ({w})")
            sw = pg.evaluate("document.documentElement.scrollWidth"); check(sw <= w + 1, f"No sideways scrolling of the page ({w}): {sw}")
        br.close()
finally:
    srv.terminate()
print("FAILURES:", errors) if errors else print("ALL PASS")
