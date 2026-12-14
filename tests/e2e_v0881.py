"""Optional browser test, v0.8.81: Fees -> Record payment lists payments marked paid without a slip; a slip is attached later (one payment,
then one slip for two ticked payments); "No slip needed" takes one off the list; the grid and the payment list show what is missing.
At 390 px and 1280 px. Run: python tests/e2e_v0881.py"""
import os, sys, time, subprocess, tempfile, json, sqlite3, urllib.request
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import e2e_shim  # noqa: F401
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(); DB = os.path.join(tmp, "v.db")
env = dict(os.environ, DATABASE_PATH=DB, ADMIN_EMAIL="admin@v.test", ADMIN_PASSWORD="AdminPass123", PORT="5097", SECRET_KEY="v" * 32, SEED_DEMO="0")
subprocess.run([sys.executable, "seed.py"], cwd=ROOT, env=env, check=True, capture_output=True)
def sql(q, a=()):
    c = sqlite3.connect(DB)
    try: r = c.execute(q, a).fetchall(); c.commit(); return r
    finally: c.close()
srv = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(2)
BASE = "http://127.0.0.1:5097"; errors = []
OUT = os.environ.get("E2E_SHOTS") or tempfile.gettempdir()
PDF = os.path.join(tmp, "slip.pdf"); open(PDF, "wb").write(b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n")
def check(ok, m):
    print("PASS" if ok else "FAIL", m)
    if not ok: errors.append(m)
def api(path, body=None, tok=None, method=None):
    r = urllib.request.Request(BASE + "/api" + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                               headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    return json.load(urllib.request.urlopen(r))
def mark_paid(tok, iid):   # JSON works too (no file)
    return api("/payments/mark-paid", {"invoice_ids": str(iid), "method": "bank_transfer"}, tok)
try:
    sql("UPDATE users SET must_change_password=0")
    adm = api("/auth/login", {"login": "admin@v.test", "password": "AdminPass123"})["token"]
    t1 = api("/users", {"email": "t@v.test", "password": "Password123", "full_name": "Teacher T", "role": "teacher", "phone": "7771111"}, adm)["id"]
    course = api("/courses", {"name": "Arabic", "monthly_fee_mvr": 500, "status": "open"}, adm)["id"]
    batch = api("/batches", {"course_id": course, "code": "A1", "teacher_id": t1, "capacity": 9, "days": "Wed", "start_time": "16:00"}, adm)["id"]
    with sync_playwright() as p:
        br = p.chromium.launch()
        for w in (390, 1280):
            sid = api("/users", {"email": f"s{w}@v.test", "password": "Password123", "full_name": f"Student {w}", "role": "student", "phone": "7772222"}, adm)["id"]
            api("/enrollments", {"student_id": sid, "batch_id": batch, "start_date": time.strftime("%Y-%m-01", time.localtime(time.time() - 100 * 86400))}, adm)
            invs = sorted(api(f"/invoices?student_id={sid}&status=all", None, adm), key=lambda i: i["period"])
            check(len(invs) >= 4, f"Student {w} has 4 or more invoices")
            for i in invs[:3]: mark_paid(adm, i["id"])          # three months marked paid, no slip
            P = br.new_context(viewport={"width": w, "height": 900}).new_page(); P.on("pageerror", lambda e: errors.append(str(e)))
            e2e_shim.login(P, BASE, "admin@v.test", "AdminPass123", db=DB)
            P.goto(BASE + "/#fees"); P.wait_for_selector("[data-tabs=fees]"); P.click("[data-tabs=fees] [data-key=record]"); P.wait_for_selector("#fx_ns")
            rows = P.locator(f"#fx_ns .cl:has-text('Student {w}')")
            check(rows.count() == 3, f"The three payments without a slip are listed ({w})")
            check(P.locator(".fg .gns").count() >= 3, f"The grid marks paid months without a slip ({w})")
            check(P.locator(f".cl:has-text('Student {w}') .tag:has-text('Slip not uploaded')").count() >= 3, f"The payment list says 'Slip not uploaded' ({w})")
            P.screenshot(path=os.path.join(OUT, f"v0881-list-{w}.png"), full_page=True)
            # attach one slip later
            rows.first.locator("[data-do=fxSlipLater]").click(); P.wait_for_selector("dialog.dlg[open] input[type=file]")
            P.set_input_files("dialog.dlg[open] input[type=file]", PDF); P.click("dialog.dlg[open] button[value=ok]")
            P.wait_for_selector("text=Slip attached to 1 payment"); P.wait_for_selector("#fx_ns")
            check(P.locator(f"#fx_ns .cl:has-text('Student {w}')").count() == 2, f"After attaching, two are left ({w})")
            # one slip for the other two, ticked
            P.locator(f"#fx_ns .cl:has-text('Student {w}') .nschk").nth(0).check(); P.locator(f"#fx_ns .cl:has-text('Student {w}') .nschk").nth(1).check()
            check(P.is_enabled("#fxns_bulk") and "(2)" in P.inner_text("#fxns_bulk"), f"The bulk button counts the ticked payments ({w})")
            P.click("#fxns_bulk"); P.wait_for_selector("dialog.dlg[open] input[type=file]")
            P.set_input_files("dialog.dlg[open] input[type=file]", PDF); P.click("dialog.dlg[open] button[value=ok]")
            P.wait_for_selector("text=Slip attached to 2 payment"); P.wait_for_selector("#fx_ns")
            check(P.locator(f"#fx_ns .cl:has-text('Student {w}')").count() == 0, f"All attached: none left for this student ({w})")
            check(P.locator(f".cl:has-text('Student {w}') [data-do=fxView]").count() >= 3, f"The payments now have View slip ({w})")
            # one more without a slip, then "No slip needed"
            nxt = [i for i in sorted(api(f"/invoices?student_id={sid}&status=all", None, adm), key=lambda i: i["period"]) if i["balance"] > 0]
            if nxt:
                mark_paid(adm, nxt[0]["id"]); P.reload(); P.wait_for_selector("[data-tabs=fees]"); P.click("[data-tabs=fees] [data-key=record]"); P.wait_for_selector("#fx_ns")
                P.locator(f"#fx_ns .cl:has-text('Student {w}') [data-do=fxNoSlip]").click(); e2e_shim.dialog(P, "Paid by cheque")
                P.wait_for_selector("text=Taken off the list"); P.wait_for_selector("#fx_ns")
                check(P.locator(f"#fx_ns .cl:has-text('Student {w}')").count() == 0, f"'No slip needed' takes it off the list ({w})")
                check(P.locator("text=No slip needed: Paid by cheque").count() >= 1, f"The payment shows why it has no slip ({w})")
            P.screenshot(path=os.path.join(OUT, f"v0881-done-{w}.png"), full_page=True)
            P.context.close()
        br.close()
finally:
    srv.terminate()
print("\n" + ("ALL PASS" if not errors else "FAILURES:\n" + "\n".join(errors)))
sys.exit(1 if errors else 0)
