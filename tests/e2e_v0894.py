"""Optional browser test, v0.8.94: voice in the test room, measured as real sound at each person. Teacher and invigilator talk privately (no student hears
it) and to everyone (the other staff hear it too); a student answers with Speak, or without a button when the microphone is always on.
Run: python tests/e2e_v0894.py"""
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
    te, inv, s1, s2 = mk("te@v.test", "Ustaz Ali", "teacher"), mk("inv@v.test", "Ms Invigilator", "invigilator"), mk("s1@v.test", "Aishath Nadha", "student"), mk("s2@v.test", "Binta Saeed", "student")
    course = api("/courses", {"name": "Arabic", "status": "open"}, adm)["id"]
    batch = api("/batches", {"course_id": course, "code": "AL1", "capacity": 20, "status": "running", "teacher_id": te}, adm)["id"]
    for s in (s1, s2): api("/enrollments", {"student_id": s, "batch_id": batch}, adm)
    # the loudest sound in 1.6 s of everything an element of this kind plays now (Chrome's pretend microphone beeps every second); muted or paused = silent
    LEVEL = """async sel => { let max = 0; const cx = window.__ac = window.__ac || new AudioContext(); await cx.resume();
      const el = [...document.querySelectorAll(sel)].filter(e => e.srcObject && !e.muted && !e.paused && e.srcObject.getAudioTracks().length);
      const an = el.flatMap(e => e.srcObject.getAudioTracks().filter(x => x.readyState === "live").map(x => { const a = cx.createAnalyser(); cx.createMediaStreamSource(new MediaStream([x])).connect(a); return a; }));
      const buf = new Float32Array(2048), end = Date.now() + 1600;
      while (Date.now() < end) { for (const a of an) { a.getFloatTimeDomainData(buf); for (const v of buf) max = Math.max(max, Math.abs(v)); } await new Promise(z => setTimeout(z, 25)); }
      return max; }"""
    STUDENT, MATE = ".ft-voice", "#ftroom > audio"
    tile = lambda s: f".ft-tile[data-s='{s}']"
    def hears(P, sel): return until(lambda: P.evaluate(LEVEL, sel) > 0.01, 12000)
    def silent(P, sel): P.wait_for_timeout(1500); return P.evaluate(LEVEL, sel) < 0.001
    with sync_playwright() as p:
        br = p.chromium.launch(args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required"], executable_path=os.environ.get("E2E_CHROME"))
        def person(who, w):
            global PG
            cx = br.new_context(viewport={"width": w, "height": 900}, permissions=["camera", "microphone"])
            cx.route("https://test-form.example.com/**", lambda r: r.fulfill(content_type="text/html", body="<h1>Arabic final test</h1>"))
            pg = PG = cx.new_page(); pg.on("pageerror", lambda e: errors.append(f"{who}: {e}"))
            pg.on("response", lambda r: errors.append(f"{who}: {r.status} {r.url}") if r.status >= 400 and "/api/" in r.url else None)
            e2e_shim.login(pg, BASE, who, "Password123", db=DB); return pg
        wide = lambda P: P.evaluate("document.documentElement.scrollWidth<=innerWidth")
        for mic, w in ((False, 390), (True, 1280)):
            st = dt.datetime.now(MVT) + dt.timedelta(minutes=30); k = f"mic {'always on' if mic else 'off'}, {w}"
            tid = api("/final-tests", {"batch_id": batch, "title": f"Final {w}", "test_url": FORM, "date": st.strftime("%Y-%m-%d"), "time": st.strftime("%H:%M"), "mic": mic, "uploads": False, "invigilator_ids": [inv]}, adm)["id"]
            api(f"/final-tests/{tid}/access", {"student_ids": [s1, s2], "on": True}, adm); move(tid, -1)
            def enter(who):
                P = person(who, w); P.goto(BASE + "/#final_test"); P.click(f"[data-do=ftEnter][data-id='{tid}']"); P.wait_for_selector("#ft_ok")
                if who == "s1@v.test": check(("press Speak to answer" in P.inner_text(".ft-prev")) is (not mic), f"{k}: the rules page says how the microphone is used")
                P.check("#ft_ok"); P.click("[data-ft=cam]"); P.wait_for_selector("[data-ft=go]:enabled"); P.click("[data-ft=go]"); P.wait_for_selector("iframe"); return P
            S, S2 = enter("s1@v.test"), enter("s2@v.test")
            I = person("inv@v.test", w); I.click(f"[data-do=ftWatch][data-id='{tid}']"); I.wait_for_selector(".ft-mates")
            check("No teacher or admin is in the room now." in I.inner_text(".ft-mates"), f"{k}: alone in the room, it says so")
            T = person("te@v.test", w); T.goto(BASE + "/#classroom"); T.wait_for_selector("[data-tabs=classroom]"); T.click(e2e_shim.subtab("classroom", "final_test")); T.click(f"[data-do=ftWatch][data-id='{tid}']")
            check(until(lambda: all(P.locator(".ft-tile .ft-badge.on").count() == 2 for P in (I, T)), 45000), f"{k}: both see both students live")
            ready = "[data-ft=mate]:enabled:has-text('Talk privately')"
            check(until(lambda: I.locator(ready).count() == 1 and T.locator(ready).count() == 1, 30000), f"{k}: teacher and invigilator are connected")
            check("Ustaz Ali" in I.inner_text(".ft-mates") and "Ms Invigilator" in T.inner_text(".ft-mates"), f"{k}: they see each other's names"); check(wide(I) and wide(T), f"{k}: nothing scrolls sideways")
            check(all(silent(P, x) for P, x in ((S, STUDENT), (I, MATE), (T, MATE))), f"{k}: silent before anybody talks")
            # privately, both ways
            T.click("[data-ft=mate]"); check(hears(I, MATE), f"{k}: the invigilator hears the teacher"); check(silent(S, STUDENT) and silent(S2, STUDENT) and S.locator(".ft-call:visible").count() == 0, f"{k}: no student hears the private talk or sees it")
            check("Talking to you" in I.inner_text(".ft-mates"), f"{k}: the invigilator sees who talks to her"); I.screenshot(path=os.path.join(OUT, f"v0894-inv-{w}.png"))
            I.click("[data-ft=mate]:has-text('Answer privately')"); check(hears(T, MATE), f"{k}: the teacher hears her answer"); check(silent(S, STUDENT), f"{k}: still no student hears it"); T.screenshot(path=os.path.join(OUT, f"v0894-teacher-{w}.png"))
            T.click("[data-ft=mate]"); I.click("[data-ft=mate]"); check(silent(I, MATE) and silent(T, MATE), f"{k}: silent again after Stop")
            # to everyone: students and the other staff
            T.click("[data-ft=talk]"); check(hears(S, STUDENT) and hears(S2, STUDENT), f"{k}: everyone: the students hear the teacher"); check(hears(I, MATE), f"{k}: everyone: the invigilator hears the teacher too")
            check("Ustaz Ali is talking to everyone" in S.inner_text(".ft-call"), f"{k}: the student reads who is talking"); check(silent(T, ".ft-tile video"), f"{k}: nobody's answer is open yet")
            S.click("[data-ft=speak]"); check(hears(T, f"{tile(s1)} video"), f"{k}: everyone: a student presses Speak and the teacher hears it"); check(T.locator(f"{tile(s1)} .tag:has-text('Speaking')").count() == 1, f"{k}: the tile shows who is speaking")
            check(silent(T, f"{tile(s2)} video") and silent(I, ".ft-tile video") and S2.evaluate(LEVEL, STUDENT) >= 0, f"{k}: only the one who pressed, and only to the teacher")
            T.click("[data-ft=mate]"); check(silent(S, STUDENT) and hears(I, MATE), f"{k}: from everyone to private: the students no longer hear it"); check(S.evaluate("FT.room.speak") is False and S.evaluate("!FT.room.say"), f"{k}: the student's microphone went off by itself")
            T.click("[data-ft=mate]")
            # one student, by the invigilator
            I.click(f"{tile(s1)} [data-ft=say1]"); check(hears(S, STUDENT), f"{k}: one student hears the invigilator"); check(silent(S2, STUDENT) and silent(T, MATE), f"{k}: the other student and the teacher do not")
            S.wait_for_selector(".ft-call:visible"); S.screenshot(path=os.path.join(OUT, f"v0894-student-{w}.png")); check(wide(S), f"{k}: student: nothing scrolls sideways")
            check(S.locator("[data-ft=speak]:visible").count() == (0 if mic else 1), f"{k}: Speak is there only when it is needed")
            if not mic: check(silent(I, f"{tile(s1)} video"), f"{k}: the microphone is off until the student presses"); S.click("[data-ft=speak]")
            check(hears(I, f"{tile(s1)} video"), f"{k}: the student can answer the invigilator"); check(silent(S2, STUDENT), f"{k}: the other student hears none of it")
            check(sql("SELECT COALESCE(SUM(away_count),0) FROM final_test_students WHERE test_id=?", (tid,))[0][0] == 0, f"{k}: answering does not count as leaving the page")
            # the invigilator's page closes in the middle: the microphone does not stay on
            I.context.close(); PG = S; check(until(lambda: S.locator(".ft-call:visible").count() == 0 and S.evaluate("!FT.room.say && !FT.room.speak"), 40000), f"{k}: she leaves: the student's microphone is off")
            PG = T; check(until(lambda: "not in the room" in T.inner_text(".ft-mates"), 60000), f"{k}: the teacher sees that she left")
            I = person("inv@v.test", w); I.click(f"[data-do=ftWatch][data-id='{tid}']"); PG = T; check(until(lambda: T.locator(ready).count() == 1, 40000), f"{k}: she comes back and they are connected again")
            check(S.locator("iframe").count() == 1, f"{k}: the test itself was never disturbed")
            for P in (S, S2, T, I): P.context.close()
            sql("DELETE FROM login_events") if sql("SELECT 1 FROM sqlite_master WHERE name='login_events'") else None
        br.close()
finally:
    srv.terminate()
print("\n" + ("ALL PASS" if not errors else "FAILURES:\n" + "\n".join(errors)))
sys.exit(1 if errors else 0)
