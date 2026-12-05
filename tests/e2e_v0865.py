"""Optional browser test, v0.8.65: Admissions -> By course and batch: counts, seats, WhatsApp seat offer (opens wa.me and is logged), moving a
waitlisted applicant to another batch, Review from the table, Excel. At 390 px and 1280 px. Run: python tests/e2e_v0865.py"""
import os, sys, time, subprocess, tempfile, json, sqlite3, urllib.request
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import e2e_shim  # noqa: F401
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(); DB = os.path.join(tmp, "v.db")
env = dict(os.environ, DATABASE_PATH=DB, ADMIN_EMAIL="admin@v.test", ADMIN_PASSWORD="AdminPass123", PORT="5099", SECRET_KEY="w" * 32, SEED_DEMO="0")
subprocess.run([sys.executable, "seed.py"], cwd=ROOT, env=env, check=True, capture_output=True)
def sql(q, a=()):
    c = sqlite3.connect(DB)
    try: r = c.execute(q, a).fetchall(); c.commit(); return r
    finally: c.close()
sql("UPDATE users SET must_change_password=0")
srv = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(2)
BASE = "http://127.0.0.1:5099"; errors = []
OUT = os.environ.get("E2E_SHOTS") or tempfile.gettempdir()
def check(ok, m):
    print("PASS" if ok else "FAIL", m)
    if not ok: errors.append(m)
def api(path, body=None, tok=None, method=None):
    r = urllib.request.Request(BASE + "/api" + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                               headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    return json.load(urllib.request.urlopen(r))
try:
    adm = api("/auth/login", {"login": "admin@v.test", "password": "AdminPass123"})["token"]
    co = api("/courses", {"name": "Quran E2E", "code": "QE1", "monthly_fee_mvr": 350, "registration_fee_mvr": 200, "status": "open"}, adm)["id"]
    b1 = api("/batches", {"course_id": co, "code": "B1", "capacity": 10, "days": "Sun,Tue", "start_time": "16:00"}, adm)["id"]
    b2 = api("/batches", {"course_id": co, "code": "B2", "capacity": 10, "days": "Mon,Wed", "start_time": "09:00"}, adm)["id"]
    for i, (st, b) in enumerate((("waitlist", b1), ("waitlist", b1), ("pending", b1), ("approved", b2))):
        sql("INSERT INTO applications(ref,full_name,date_of_birth,phone,email,course_id,batch_id,status) VALUES(?,?,?,?,?,?,?,?)",
            (f"R{i}", f"Applicant {i}", "1995-01-01", "7771111", f"r{i}@v.test", co, b, st))
    with sync_playwright() as p:
        br = p.chromium.launch()
        for w in (390, 1280):
            ctx = br.new_context(viewport={"width": w, "height": 900}, accept_downloads=True); pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append(str(e)))
            ctx.route("https://wa.me/**", lambda r: r.fulfill(status=200, body="whatsapp"))   # no internet here: answer wa.me locally
            e2e_shim.login(pg, BASE, "admin@v.test", "AdminPass123", db=DB)
            pg.goto(BASE + "/#admissions"); pg.wait_for_selector("[data-do=apMode][data-m=board]"); pg.click("[data-do=apMode][data-m=board]"); pg.wait_for_selector(".apb-g")
            txt = pg.locator("main").inner_text()
            check("Waitlist 2" in txt and "Pending 1" in txt and "Approved 1" in txt, f"Counts by status per course ({w})")
            check("0 of 10 seats taken" in txt and "10 seats left" in txt, f"Seats per batch ({w})")
            check(pg.locator(".apb-g").count() == 2, f"One group per batch ({w})")
            pg.screenshot(path=os.path.join(OUT, f"v0865-board-{w}.png"), full_page=True)
            # WhatsApp: opens wa.me with the message and records the contact
            aid = sql("SELECT id FROM applications WHERE ref='R0'")[0][0]
            with ctx.expect_page() as newp: pg.click(f"[data-do=apbWa][data-id='{aid}'][data-to=applicant]")
            url = newp.value.url; newp.value.close()
            check(url.startswith("https://wa.me/9607771111?text=") and "MVR%20200" in url, f"WhatsApp opens for the applicant with the message ({w}): {url[:60]}")
            pg.wait_for_selector(f"text=WhatsApp opened")
            check(sql("SELECT contact_count FROM applications WHERE id=?", (aid,))[0][0] == (1 if w == 390 else 2), f"Contact recorded ({w})")
            pg.locator(f"[data-do=apbWa][data-id='{aid}']").locator("xpath=..").locator("summary").click()
            check("registration fee of MVR 200" in pg.locator("main").inner_text(), f"Message shown on the page ({w})")
            # move a waitlisted applicant to B2 and save
            a1 = sql("SELECT id FROM applications WHERE ref='R1'")[0][0]
            target = b2 if w == 390 else b1
            pg.select_option(f"#apbb_{a1}", str(target)); pg.click(f"[data-do=apbMove][data-id='{a1}']"); pg.wait_for_selector("text=Moved to")
            check(sql("SELECT batch_id FROM applications WHERE id=?", (a1,))[0][0] == target, f"Batch changed and saved ({w})")
            pg.wait_for_timeout(400)
            grp = pg.locator(".apb-g", has_text="Batch " + ("B2" if w == 390 else "B1"))
            check("Applicant 1" in grp.inner_text(), f"Applicant now listed under the new batch ({w})")
            with pg.expect_download() as dl: pg.click("[data-do=apbXlsx]")
            check(dl.value.suggested_filename.endswith(".xlsx"), f"Excel download ({w})")
            # review from the table, then back to the table
            pg.click(f"[data-do=apbReview][data-id='{a1}']"); pg.wait_for_selector("[data-detail]")
            check("Applicant 1" in pg.locator("[data-detail] h2").inner_text(), f"Review opens the application ({w})")
            pg.click("[data-do=apBack]"); pg.wait_for_selector(".apb-g")
            check(True, f"Back returns to the table ({w})")
            sw = pg.evaluate("document.documentElement.scrollWidth"); check(sw <= w + 1, f"No sideways scrolling of the page ({w}): {sw}")
            ctx.close()
        br.close()
finally:
    srv.terminate()
print("FAILURES:", errors) if errors else print("ALL PASS")
