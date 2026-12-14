"""Optional browser test, v0.8.77: an office admin limited to Fees and Finance voids an invoice: it waits for approval (green notice,
"Waiting for approval" tag, Cancel in the waiting panel). A full admin sees the notice in Fees, opens Activity log -> Deletions and voids,
approves it, sees it in the trail and downloads the void report. At 390 px (office) and 1280 px (full admin). Run: python tests/e2e_v0877.py"""
import os, sys, time, subprocess, tempfile, json, sqlite3, urllib.request
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import e2e_shim  # noqa: F401
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(); DB = os.path.join(tmp, "v.db")
env = dict(os.environ, DATABASE_PATH=DB, ADMIN_EMAIL="admin@v.test", ADMIN_PASSWORD="AdminPass123", PORT="5094", SECRET_KEY="w" * 32, SEED_DEMO="0")
subprocess.run([sys.executable, "seed.py"], cwd=ROOT, env=env, check=True, capture_output=True)
def sql(q, a=()):
    c = sqlite3.connect(DB)
    try: r = c.execute(q, a).fetchall(); c.commit(); return r
    finally: c.close()
sql("UPDATE users SET must_change_password=0")
srv = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(2)
BASE = "http://127.0.0.1:5094"; errors = []
OUT = os.environ.get("E2E_SHOTS") or tempfile.gettempdir()
def check(ok, m):
    print("PASS" if ok else "FAIL", m)
    if not ok: errors.append(m)
def api(path, body=None, tok=None, method=None):
    r = urllib.request.Request(BASE + "/api" + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                               headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    return json.load(urllib.request.urlopen(r))
def page(br, w, who, pw):
    pg = br.new_context(viewport={"width": w, "height": 900}, accept_downloads=True).new_page(); pg.on("pageerror", lambda e: errors.append(str(e)))
    e2e_shim.login(pg, BASE, who, pw, db=DB); return pg
try:
    adm = api("/auth/login", {"login": "admin@v.test", "password": "AdminPass123"})["token"]
    lim = api("/users", {"email": "office@v.test", "password": "Password123", "full_name": "Office Mariyam", "role": "admin", "phone": "7771234"}, adm)["id"]
    api(f"/users/{lim}", {"permissions": ["fees", "finance"]}, adm, method="PATCH")
    sid = api("/users", {"email": "s@v.test", "password": "Password123", "full_name": "Student Aisha", "role": "student", "phone": "7771234"}, adm)["id"]
    sql("UPDATE users SET must_change_password=0")
    co = api("/courses", {"name": "Quran", "monthly_fee_mvr": 300, "registration_fee_mvr": 0, "status": "open"}, adm)["id"]
    b = api("/batches", {"course_id": co, "code": "Q1", "capacity": 9}, adm)["id"]
    api("/enrollments", {"student_id": sid, "batch_id": b}, adm)
    iid = sql("SELECT id FROM invoices WHERE student_id=?", (sid,))[0][0]
    with sync_playwright() as p:
        br = p.chromium.launch()
        # ---- office admin (limited) at 390: voids, it waits ----
        op = page(br, 390, "office@v.test", "Password123")
        op.goto(BASE + "/#fees"); op.wait_for_selector("[data-tabs=fees]"); op.click(e2e_shim.subtab("fees", "invoices"))
        op.wait_for_selector(f"[data-do=fxVoid][data-id='{iid}']"); op.click(f"[data-do=fxVoid][data-id='{iid}']")
        d = op.locator("dialog[open]"); d.wait_for(); d.locator("textarea").fill("Charged twice"); d.locator("button.btn:not(.alt)").last.click()
        op.wait_for_timeout(1200)
        txt = op.locator("body").inner_text()
        check("Sent to a full admin for approval" in txt, "Office: told it was sent for approval")
        check(sql("SELECT status FROM invoices WHERE id=?", (iid,)) == [("unpaid",)], "Office: the invoice is unchanged")
        check(op.locator(".cl", has_text="Student Aisha").locator(".tag", has_text="Waiting for approval").count() >= 1, "Office: invoice tagged Waiting for approval")
        check(op.locator("h2", has_text="Waiting for a full admin").count() == 1 and op.locator("[data-do=rmCancel]").count() == 1, "Office: waiting panel with Cancel")
        op.screenshot(path=os.path.join(OUT, "v0877-office-390.png"), full_page=True)
        # ---- full admin at 1280 ----
        ap = page(br, 1280, "admin@v.test", "AdminPass123")
        ap.goto(BASE + "/#fees"); ap.wait_for_selector("[data-do=rmOpen]")
        check("1 voids or deletions are waiting" in ap.locator("main").inner_text(), "Full admin: notice in Fees")
        ap.click("[data-do=rmOpen]"); ap.wait_for_selector("[data-do=rmApprove]")
        check("Charged twice" in ap.locator("main").inner_text() and "Office Mariyam" in ap.locator("main").inner_text(), "Full admin: sees the request, reason and who asked")
        ap.click("[data-do=rmApprove]"); d = ap.locator("dialog[open]"); d.wait_for(); d.locator("textarea").fill("Checked with the bank"); d.locator("button.btn:not(.alt)").last.click()
        ap.wait_for_timeout(1500)
        check(sql("SELECT status FROM invoices WHERE id=?", (iid,)) == [("void",)], "Full admin: approved, the invoice is void")
        row = ap.locator("table tbody tr", has_text="Invoice voided")
        check(row.count() == 1 and "Approved" in row.inner_text() and "Office Mariyam" in row.inner_text(), "Trail: one line, approved, asked by the office admin")
        ap.screenshot(path=os.path.join(OUT, "v0877-trail-1280.png"), full_page=True)
        with ap.expect_download() as dl: ap.click("[data-do=rmPdf]")
        pdf = open(dl.value.path(), "rb").read()
        check(pdf.startswith(b"%PDF") and dl.value.suggested_filename.endswith(".pdf"), "Void report PDF downloaded")
        ap.click(e2e_shim.subtab("al", "log")); ap.wait_for_selector("#fal")
        check(ap.locator("#fal").count() == 1, "Activity log tab still works")
        ap.context.close(); op.context.close(); br.close()
finally:
    srv.terminate()
check(not errors or all("FAIL" not in e for e in errors), "No page errors")
print("ALL PASS" if not errors else f"{len(errors)} FAILED: {errors}")
sys.exit(1 if errors else 0)
