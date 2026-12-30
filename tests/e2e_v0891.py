"""Optional browser test, v0.8.91: a teacher joins the final test of their own class (390 px and 1280 px) while the invigilator is there: sees the student
live, the student hears the teacher and reads who wrote; no buttons for time, ending or removing. Run: python tests/e2e_v0891.py"""
import os, sys, time, subprocess, tempfile, json, sqlite3, urllib.request, datetime as dt
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import e2e_shim
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(); DB = os.path.join(tmp, "v.db")
env = dict(os.environ, DATABASE_PATH=DB, ADMIN_EMAIL="admin@v.test", ADMIN_PASSWORD="AdminPass123", PORT="5099", SECRET_KEY="v" * 32, SEED_DEMO="0")
subprocess.run([sys.executable, "seed.py"], cwd=ROOT, env=env, check=True, capture_output=True)
def sql(q, a=()):
    c = sqlite3.connect(DB, timeout=20)
    try: r = c.execute(q, a).fetchall(); c.commit(); return r
    finally: c.close()
srv = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(2)
BASE = "http://127.0.0.1:5099"; errors = []
OUT = os.environ.get("E2E_SHOTS") or tempfile.gettempdir()
MVT = dt.timezone(dt.timedelta(hours=5)); FORM = "https://test-form.example.com/exam"
def check(ok, m):
    print("PASS" if ok else "FAIL", m, flush=True)
    if not ok: errors.append(m)
def api(path, body=None, tok=None, method=None):
    r = urllib.request.Request(BASE + "/api" + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                               headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    return json.load(urllib.request.urlopen(r))
def until(fn, ms=20000):
    end = time.time() + ms / 1000
    while time.time() < end:
        if fn(): return True
        PG.wait_for_timeout(250)
    return False
def move(tid, minutes):   # the test starts this many minutes from now
    sql("UPDATE final_tests SET starts_at=? WHERE id=?", ((dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S"), tid))
try:
    sql("UPDATE users SET must_change_password=0")
    adm = api("/auth/login", {"login": "admin@v.test", "password": "AdminPass123"})["token"]
    mk = lambda e, n, role: api("/users", {"email": e, "password": "Password123", "full_name": n, "role": role, "phone": "7771234"}, adm)["id"]
    te, inv, sid = mk("te@v.test", "Ustaz Ali", "teacher"), mk("inv@v.test", "Ms Invigilator", "invigilator"), mk("st@v.test", "Aishath Nadha", "student")
    course = api("/courses", {"name": "Arabic", "status": "open"}, adm)["id"]
    batch = api("/batches", {"course_id": course, "code": "AL1", "capacity": 20, "status": "running", "teacher_id": te}, adm)["id"]
    api("/enrollments", {"student_id": sid, "batch_id": batch}, adm)
    st = dt.datetime.now(MVT) + dt.timedelta(minutes=30)
    tid = api("/final-tests", {"batch_id": batch, "title": "Final test", "test_url": FORM, "date": st.strftime("%Y-%m-%d"), "time": st.strftime("%H:%M"), "mic": True, "uploads": False, "invigilator_ids": [inv]}, adm)["id"]
    api(f"/final-tests/{tid}/access", {"student_ids": [sid], "on": True}, adm); move(tid, -1); sql("UPDATE users SET must_change_password=0")
    with sync_playwright() as p:
        br = p.chromium.launch(args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required"], executable_path=os.environ.get("E2E_CHROME"))
        def person(who, w):
            cx = br.new_context(viewport={"width": w, "height": 900}, permissions=["camera", "microphone"])
            cx.route("https://test-form.example.com/**", lambda r: r.fulfill(content_type="text/html", body="<h1>Arabic final test</h1>"))
            pg = cx.new_page(); pg.on("pageerror", lambda e: errors.append(f"{who}: {e}"))
            pg.on("response", lambda r: errors.append(f"{who}: {r.status} {r.url}") if r.status >= 500 or (r.status in (403, 404) and "/api/" in r.url) else None)
            e2e_shim.login(pg, BASE, who, "Password123", db=DB); return pg
        S = person("st@v.test", 390); S.goto(BASE + "/#final_test"); S.click("[data-do=ftEnter]"); S.wait_for_selector(".ft-rbox li"); check("your teacher" in S.inner_text(".ft-prev"), "The student is told that the teacher can see them too")
        S.check("#ft_ok"); S.click("[data-ft=cam]"); S.wait_for_selector("[data-ft=go]:enabled"); S.click("[data-ft=go]"); S.wait_for_selector("iframe")
        I = PG = person("inv@v.test", 1280); I.click("[data-do=ftWatch]"); live = lambda P: P.locator(".ft-tile .ft-badge.on").count() == 1
        check(until(lambda: live(I), 40000), "The invigilator sees the student live"); check(I.locator("[data-ft=end]:visible").count() == 1 and I.locator("[data-ft=rm]").count() == 1, "The invigilator keeps the buttons to run the test")
        for w in (390, 1280):
            T = PG = person("te@v.test", w); T.goto(BASE + "/#classroom"); T.wait_for_selector("[data-tabs=classroom]"); T.click(e2e_shim.subtab("classroom", "final_test")); T.wait_for_selector("[data-do=ftWatch]")
            T.screenshot(path=os.path.join(OUT, f"v0891-tab-{w}.png"), full_page=True); T.click("[data-do=ftWatch]")
            check(until(lambda: live(T), 40000), f"{w}: the teacher sees the student live"); check(live(I), f"{w}: the invigilator still does")
            check(T.locator("[data-ft=end],[data-ft=time],[data-ft=time1],[data-ft=rm],[data-ft=let]").count() == 0, f"{w}: no buttons for time, ending or removing")
            check(T.evaluate("document.documentElement.scrollWidth<=innerWidth"), f"{w}: nothing scrolls sideways")
            hears = lambda: S.evaluate("(()=>{const a=document.querySelector('.ft-voice');return !!a.srcObject&&a.srcObject.getAudioTracks().some(t=>!t.muted)&&!a.paused})()")
            T.click("[data-ft=say1]"); check(until(hears), f"{w}: the student hears the teacher"); T.click("[data-ft=say1]"); T.click("[data-ft=talk]"); T.wait_for_selector("[data-ft=talk][aria-pressed=true]"); T.click("[data-ft=talk]")
            T.click("[data-ft=to]"); T.fill("#ft_msg", f"Look at question {w}"); T.keyboard.press("Enter")
            check(until(lambda: f"Ustaz Ali · Teacher: Look at question {w}" in S.inner_text(".ft-say")), f"{w}: the message arrives with the teacher's name"); check(until(lambda: f"question {w}" in (I.text_content(".ft-msgs") or "")), f"{w}: the invigilator sees it too")
            T.click(".ft-ch button"); T.screenshot(path=os.path.join(OUT, f"v0891-room-{w}.png")); S.screenshot(path=os.path.join(OUT, f"v0891-student-{w}.png"))
            T.click("[data-ft=x]"); T.click("dialog[open] button[value=ok]"); T.wait_for_selector("#ftroom", state="detached"); T.context.close(); PG = I
            check(S.locator("iframe").count() == 1 and live(I), f"{w}: the teacher leaves, the test goes on")
        br.close()
finally:
    srv.terminate()
print("\n" + ("ALL PASS" if not errors else "FAILURES:\n" + "\n".join(errors)))
sys.exit(1 if errors else 0)
