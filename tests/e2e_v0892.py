"""Optional browser test, v0.8.92: the student (390 px, a phone) hands in, the invigilator opens the pages in the test room, sends them back once, then
gives her OK, and only then the student can press Finish. Also: the check goes on after the hand-in time is over. Run: python tests/e2e_v0892.py"""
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
        br = p.chromium.launch(executable_path=os.environ.get("E2E_CHROME"), args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required"])
        def person(who, w, pw="Password123", phone=False):
            cx = br.new_context(viewport={"width": w, "height": 844 if w < 500 else 900}, permissions=["camera"], **({"is_mobile": True, "has_touch": True, "device_scale_factor": 2} if phone else {})); pg = cx.new_page()
            pg.on("pageerror", lambda e: errors.append(f"{who}: {e}"))
            pg.on("response", lambda r: errors.append(f"{who}: {r.status} {r.url}") if r.status >= 500 or (r.status in (403, 404) and "/api/" in r.url) else None)
            e2e_shim.login(pg, BASE, who, pw, db=DB); return pg
        shot = lambda P, n, full=False: P.screenshot(path=os.path.join(OUT, f"v0892-{n}.png"), full_page=full)
        yes = lambda P: P.click("dialog[open] button[value=ok]")
        iid = sql("SELECT id FROM users WHERE role='invigilator'")[0][0]; st = dt.datetime.now(MVT) + dt.timedelta(minutes=30)
        tid = api("/final-tests", {"batch_id": batch, "title": "Final test", "date": st.strftime("%Y-%m-%d"), "time": st.strftime("%H:%M"), "invigilator_ids": [iid], "uploads": True, "late_min": 0}, adm)["id"]
        ids = [r[0] for r in sql("SELECT id FROM users WHERE role='student'")]; api(f"/final-tests/{tid}/access", {"student_ids": ids, "on": True}, adm); move(tid, -5)
        def enter(P):
            P.goto(BASE + "/#final_test"); P.reload(); P.click("[data-do=ftEnter]"); P.check("#ft_ok"); P.click("[data-ft=cam]"); P.wait_for_selector(".ft-prev video:visible"); P.click("[data-ft=go]:enabled"); P.wait_for_selector(".ft-clock")
        S, S2 = person("s390@v.test", 390, phone=True), person("s1280@v.test", 1280); enter(S); enter(S2); I = PG = person("inv@v.test", 1280); I.click("[data-do=ftWatch]"); I.wait_for_selector(".ft-tile >> nth=1")
        move(tid, -60.05); FIN = ".ft-bot [data-ft=finish]"   # the writing time is over, the 10 minutes to hand in begin
        for P in (S, S2): P.wait_for_selector(".ft-up h2:visible", timeout=15000); P.set_input_files(".ft-up input[multiple]", [PHOTO[0], PHOTO[1]]); P.wait_for_selector(".ft-list li >> nth=1", timeout=40000)
        A1 = ".ft-tile:has-text('Aishath') "; check(I.locator(A1 + "[data-ft=pages]").count() == 0, "Nothing to check before the student hands in")
        S.click(FIN); yes(S); S.wait_for_selector("text=You have handed in"); S.wait_for_timeout(700); check(S.is_disabled(FIN) and S.inner_text(FIN) == "Finish", "Handed in: Finish is there but cannot be pressed yet"); shot(S, "waiting-390")
        check(S.locator(".ft-list:visible").count() == 0 and "Handed in" in S.inner_text(".ft-clock"), "The pages cannot be changed now, and the clock no longer runs")
        I.wait_for_selector(A1 + "[data-ft=pages]"); check("Check the pages (2)" in I.inner_text(A1), "The invigilator sees that two pages wait for her"); shot(I, "room")
        I.click(A1 + "[data-ft=pages]"); I.wait_for_function("document.querySelectorAll('.ft-dlg .ft-sheet img').length==2"); check(I.evaluate("[...document.querySelectorAll('.ft-dlg img')].every(i=>i.naturalWidth>500)"), "She sees both pages in the room"); shot(I, "check")
        I.click("[data-a=back]"); e2e_shim.dialog(I, "Page 2 is not clear"); S.wait_for_selector(".ft-back:has-text('Page 2 is not clear')"); check(S.inner_text(FIN) == "Hand in" and S.is_enabled(FIN), "Sent back: the student reads why and can change the pages"); shot(S, "back-390")
        S.click(".ft-list li:nth-child(2) [data-ft=unpage]"); yes(S); S.wait_for_function("document.querySelectorAll('.ft-list li').length==1"); S.set_input_files(".ft-up input[multiple]", PHOTO[2]); S.wait_for_selector(".ft-list li >> nth=1", timeout=30000); S.click(FIN); yes(S); S.wait_for_selector("text=You have handed in")
        I.click(A1 + "[data-ft=pages]"); I.click(".ft-dlg [data-a=ok]"); I.wait_for_selector(".ft-dlg", state="detached"); S.wait_for_selector("text=Your pages are checked"); check(S.is_enabled(FIN), "After her OK the student can press Finish"); shot(S, "ok-390")
        S.click(FIN); S.wait_for_selector("text=You have finished"); check(until(lambda: I.locator(A1).count() == 0), "Finished, and out of the room")
        # a check after the hand-in time is over, on a phone
        S2.click(FIN); yes(S2); S2.wait_for_selector("text=You have handed in"); move(tid, -73); S2.wait_for_timeout(6000); check(S2.locator("text=You have handed in").count() == 1, "The time runs out while waiting: the student is not shut out")
        M = PG = person("inv@v.test", 390); M.click("[data-do=ftWatch]"); M.wait_for_selector("[data-ft=pages]"); check(until(lambda: "Waiting for your check" in M.inner_text(".ft-clock")), "The invigilator can still open the room, on a phone too"); shot(M, "room-390"); M.click("[data-ft=pages]"); M.wait_for_function("document.querySelectorAll('.ft-dlg .ft-sheet img').length==2"); check(M.evaluate("document.documentElement.scrollWidth<=innerWidth&&document.querySelector('.ft-dlg').scrollWidth<=document.querySelector('.ft-dlg').clientWidth+1"), "Nothing scrolls sideways"); shot(M, "check-390")
        M.click("[data-a=ok]"); S2.click(FIN + ":enabled"); S2.wait_for_selector("text=You have finished"); check(True, "Checked and finished after the time")
        M.wait_for_timeout(3500); M.click("[data-ft=x]"); M.click("[data-do=ftOpen]"); M.wait_for_selector("text=Checked in the test"); check(M.locator("[data-step=send] >> text=Send all 2").count() == 1, "Both papers are ready to send to the admin")
        br.close()
finally:
    srv.terminate()
print("\n" + ("ALL PASS" if not errors else "FAILURES:\n" + "\n".join(errors)))
sys.exit(1 if errors else 0)
