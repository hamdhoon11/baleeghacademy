"""Optional browser test, v0.8.86: a written final test from the question paper to the gradebook: admin, invigilator, teacher and two students (one on a
phone). Attach the paper, reading time, writing time, stop early, photos of pages, reload, hand in, check, approve, grade, approve. Run: python tests/e2e_v0886.py"""
import io, os, sys, time, subprocess, tempfile, json, sqlite3, urllib.request, datetime as dt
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
MVT = dt.timezone(dt.timedelta(hours=5))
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
def files():   # a two-page question paper (PDF) and phone-size photos of written pages
    from reportlab.pdfgen import canvas
    from PIL import Image, ImageDraw
    p = os.path.join(tmp, "Paper.pdf"); c = canvas.Canvas(p, pagesize=(595, 842))
    for n in (1, 2):
        c.setFont("Helvetica-Bold", 20); c.drawString(60, 770, f"Arabic Level 1: final test, page {n}"); c.setFont("Helvetica", 14)
        for i in range(1, 9): c.drawString(60, 720 - i * 60, f"{(n - 1) * 8 + i}. Write the plural of this word and use it in a sentence.")
        c.showPage()
    c.save(); out = [p]
    for n in (1, 2, 3):
        im = Image.effect_noise((3000, 4000), 18).convert("RGB"); d = ImageDraw.Draw(im)
        for y in range(300, 3800, 160): d.line((200, y, 2300 + (y * 7) % 500, y), fill=(20, 30, 120), width=9)
        d.text((220, 120), f"Page {n}", fill=(0, 0, 0), font_size=120); f = os.path.join(tmp, f"IMG_{n}.jpg"); im.save(f, quality=92); out.append(f)
    return out
try:
    sql("UPDATE users SET must_change_password=0")
    adm = api("/auth/login", {"login": "admin@v.test", "password": "AdminPass123"})["token"]
    user = lambda n, e, r: api("/users", {"email": e, "password": "Password123", "full_name": n, "role": r}, adm)["id"]
    teacher = user("Ustaz Ahmed", "teach@v.test", "teacher"); user("Ms Invigilator", "inv@v.test", "invigilator")
    batch = api("/batches", {"course_id": api("/courses", {"name": "Arabic", "status": "open"}, adm)["id"], "code": "AL1", "capacity": 20, "status": "running", "teacher_id": teacher}, adm)["id"]
    names = {390: "Aishath Nadha", 1280: "Mariyam Zoya"}
    for w, n in names.items(): api("/enrollments", {"student_id": user(n, f"s{w}@v.test", "student"), "batch_id": batch}, adm)
    PDF, *PHOTO = files()
    with sync_playwright() as p:
        br = p.chromium.launch(args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required"])
        def person(who, w, pw="Password123", phone=False):
            cx = br.new_context(viewport={"width": w, "height": 844 if w < 500 else 900}, permissions=["camera"], **({"is_mobile": True, "has_touch": True, "device_scale_factor": 2} if phone else {})); pg = cx.new_page()
            pg.on("pageerror", lambda e: errors.append(f"{who}: {e}"))
            pg.on("response", lambda r: errors.append(f"{who}: {r.status} {r.url}") if r.status >= 500 or (r.status in (403, 404) and "/api/" in r.url) else None)
            e2e_shim.login(pg, BASE, who, pw, db=DB); return pg
        shot = lambda P, n, full=False: P.screenshot(path=os.path.join(OUT, f"v0886-{n}.png"), full_page=full)
        yes = lambda P: P.click("dialog[open] button[value=ok]")
        # ---- the admin sets it up with a question paper
        A = PG = person("admin@v.test", 1280, "AdminPass123"); A.goto(BASE + "/#final_test"); A.click("summary:has-text('Set up a final test')"); st = dt.datetime.now(MVT) + dt.timedelta(minutes=30)
        A.select_option("#ft_batch", str(batch)); A.fill("#ft_title", "Final test, Arabic Level 1"); A.set_input_files("#ft_paper", PDF); A.fill("#ft_date", st.strftime("%Y-%m-%d")); A.fill("#ft_time", st.strftime("%H:%M")); A.check("input[name=ft_inv]")
        check([A.input_value(f"#ft_{k}") for k in ("reading_min", "duration_min", "handin_min", "max_points")] == ["10", "60", "10", "100"] and A.is_checked("#ft_uploads"), "Reading 10, writing 60, hand-in 10 minutes and 100 marks are filled in and can be changed")
        shot(A, "setup", True); A.click("#ftf button.alt"); A.wait_for_selector("h2:has-text('Who may enter')"); tid = sql("SELECT id FROM final_tests")[0][0]
        A.click("[data-do=ftPaper]"); A.wait_for_function("document.querySelectorAll('.ft-dlg canvas').length==2"); A.click(".ft-dlg button"); check(True, "The question paper is attached with the test and opens on the page")
        A.click("[data-do=ftAll]"); A.wait_for_selector("text=(2 / 2)"); shot(A, "admin", True)
        # ---- students enter; reading time: the paper is there, writing has not started
        def enter(P, cam=True):
            P.goto(BASE + "/#final_test"); P.reload(); P.click("[data-do=ftEnter]"); P.check("#ft_ok")
            if cam: P.click("[data-ft=cam]"); P.wait_for_selector(".ft-prev video:visible")
            P.click("[data-ft=go]:enabled"); P.wait_for_selector(".ft-clock")
        move(tid, .6); S, S2 = person("s390@v.test", 390, phone=True), person("s1280@v.test", 1280); enter(S); S.wait_for_selector("text=The question paper opens here at"); enter(S2)
        I = person("inv@v.test", 1280); I.click("[data-do=ftWatch]"); I.wait_for_selector(".ft-tile >> nth=1")
        S.wait_for_function("document.querySelectorAll('.ft-paper canvas').length==2", timeout=60000); S.wait_for_selector(".ft-clock:has-text('Reading time')"); check(S.locator("[data-ft=finish]").is_hidden(), "At the start both pages of the paper open, with the reading time counting down"); S.wait_for_timeout(600); shot(S, "reading-390")
        check(S.evaluate("(()=>{const c=document.querySelector('.ft-paper canvas');return c.width>=900&&document.documentElement.scrollWidth<=innerWidth&&[...c.getContext('2d').getImageData(0,0,c.width,c.height/3).data].some((v,i)=>i%4==0&&v<80)})()"), "The page is sharp and really drawn"); S.click("[data-by='1']"); check(S.evaluate("document.querySelector('.ft-paper .ft-sheet').style.width") == "125%", "It can be made larger")
        check("Reading time" in I.inner_text(".ft-clock"), "The invigilator sees the reading time too"); shot(S2, "reading-1280")
        # ---- writing time starts by itself
        move(tid, -10.05); S.wait_for_selector(".ft-say:has-text('The writing time starts now')", timeout=15000); S.wait_for_selector(".ft-clock:has-text('Time remaining')"); check(S.locator(".ft-paper canvas").count() == 2, "After the reading time the writing time starts by itself, and the paper stays"); shot(S, "writing-390")
        # one student stops early
        S.click("[data-ft=finish]"); S.wait_for_selector("dialog[open]:has-text('You then have 10 minutes')"); yes(S); S.wait_for_selector(".ft-up h2"); check(S.locator(".ft-paper").is_hidden() and S.locator("text=Take a photo").count() > 0, "Stop writing: the paper closes, and the phone offers to take a photo")
        S.set_input_files(".ft-up input[multiple]", [PHOTO[0], PHOTO[1]]); S.wait_for_selector(".ft-list li >> nth=1", timeout=40000); check(sql("SELECT COUNT(*) FROM final_test_files")[0][0] == 2, "Two photos uploaded")
        pages = api(f"/final-tests/{tid}/papers", tok=adm)["students"][0]["files"]
        size = lambda f: len(urllib.request.urlopen(urllib.request.Request(f"{BASE}/api/final-tests/{tid}/files/{f['id']}", headers={"Authorization": "Bearer " + adm})).read()) // 1024
        kb = [size(f) for f in pages]
        check(all(k < 1500 for k in kb), f"Photos of {os.path.getsize(PHOTO[0]) // 1024} KB are sent as {kb} KB"); S.wait_for_timeout(500); shot(S, "handin-390")
        S.reload(); S.wait_for_selector("text=Go back into the test"); enter(S, cam=False); S.wait_for_selector(".ft-list li >> nth=1"); check(True, "A reload (phones do this after a photo) brings the student back with the pages, no camera needed")
        S.click(".ft-list li:nth-child(2) [data-ft=unpage]"); yes(S); S.wait_for_function("document.querySelectorAll('.ft-list li').length==1"); S.set_input_files(".ft-up input[multiple]", PHOTO[2]); S.wait_for_selector(".ft-list li >> nth=1", timeout=30000)
        check(until(lambda: "Pages: 2" in I.inner_text(".ft-tile:has-text('Aishath')")) and I.locator(".ft-tile.alert:has-text('Aishath')").count() == 0, "The invigilator sees who is handing in and how many pages, without a false alarm"); shot(I, "room")
        S.click("[data-ft=finish]"); S.wait_for_selector("dialog[open]:has-text('Files uploaded: 2')"); yes(S); I.click(".ft-tile:has-text('Aishath') [data-ft=pages]"); I.click("[data-a=ok]"); S.click(".ft-bot [data-ft=finish]:enabled:has-text('Finish')"); S.wait_for_selector("text=Your pages have been handed in"); S.click("[data-ft=x]"); S.wait_for_selector("text=Your result appears here"); check(True, "Handed in")
        # the other one: the time runs out
        move(tid, -70.05); S2.wait_for_selector(".ft-say:has-text('Stop writing now')", timeout=15000); S2.wait_for_selector(".ft-clock:has-text('Upload your pages')"); check(S2.locator(".ft-paper").is_hidden(), "When the time is up the paper closes and the hand-in time starts"); S2.set_input_files(".ft-up input[multiple]", PDF); S2.wait_for_selector(".ft-list li"); shot(S2, "handin-1280")
        move(tid, -80.05); S2.wait_for_selector("text=The pages you uploaded have been handed in", timeout=15000); check(True, "When the hand-in time is over, what was uploaded counts")
        # ---- the invigilator checks and sends
        T = person("teach@v.test", 1280); T.goto(BASE + "/#classroom"); T.click(e2e_shim.subtab("classroom", "final_test")); T.wait_for_selector("text=Still being checked by the academy: 2"); check(T.locator("[data-do=ftSee]").count() == 0, "The teacher sees nothing yet")
        I.click("[data-ft=x]"); I.click("[data-do=ftOpen]"); I.click(".ft-pr:has-text('Aishath') [data-do=ftSee]"); I.wait_for_function("document.querySelectorAll('.ft-pages .ft-sheet img').length==2"); shot(I, "check", True); I.click("[data-step=send] >> text=Send all 2"); yes(I); I.wait_for_function("document.body.innerText.includes('Waiting for an admin to approve')"); check(True, "The invigilator opens the pages and sends both to the admin")
        # ---- the admin approves, the teacher grades, the admin approves
        A.goto(BASE + "/#dashboard"); A.reload(); A.wait_for_selector("text=final test papers or grades to approve"); check(True, "The Dashboard tells the admin"); A.goto(BASE + "/#final_test"); A.click("[data-do=ftOpen]"); A.click("[data-step=approve] >> text=Approve all 2"); yes(A); A.wait_for_function("document.body.innerText.includes('With the teacher, to grade')")
        T.reload(); T.wait_for_selector("h1"); T.click(e2e_shim.subtab("classroom", "final_test"))
        for n, gr in (("Aishath", "86.5"), ("Mariyam", "72")):
            T.click(f".ft-pr:has-text('{n}') [data-do=ftSee]"); T.wait_for_selector(".ft-pages img, .ft-pages canvas"); T.fill(".ft-open input[type=number]", gr); T.fill(".ft-open textarea", "Good work. Practise the broken plurals.")
            if n == "Aishath": T.wait_for_timeout(700); shot(T, "grade", True)
            T.click("[data-do=ftGrade]"); T.wait_for_selector(".ft-open", state="detached")
        S.goto(BASE + "/#progress"); S.reload(); S.wait_for_selector("h1"); check("86.5" not in S.inner_text("main"), "The student sees no grade before the approval")
        T.click("[data-step=submit] >> text=Send 2 grades"); yes(T); T.wait_for_function("document.body.innerText.includes('Grades waiting for an admin')")
        A.reload(); A.wait_for_selector("[data-step=publish]"); shot(A, "approve", True); A.click("[data-step=publish] >> text=Approve all 2"); yes(A); A.wait_for_function("document.body.innerText.includes('In the gradebook')")
        S.reload(); S.wait_for_selector("text=Final test, Arabic Level 1"); check("86.5" in S.inner_text("main"), "After the approval the grade is in the student's gradebook"); shot(S, "gradebook-390", True)
        S.goto(BASE + "/#final_test"); S.wait_for_selector("text=Your result: 86.5 / 100"); shot(S, "result-390", True); T.click(e2e_shim.subtab("classroom", "gradebook")); T.wait_for_selector("text=86.5"); check(True, "And in the teacher's gradebook")
        br.close()
finally:
    srv.terminate()
print("\n" + ("ALL PASS" if not errors else "FAILURES:\n" + "\n".join(errors)))
sys.exit(1 if errors else 0)
