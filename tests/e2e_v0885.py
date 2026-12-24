"""Optional browser test, v0.8.85: a final test from start to finish with three people at once and a pretend camera (Chrome's own test picture).
The admin makes the invigilator's account and the test, gives access; the student accepts the rules, turns the camera on and enters; the invigilator
sees the student LIVE (a real WebRTC connection), messages, extra time, "left the page", still pictures when live is blocked, a reload in the middle,
removal, finish. The student at 390 px and 1280 px. Run: python tests/e2e_v0885.py"""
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
    course = api("/courses", {"name": "Arabic", "status": "open"}, adm)["id"]
    batch = api("/batches", {"course_id": course, "code": "AL1", "capacity": 20, "status": "running"}, adm)["id"]
    names = {390: "Aishath Nadha", 1280: "Mariyam Zoya"}
    for w, n in {**names, 1: "Ibrahim Late"}.items():
        sid = api("/users", {"email": f"s{w}@v.test", "password": "Password123", "full_name": n, "role": "student"}, adm)["id"]; api("/enrollments", {"student_id": sid, "batch_id": batch}, adm)
    with sync_playwright() as p:
        br = p.chromium.launch(args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required"])
        def person(who, pw, w, cam=True, js=None):
            cx = br.new_context(viewport={"width": w, "height": 900}, permissions=["camera", "microphone"] if cam else [])
            cx.route("https://test-form.example.com/**", lambda r: r.fulfill(content_type="text/html", body="<!doctype html><body style='font:18px sans-serif;padding:24px'><h1>Arabic final test</h1><p>1. Write the plural of kitab.</p><input id=a style='font:inherit;padding:8px;width:90%'><p><button>Submit</button></p>"))
            if js: cx.add_init_script(js)
            pg = cx.new_page(); pg.on("pageerror", lambda e: errors.append(f"{who}: {e}"))
            pg.on("response", lambda r: errors.append(f"{who}: {r.status} {r.url}") if r.status >= 500 or (r.status in (403, 404) and "/api/" in r.url) else None)
            e2e_shim.login(pg, BASE, who, pw, db=DB); return pg
        # ---- admin: the position and the test ----
        A = PG = person("admin@v.test", "AdminPass123", 1280)
        A.goto(BASE + "/#people"); A.click("summary:has-text('Add person')"); A.fill("#un", "Ms Invigilator"); A.fill("#ue", "inv@v.test"); A.fill("#uph", "7771234"); A.fill("#up", "Password123"); A.select_option("#ur", "invigilator"); A.click("#fu button")
        A.wait_for_selector("tr:has-text('Ms Invigilator') :text('BAL/I/001')"); check(True, "The admin makes an invigilator's account; her ID is BAL/I/001")
        A.click("tr:has-text('Ms Invigilator') [data-do=euEdit]"); A.wait_for_selector("text=An invigilator sees only the final tests"); A.fill("#eu_p", "7775555"); A.click("#fue button.alt"); A.wait_for_selector("#fue", state="detached"); check(True, "Her account can be edited")
        A.goto(BASE + "/#classroom"); A.wait_for_selector("[data-ch=batch]"); A.select_option("[data-ch=batch]", str(batch)); A.wait_for_timeout(800); A.click(e2e_shim.subtab("classroom", "final_test")); A.click("summary:has-text('Set up a final test')")
        st = dt.datetime.now(MVT) + dt.timedelta(minutes=30)
        check(A.input_value("#ft_batch") == str(batch), "Classroom, Final test: the batch is already chosen")
        A.fill("#ft_title", "Final test, Arabic Level 1"); A.fill("#ft_url", "https://forms.gle/x"); A.fill("#ft_date", st.strftime("%Y-%m-%d")); A.fill("#ft_time", st.strftime("%H:%M")); A.check("#ft_mic"); A.uncheck("#ft_uploads"); A.fill("#ft_handin_min", "2"); A.check("input[name=ft_inv]")
        A.screenshot(path=os.path.join(OUT, "v0885-setup.png"), full_page=True)
        A.click("#ftf button.alt"); A.wait_for_selector("text=A short forms.gle link"); A.fill("#ft_url", FORM); A.click("#ftf button.alt"); A.wait_for_selector("h2:has-text('Who may enter')")
        tid = sql("SELECT id FROM final_tests")[0][0]
        # ---- student: locked, then given access ----
        S = person("s390@v.test", "Password123", 390); S.goto(BASE + "/#final_test"); S.wait_for_selector("text=Locked. An admin has to give you access"); check(S.locator("[data-do=ftEnter]").count() == 0, "Without access the student sees the test locked, and the rules"); S.screenshot(path=os.path.join(OUT, "v0885-locked.png"), full_page=True)
        A.click("[data-do=ftAll]"); A.wait_for_selector("text=(3 / 3)"); A.screenshot(path=os.path.join(OUT, "v0885-access.png"), full_page=True)
        S.reload(); S.wait_for_selector("text=You have access. The test area opens at"); check(True, "With access, before the time: it says when the area opens")
        move(tid, 1.2)
        # ---- invigilator ----
        I = PG = person("inv@v.test", "Password123", 1280); check(I.locator("nav a.tab[data-v]").count() == 2, "The invigilator sees two tabs only: Final test and (v0.8.87) Meeting room")
        I.click("[data-do=ftWatch]"); I.wait_for_selector(".ft-nobody:visible"); check(I.locator(".ft-rest .cl").count() == 3, "The room lists who is not here yet")
        # ---- students enter ----
        def enter(P):
            P.goto(BASE + "/#final_test"); P.reload(); P.click("[data-do=ftEnter]"); P.wait_for_selector(".ft-rbox li")
            P.check("#ft_ok"); a = P.is_disabled("[data-ft=go]"); P.click("[data-ft=cam]"); P.wait_for_selector(".ft-prev video:visible"); P.wait_for_selector("[data-ft=go]:enabled"); return a
        check(enter(S), "The student cannot enter before the camera is on"); S.screenshot(path=os.path.join(OUT, "v0885-check.png"), full_page=True)
        S.click("[data-ft=go]"); S.wait_for_selector("text=You are in. The test opens here at"); S.wait_for_selector(".ft-clock:has-text('Starts in')"); check(S.locator("iframe").count() == 0, "Before the start: a countdown and no test")
        S.screenshot(path=os.path.join(OUT, "v0885-wait.png"))
        S2 = person("s1280@v.test", "Password123", 1280); enter(S2); S2.click("[data-ft=go]"); S2.wait_for_selector(".ft-clock")
        tile = lambda n: f".ft-tile:has-text('{n}')"
        live = lambda n: I.locator(f"{tile(n)} .ft-badge.on").count() == 1 and I.evaluate("n=>{const v=[...document.querySelectorAll('.ft-tile')].find(x=>x.textContent.includes(n)).querySelector('video');return v.videoWidth>0&&!v.paused&&v.currentTime>0}", n)
        check(until(lambda: live(names[390]) and live(names[1280]), 30000), "The invigilator sees both students live")
        # ---- the test starts by itself ----
        S.wait_for_selector("iframe", timeout=70000); S2.wait_for_selector("iframe", timeout=20000); F = S.frame_locator("iframe"); F.locator("#a").fill("kutub"); check("Time remaining" in S.inner_text(".ft-clock"), "At the start the test appears, with the time remaining")
        S2.wait_for_timeout(1000); S.screenshot(path=os.path.join(OUT, "v0885-student-390.png")); S2.screenshot(path=os.path.join(OUT, "v0885-student-1280.png"))
        check(S.evaluate("(()=>{const f=document.querySelector('.ft-main iframe').getBoundingClientRect();return f.height>500&&document.documentElement.scrollWidth<=innerWidth})()"), "The test fills the phone's screen, nothing scrolls sideways")
        # typing in the test is not "away"; another tab is
        S.wait_for_timeout(5000); check(sql("SELECT away_count FROM final_test_students WHERE test_id=? AND entered_at IS NOT NULL", (tid,)) == [(0,), (0,)], "Typing in the test does not count as leaving")
        S.evaluate("Object.defineProperty(document,'hidden',{value:true,configurable:true});document.dispatchEvent(new Event('visibilitychange'))")
        check(until(lambda: I.locator(f"{tile(names[390])}.alert").count() == 1 and "left the test page" in I.inner_text(".ft-say")), "Leaving the page alerts the invigilator"); I.screenshot(path=os.path.join(OUT, "v0885-room.png"))
        S.evaluate("delete document.hidden;document.dispatchEvent(new Event('visibilitychange'))"); S.wait_for_selector("text=You left the test page"); check(True, "The student is told too")
        # messages, hand, time
        S.click("[data-ft=hand]"); check(until(lambda: I.locator(f"{tile(names[390])} .ft-hand").count() == 1), "Raise hand shows on the tile"); I.click(f"{tile(names[390])} .ft-hand"); check(until(lambda: S.get_attribute("[data-ft=hand]", "aria-pressed") == "false"), "The invigilator lowers the hand")
        I.click(f"{tile(names[390])} [data-ft=to]"); I.fill("#ft_msg", "Please sit closer to the camera"); I.keyboard.press("Enter"); check(until(lambda: "closer to the camera" in S.inner_text(".ft-say")), "A message to one student arrives"); check("closer" not in S2.inner_text("#ftroom"), "The other student does not get it")
        S.click(".ft-bot [data-ft=chat]"); S.fill("#ft_msg", "Ok, thank you"); S.keyboard.press("Enter"); check(until(lambda: "Ok, thank you" in I.inner_text(".ft-msgs")), "The student's answer arrives"); S.screenshot(path=os.path.join(OUT, "v0885-chat.png")); S.click(".ft-ch button"); I.click(".ft-ch button")
        before = S2.evaluate("FT.room.t.ends_at"); I.click("[data-ft=time]"); I.wait_for_selector("dialog[open] input"); I.fill("dialog[open] input", "7"); I.click("dialog[open] button[value=ok]"); check(until(lambda: S2.evaluate("FT.room.t.ends_at") == before + 420), "Added time reaches the students")
        # voice and listening
        I.click("[data-ft=talk]"); check(until(lambda: S.evaluate("(()=>{const a=document.querySelector('.ft-voice');return !!a.srcObject&&a.srcObject.getAudioTracks().some(t=>!t.muted)&&!a.paused})()")), "The students hear the invigilator"); I.click("[data-ft=talk]")
        I.click(f"{tile(names[1280])} [data-ft=hear]"); check(I.evaluate("document.querySelectorAll('.ft-tile video').length==2&&[...document.querySelectorAll('.ft-tile video')].filter(v=>!v.muted).length==1"), "Listen turns the sound on for one student")
        # camera off, then on again
        S.evaluate("FT.room.stream.getTracks().forEach(t=>t.stop());FT.room.poke()"); check(until(lambda: "Camera is off" in I.inner_text(tile(names[390]))), "Camera off shows in the room"); S.wait_for_selector("[data-ft=cam]:visible")
        check(F.locator("#a").input_value() == "kutub", "The answers stay when the camera goes off"); S.click("[data-ft=cam]"); check(until(lambda: live(names[390]), 40000), "Turned on again, live again")
        # the student reloads: back in, camera again
        S2.reload(); S2.wait_for_selector("text=Go back into the test"); enter(S2); S2.click("[data-ft=go]"); S2.wait_for_selector("iframe", timeout=15000); check(until(lambda: live(names[1280]), 40000), "After a reload the student is back and live")
        # the invigilator on a phone, with live blocked: still pictures
        M = PG = person("inv@v.test", "Password123", 390, js="const P=RTCPeerConnection;window.RTCPeerConnection=function(c){return new P({iceServers:[],iceTransportPolicy:'relay'})}"); M.click("[data-do=ftWatch]"); M.wait_for_selector(".ft-tile")
        check(until(lambda: M.locator(".ft-badge:has-text('Still picture')").count() == 2, 45000), "When live is blocked, still pictures come instead"); check(M.evaluate("[...document.querySelectorAll('.ft-tile img')].every(i=>i.naturalWidth===320)"), "They are real pictures"); M.screenshot(path=os.path.join(OUT, "v0885-room-390.png")); M.context.close(); PG = I
        # remove, let back in, finish
        I.click(f"{tile(names[1280])} [data-ft=rm]"); e2e_shim.dialog(I, "Used a phone"); S2.wait_for_selector("text=You have been removed"); check(True, "A removed student is out at once"); I.wait_for_selector("[data-ft=let]"); I.click("[data-ft=let]"); S2.click("[data-ft=x]"); S2.wait_for_selector("[data-do=ftEnter]"); check(True, "Let back in, the student can enter again")
        S.click("[data-ft=finish]"); e2e_shim.dialog(S); S.wait_for_selector("text=You have finished"); S.screenshot(path=os.path.join(OUT, "v0885-finished.png")); S.click("[data-ft=x]"); S.wait_for_selector("text=You have finished this test."); check(S.locator("#ftroom").count() == 0, "Finish closes the test area")
        check(sql("SELECT COUNT(*) FROM final_test_students WHERE frame IS NOT NULL AND status='finished'")[0][0] == 0, "No picture is kept after finishing")
        # the end: hand-in time, then it closes by itself
        enter(S2); S2.click("[data-ft=go]"); S2.wait_for_selector("iframe"); I.click("[data-ft=end]"); I.click("dialog[open] button[value=ok]"); S2.wait_for_selector(".ft-say:has-text('The time is up')"); check(S2.locator("iframe").count() == 1, "At the end the test stays open for pressing Submit"); S2.screenshot(path=os.path.join(OUT, "v0885-timeup.png"))
        sql("UPDATE final_tests SET ended_at=? WHERE id=?", ((dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=115)).strftime("%Y-%m-%d %H:%M:%S"), tid)); S2.wait_for_selector("text=the test area has closed", timeout=25000); check(True, "Then the area closes by itself")
        A.reload(); A.wait_for_selector("h2:has-text('What happened in the test')"); A.screenshot(path=os.path.join(OUT, "v0885-report.png"), full_page=True); check("was removed: Used a phone" in A.inner_text("main"), "The admin can read what happened")
        br.close()
finally:
    srv.terminate()
print("\n" + ("ALL PASS" if not errors else "FAILURES:\n" + "\n".join(errors)))
sys.exit(1 if errors else 0)
