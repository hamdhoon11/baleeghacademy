"""Optional browser test, v0.8.69: Admissions -> Review -> "Correct details" saves for an adult applicant (no guardian boxes on the form;
before the fix this showed "Cannot read properties of null (reading 'value')") and still saves guardian details for a minor.
At 390 px and 1280 px. Run: python tests/e2e_v0869.py"""
import os, sys, time, subprocess, tempfile, json, sqlite3, urllib.request
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import e2e_shim  # noqa: F401
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(); DB = os.path.join(tmp, "v.db")
env = dict(os.environ, DATABASE_PATH=DB, ADMIN_EMAIL="admin@v.test", ADMIN_PASSWORD="AdminPass123", PORT="5098", SECRET_KEY="w" * 32, SEED_DEMO="0")
subprocess.run([sys.executable, "seed.py"], cwd=ROOT, env=env, check=True, capture_output=True)
def sql(q, a=()):
    c = sqlite3.connect(DB)
    try: r = c.execute(q, a).fetchall(); c.commit(); return r
    finally: c.close()
sql("UPDATE users SET must_change_password=0")
srv = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(2)
BASE = "http://127.0.0.1:5098"; errors = []
def check(ok, m):
    print("PASS" if ok else "FAIL", m)
    if not ok: errors.append(m)
def api(path, body=None, tok=None, method=None):
    r = urllib.request.Request(BASE + "/api" + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                               headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    return json.load(urllib.request.urlopen(r))
try:
    adm = api("/auth/login", {"login": "admin@v.test", "password": "AdminPass123"})["token"]
    co = api("/courses", {"name": "Dhivehi E2E", "code": "DV1", "monthly_fee_mvr": 350, "registration_fee_mvr": 0, "status": "open"}, adm)["id"]
    b1 = api("/batches", {"course_id": co, "code": "001", "capacity": 10, "days": "Sun,Tue", "start_time": "16:00"}, adm)["id"]
    sql("INSERT INTO applications(ref,full_name,date_of_birth,is_minor,phone,email,island,course_id,batch_id,status) VALUES(?,?,?,?,?,?,?,?,?,?)",
        ("AD1", "Adult Applicant", "1998-05-18", 0, "+63 9760078437", "adult@v.test", "Baa Atoll", co, b1, "pending"))
    sql("INSERT INTO applications(ref,full_name,date_of_birth,is_minor,phone,email,course_id,batch_id,status,guardian_name,guardian_relationship,guardian_phone) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", ("MN1", "Minor Applicant", "2015-03-03", 1, "7772222", "minor@v.test", co, b1, "pending", "Old Guardian", "Mother", "7773333"))
    adult = sql("SELECT id FROM applications WHERE ref='AD1'")[0][0]; minor = sql("SELECT id FROM applications WHERE ref='MN1'")[0][0]
    with sync_playwright() as p:
        br = p.chromium.launch()
        for w in (390, 1280):
            ctx = br.new_context(viewport={"width": w, "height": 900}); pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append(str(e)))
            e2e_shim.login(pg, BASE, "admin@v.test", "AdminPass123", db=DB)
            # adult: no guardian boxes; saving must work
            pg.goto(BASE + "/#admissions"); pg.evaluate(f"go({{sel: {adult}, result: null}})"); pg.wait_for_selector("#fa_n")
            check(pg.locator("#fa_gn").count() == 0, f"Adult: no guardian boxes ({w})")
            pg.fill("#fa_g", f"Grade {w}"); pg.click("#fa button")
            pg.wait_for_timeout(1200)
            txt = pg.locator("main").inner_text()
            check("Cannot read properties of null" not in txt, f"Adult: no null error on save ({w})")
            check(sql("SELECT grade FROM applications WHERE id=?", (adult,))[0][0] == f"Grade {w}", f"Adult: change saved ({w})")
            # minor: guardian boxes shown and saved
            pg.evaluate(f"go({{sel: {minor}, result: null}})"); pg.wait_for_selector("#fa_gn")
            pg.fill("#fa_gn", f"New Guardian {w}"); pg.click("#fa button"); pg.wait_for_timeout(1200)
            check(sql("SELECT guardian_name FROM applications WHERE id=?", (minor,))[0][0] == f"New Guardian {w}", f"Minor: guardian saved ({w})")
            ctx.close()
        br.close()
finally:
    srv.terminate()
js = [e for e in errors if "properties of null" in e]
check(not js, "No page errors")
print("ALL PASS" if not errors else f"{len(errors)} FAILED: {errors}")
sys.exit(1 if errors else 0)
