"""Optional browser test, v0.8.93: one final test for two batches with two question papers. The admin sets it up on the page, adds paper B for the second
batch; each student sees their own paper, only to look at; each teacher sees only their own students. Run: python tests/e2e_v0893.py"""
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
    t1, t2, inv = user("Ustaz Ahmed", "t1@v.test", "teacher"), user("Ustaza Hawwa", "t2@v.test", "teacher"), user("Ms Invigilator", "inv@v.test", "invigilator")
    mk = lambda n, code, t: api("/batches", {"course_id": api("/courses", {"name": n, "status": "open"}, adm)["id"], "code": code, "capacity": 20, "status": "running", "teacher_id": t}, adm)["id"]
    b1, b2 = mk("Arabic Level 1", "AL1", t1), mk("Arabic Level 2", "AL2", t2); mk("Dhivehi", "DV1", t1)
    s1, s2 = user("Aishath Nadha", "s1@v.test", "student"), user("Mariyam Zoya", "s2@v.test", "student")
    for s, b in ((s1, b1), (s2, b2)): api("/enrollments", {"student_id": s, "batch_id": b}, adm)
    PDF, *PHOTO = files()
    from PIL import Image; small = os.path.join(tmp, 'paper_b.jpg'); Image.open(PHOTO[0]).resize((1200, 1600)).save(small, quality=70)
    with sync_playwright() as p:
        br = p.chromium.launch(executable_path=os.environ.get("E2E_CHROME"), args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required"])
        def person(who, w, pw="Password123"):
            cx = br.new_context(viewport={"width": w, "height": 850}, permissions=["camera", "microphone"]); pg = cx.new_page()
            pg.on("pageerror", lambda e: errors.append(f"{who}: {e}"))
            pg.on("response", lambda r: errors.append(f"{who}: {r.status} {r.url}") if r.status >= 500 or (r.status in (403, 404) and "/api/" in r.url) else None)
            e2e_shim.login(pg, BASE, who, pw, db=DB); return pg
        shot = lambda P, n, full=False: P.screenshot(path=os.path.join(OUT, f"v0893-{n}.png"), full_page=full)
        fits = lambda P: P.evaluate("document.documentElement.scrollWidth<=innerWidth")
        A = PG = person("admin@v.test", 390, "AdminPass123"); A.goto(BASE + "/#final_test"); A.click("summary:has-text('Set up a final test')"); st = dt.datetime.now(MVT) + dt.timedelta(minutes=30)
        A.select_option("#ft_batch", str(b1)); check(A.locator(f"input[name=ft_more][value='{b1}']").is_hidden() and A.locator(f"input[name=ft_more][value='{b2}']").is_visible(), "The other batches can be ticked, the first one is not offered twice"); A.check(f"input[name=ft_more][value='{b2}']")
        A.fill("#ft_title", "Final test"); A.set_input_files("#ft_paper", PDF); A.fill("#ft_date", st.strftime("%Y-%m-%d")); A.fill("#ft_time", st.strftime("%H:%M")); A.check("input[name=ft_inv]"); shot(A, "setup-390", True)
        A.click("#ftf button.alt"); A.wait_for_selector("h2:has-text('Who may enter')"); tid = sql("SELECT id FROM final_tests")[0][0]; txt = A.inner_text("main"); check("AL1, AL2" in txt and "Mariyam Zoya" in txt and A.locator(".ft-bh").count() == 2, "Both batches and their students are on the page")
        A.click("[data-do=ftAll]"); A.wait_for_selector("text=(2 / 2)"); check(A.locator("select[data-qp]").count() == 0, "With one paper there is nothing to choose")
        A.click("[data-do=ftQpAdd]"); d = A.locator("dialog[open]"); d.wait_for(); d.locator("input").first.fill("Paper B"); d.locator("input[type=file]").set_input_files(small); d.locator("button[value=ok]").click(); A.wait_for_selector("#ftqp :text('Paper B')")
        A.select_option(f"select[data-qp=b][data-id='{b2}']", label="Paper B"); A.wait_for_function(f"document.querySelector(\"select[data-qp=s][data-id='{s2}']\")?.selectedOptions[0].textContent==='Paper B'"); check(A.evaluate(f"document.querySelector(\"select[data-qp=s][data-id='{s1}']\").selectedOptions[0].textContent") == "Main paper", "Paper B is given to the whole second batch, the first keeps the main paper")
        A.wait_for_timeout(500); check(fits(A), "390: nothing scrolls sideways"); shot(A, "admin-390", True); A.click("#ftqp [data-p]:has-text('View')"); A.wait_for_selector(".ft-dlg img"); A.click(".ft-dlg button")
        A.click("[data-do=ftEdit]"); A.wait_for_selector("#ftf"); check(A.is_checked(f"input[name=ft_more][value='{b2}']"), "Change the setup shows the ticked batch"); A.click("#ftf button.alt"); A.wait_for_selector("#ftf", state="detached"); check(A.locator(".ft-bh").count() == 2, "Saving the setup keeps both batches")
        move(tid, -3)
        def enter(P):
            P.goto(BASE + "/#final_test"); P.reload(); P.click("[data-do=ftEnter]"); P.check("#ft_ok"); P.click("[data-ft=cam]"); P.wait_for_selector(".ft-prev video:visible"); P.click("[data-ft=go]:enabled"); P.wait_for_selector(".ft-clock"); P.wait_for_selector(".ft-paper canvas", timeout=30000)
        S, S2 = person("s1@v.test", 1280), person("s2@v.test", 390); enter(S); enter(S2); S.wait_for_function("document.querySelectorAll('.ft-paper canvas').length==2")
        check(S2.locator(".ft-paper canvas").count() == 1, "Two students of two batches are in one test, each with their own paper"); shot(S, "student-main"); shot(S2, "student-b")
        for n, P in (("PDF", S), ("photo", S2)):
            check(P.locator(".ft-paper img, .ft-paper a, #ftroom [data-do=ftDl]").count() == 0, f"{n}: no picture, link or button to download")
            check(P.evaluate("(()=>{const c=document.querySelector('.ft-paper canvas');return ['contextmenu','dragstart','copy'].every(k=>!c.dispatchEvent(new Event(k,{bubbles:true,cancelable:true})))&&['s','p'].every(k=>!document.dispatchEvent(new KeyboardEvent('keydown',{key:k,ctrlKey:true,bubbles:true,cancelable:true})))})()"), f"{n}: the right-click menu, saving and printing are off")
            P.emulate_media(media="print"); check(P.evaluate("getComputedStyle(document.body).display") == "none", f"{n}: a print is empty"); P.emulate_media(media="screen")
        # the room: the invigilator sees all, each teacher their own
        I = PG = person("inv@v.test", 1280); I.click("[data-do=ftWatch]"); I.wait_for_selector(".ft-tile >> nth=1"); check("AL2 · 📄 Paper B" in I.inner_text(".ft-tile:has-text('Mariyam')"), "The invigilator sees the batch and the paper of each student"); I.wait_for_timeout(5000); shot(I, "room")
        for who, w, mine, other, bid in (("t1@v.test", 390, "Aishath", "Mariyam", b1), ("t2@v.test", 1280, "Mariyam", "Aishath", b2)):
            T = PG = person(who, w); T.goto(BASE + "/#classroom"); T.wait_for_selector("nav")
            if T.locator(f"[data-sb='{bid}']").count(): T.click(f"[data-sb='{bid}']")
            T.click(e2e_shim.subtab("classroom", "final_test")); T.click("[data-do=ftWatch]"); T.wait_for_selector(".ft-tile"); T.wait_for_timeout(1500); check(mine in T.inner_text("#ftroom") and other not in T.inner_text("#ftroom"), f"{who} sees only {mine}")
        # another paper in the middle of the test
        A.goto(BASE + "/#final_test"); A.reload(); A.click("[data-do=ftOpen]"); A.select_option(f"select[data-qp=s][data-id='{s2}']", label="Main paper"); PG = S2; check(until(lambda: S2.locator(".ft-paper canvas").count() == 2), "Given the main paper during the test, the student gets it at once")
        br.close()
finally:
    srv.terminate()
print("\n" + ("ALL PASS" if not errors else "FAILURES:\n" + "\n".join(errors)))
sys.exit(1 if errors else 0)
