"""Optional browser test, v0.8.82: the admin sets a batch's last class date, test date and time and ticks "Closed for applications" in the batch
editor; the batch list tags it; the student's Home shows the test next and that classes ended; the timetable shows the test and no classes
after the last date; the apply form no longer offers the batch. At 390 px and 1280 px. Run: python tests/e2e_v0882.py"""
import os, sys, time, subprocess, tempfile, json, sqlite3, urllib.request, datetime as dt
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import e2e_shim  # noqa: F401
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(); DB = os.path.join(tmp, "v.db")
env = dict(os.environ, DATABASE_PATH=DB, ADMIN_EMAIL="admin@v.test", ADMIN_PASSWORD="AdminPass123", PORT="5098", SECRET_KEY="v" * 32, SEED_DEMO="0")
subprocess.run([sys.executable, "seed.py"], cwd=ROOT, env=env, check=True, capture_output=True)
def sql(q, a=()):
    c = sqlite3.connect(DB)
    try: r = c.execute(q, a).fetchall(); c.commit(); return r
    finally: c.close()
srv = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(2)
BASE = "http://127.0.0.1:5098"; errors = []
OUT = os.environ.get("E2E_SHOTS") or tempfile.gettempdir()
today = dt.datetime.now(dt.timezone(dt.timedelta(hours=5))).date()
LAST, TEST = (today - dt.timedelta(days=2)).isoformat(), (today + dt.timedelta(days=3)).isoformat()
def check(ok, m):
    print("PASS" if ok else "FAIL", m)
    if not ok: errors.append(m)
def api(path, body=None, tok=None, method=None):
    r = urllib.request.Request(BASE + "/api" + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                               headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    return json.load(urllib.request.urlopen(r))
try:
    sql("UPDATE users SET must_change_password=0")
    adm = api("/auth/login", {"login": "admin@v.test", "password": "AdminPass123"})["token"]
    t1 = api("/users", {"email": "t@v.test", "password": "Password123", "full_name": "Teacher T", "role": "teacher", "phone": "7771111"}, adm)["id"]
    course = api("/courses", {"name": "Quran Reading", "monthly_fee_mvr": 400, "status": "open"}, adm)["id"]
    with sync_playwright() as p:
        br = p.chromium.launch()
        for w in (390, 1280):
            code = f"Q{w}"
            batch = api("/batches", {"course_id": course, "code": code, "teacher_id": t1, "capacity": 9, "days": "Sun,Mon,Tue,Wed,Thu,Fri,Sat",
                                     "start_time": "16:00", "start_date": "2026-09-01", "status": "running"}, adm)["id"]
            sid = api("/users", {"email": f"s{w}@v.test", "password": "Password123", "full_name": f"Student {w}", "role": "student", "phone": "7772222"}, adm)["id"]
            api("/enrollments", {"student_id": sid, "batch_id": batch, "start_date": "2026-09-05"}, adm)
            sql("UPDATE users SET must_change_password=0")
            # the apply form offers the batch before
            A = br.new_context(viewport={"width": w, "height": 900}).new_page(); A.on("pageerror", lambda e: errors.append(str(e)))
            A.goto(BASE + "/apply.html"); A.wait_for_selector("#course option", state="attached"); A.select_option("#course", str(course))
            check(A.locator(f"#batch option[value='{batch}']").count() == 1, f"The apply form offers {code} before ({w})")
            # admin: batch editor
            P = br.new_context(viewport={"width": w, "height": 900}).new_page(); P.on("pageerror", lambda e: errors.append(str(e)))
            e2e_shim.login(P, BASE, "admin@v.test", "AdminPass123", db=DB)
            P.goto(BASE + "/#batches"); P.wait_for_selector(f"tr:has-text('{code}') [data-do=editB]")
            P.click(f"tr:has-text('{code}') [data-do=editB]"); P.wait_for_selector("#be_ld")
            P.fill("#be_ld", LAST); P.fill("#be_td", TEST); P.fill("#be_tt", "10:00"); P.check("#be_ac")
            P.screenshot(path=os.path.join(OUT, f"v0882-editor-{w}.png"), full_page=True)
            P.click("[data-do=saveB]"); P.wait_for_selector(f"tr:has-text('{code}') .tag:has-text('Closed for applications')")
            b = [x for x in api("/batches", None, adm) if x["id"] == batch][0]
            check((b["last_class_date"], b["test_date"], b["test_time"], b["apply_closed"], b["status"]) == (LAST, TEST, "10:00", 1, "running"),
                  f"The editor saved the dates and the box, status still running ({w})")
            check(P.locator(f"tr:has-text('{code}') .tag:has-text('Classes ended')").count() == 1, f"The batch list says classes ended ({w})")
            P.screenshot(path=os.path.join(OUT, f"v0882-batches-{w}.png"), full_page=True)
            P.context.close()
            # the apply form no longer offers it
            A.reload(); A.wait_for_selector("#course option", state="attached"); A.select_option("#course", str(course))
            check(A.locator(f"#batch option[value='{batch}']").count() == 0, f"The apply form no longer offers {code} ({w})")
            A.context.close()
            # student: Home and timetable
            S = br.new_context(viewport={"width": w, "height": 900}).new_page(); S.on("pageerror", lambda e: errors.append(str(e)))
            e2e_shim.login(S, BASE, f"s{w}@v.test", "Password123", db=DB)
            S.goto(BASE + "/#home"); S.wait_for_selector(".panel.next")
            nxt = S.inner_text(".panel.next")
            check("Next: test" in nxt and TEST in nxt and "10:00" in nxt, f"Home shows the test next ({w})")
            check(f"classes ended on {LAST}" in nxt, f"Home says the classes ended ({w})")
            check("Join" not in nxt, f"No join button for the test ({w})")
            S.screenshot(path=os.path.join(OUT, f"v0882-home-{w}.png"), full_page=True)
            S.goto(BASE + "/#timetable"); S.wait_for_selector(".tt")
            mon = today - dt.timedelta(days=today.weekday())
            if TEST > (mon + dt.timedelta(days=6)).isoformat():   # the test is next week
                S.click("[data-do=ttWeek][data-w='1']"); S.wait_for_selector(f".tt-d[aria-label$='{TEST}']"); mon += dt.timedelta(days=7)
            check(S.locator(".tt-i.test").count() == 1, f"The timetable shows the test ({w})")
            after = [(mon + dt.timedelta(days=i)).isoformat() for i in range(7) if (mon + dt.timedelta(days=i)).isoformat() > LAST]
            n = sum(S.locator(f".tt-d[aria-label$='{d}'] .tt-i:not(.test)").count() for d in after)
            check(n == 0 and after, f"No classes after the last class date ({w})")
            S.screenshot(path=os.path.join(OUT, f"v0882-timetable-{w}.png"), full_page=True)
            S.context.close()
        br.close()
finally:
    srv.terminate()
print("\n" + ("ALL PASS" if not errors else "FAILURES:\n" + "\n".join(errors)))
sys.exit(1 if errors else 0)
