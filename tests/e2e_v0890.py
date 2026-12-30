"""Optional browser test, v0.8.90: All classes. The admin ticks the permission in People; the chairman (a teacher) opens another teacher's class
at 390 and 1280 px, sees every section with nothing to change, reads a test paper and comments on it. Run: python tests/e2e_v0890.py"""
import os, sys, time, subprocess, tempfile, json, sqlite3, urllib.request
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import e2e_shim  # noqa: F401
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(); DB = os.path.join(tmp, "v.db")
env = dict(os.environ, DATABASE_PATH=DB, ADMIN_EMAIL="admin@v.test", ADMIN_PASSWORD="AdminPass123", PORT="5109", SECRET_KEY="v" * 32, SEED_DEMO="0")
subprocess.run([sys.executable, "seed.py"], cwd=ROOT, env=env, check=True, capture_output=True)
def sql(q, a=()):
    c = sqlite3.connect(DB)
    try: r = c.execute(q, a).fetchall(); c.commit(); return r
    finally: c.close()
sql("UPDATE users SET must_change_password=0")
srv = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(2)
BASE = "http://127.0.0.1:5109"; errors = []
OUT = os.environ.get("E2E_SHOTS") or tempfile.gettempdir()
PDF = os.path.join(tmp, "Mid-term.pdf"); open(PDF, "wb").write(b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n")
def check(ok, m):
    print("PASS" if ok else "FAIL", m)
    if not ok: errors.append(m)
def api(path, body=None, tok=None):
    r = urllib.request.Request(BASE + "/api" + path, data=json.dumps(body).encode() if body is not None else None, headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    return json.load(urllib.request.urlopen(r))
def page(br, w, who, pw="Password123"):
    pg = br.new_context(viewport={"width": w, "height": 900}).new_page(); pg.on("pageerror", lambda e: errors.append(str(e)))
    e2e_shim.login(pg, BASE, who, pw, db=DB); return pg
WRITES = ("saveAtt attAllPresent delA saveG saveGAll saveType delMat saveLink rmOneLink setSess delRec cdDel tGrade delTut ftGrade ftMove resPub resBack".split())
today = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 5 * 3600))
try:
    adm = api("/auth/login", {"login": "admin@v.test", "password": "AdminPass123"})["token"]
    def mk(e, n, role="teacher"):
        i = api("/users", {"email": e, "password": "Password123", "full_name": n, "role": role, "phone": "7771234"}, adm)["id"]; sql("UPDATE users SET must_change_password=0"); return i
    ch, t1, s1 = mk("ch@v.test", "Chairman Ibrahim"), mk("t1@v.test", "Ustaza Fathimath"), mk("s1@v.test", "Aishath Ali", "student")
    co = api("/courses", {"name": "Arabic Level 1", "monthly_fee_mvr": 0, "status": "open"}, adm)["id"]
    co2 = api("/courses", {"name": "Dhivehi Level 1", "monthly_fee_mvr": 0, "status": "open"}, adm)["id"]
    b1 = api("/batches", {"course_id": co, "code": "A1", "teacher_id": t1, "capacity": 9, "days": "Mon,Wed", "start_time": "10:00"}, adm)["id"]
    b2 = api("/batches", {"course_id": co2, "code": "D1", "teacher_id": ch, "capacity": 9, "days": "Tue", "start_time": "10:00"}, adm)["id"]
    api("/enrollments", {"student_id": s1, "batch_id": b1}, adm)
    T1 = api("/auth/login", {"login": "t1@v.test", "password": "Password123"})["token"]
    aid = api(f"/batches/{b1}/assignments", {"title": "Class test 1", "kind": "test", "max_points": 30, "due_date": today}, T1)["id"]
    api(f"/assignments/{aid}/grades", {"student_id": s1, "grade": 22, "feedback": "Good work"}, T1)
    api(f"/batches/{b1}/materials", {"title": "Verb list", "url": "https://example.com/v"}, T1)
    api(f"/batches/{b1}/recordings", {"title": "Lesson 1", "recorded_on": today, "url": "https://drive.google.com/file/d/abc/view"}, T1)
    api("/tutorials", {"title": "Past tense", "text": "Read this", "course_id": co}, T1)
    api(f"/batches/{b1}/attendance", {"date": today, "start_time": "00:00", "records": [{"student_id": s1, "status": "late"}]}, T1)
    sql("INSERT INTO final_tests(id,title,batch_id,starts_at,duration_min,created_at,max_points) VALUES(1,'Final test A1',?,'2026-01-05 05:00:00',60,'2026-01-01 05:00:00',100)", (b1,))
    sql("INSERT INTO final_test_students(test_id,student_id,granted_at,status,work,grade,feedback) VALUES(1,?,'2026-01-01 05:00:00','finished','released',71,'Well done')", (s1,))
    with sync_playwright() as p:
        br = p.chromium.launch()
        # ---- the teacher uploads a test paper ----
        tp = page(br, 390, "t1@v.test")
        check(tp.locator("nav [data-v=all_classes]").count() == 0, "Another teacher has no All classes tab")
        tp.goto(BASE + "/#staff_room"); tp.wait_for_selector("[data-tabs=sr]"); tp.click(e2e_shim.subtab("sr", "papers")); tp.wait_for_selector("[data-do=tpAdd]")
        check("All classes" in tp.locator("main").inner_text(), "The teacher is told who else can see the papers")
        tp.click("[data-do=tpAdd]"); d = tp.locator("dialog[open]"); d.wait_for(); d.locator("input").first.fill("Mid-term, Arabic Level 1")
        d.locator("input[type=file]").set_input_files(PDF); d.locator("button.btn:not(.alt)").last.click(); tp.wait_for_selector("text=Versions")
        # ---- the admin gives the permission: the boxes start with what the teacher has now ----
        ap = page(br, 1280, "admin@v.test", "AdminPass123"); ap.click("nav [data-v=people]")
        ap.locator("tr", has_text="Chairman Ibrahim").locator("[data-do=euEdit]").click(); ap.wait_for_selector("#pm_limited"); ap.check("#pm_limited")
        on = ap.evaluate("[...document.querySelectorAll('input[name=pa]:checked')].map(i=>i.value)")
        check("classroom" in on and "staff_room" in on and "all_classes" not in on and "edit_grades" not in on, "Admin: the boxes start ticked with what the teacher has now")
        ap.check("input[name=pa][value=all_classes]"); ap.locator("#fue fieldset").screenshot(path=os.path.join(OUT, "v0890-permission.png"))
        ap.click("#fue button.alt"); ap.wait_for_timeout(1000)
        check("all_classes" in (sql("SELECT permissions FROM users WHERE id=?", (ch,))[0][0] or ""), "Admin: permission saved"); ap.context.close()
        # ---- the chairman ----
        for w in (390, 1280):
            cp = page(br, w, "ch@v.test"); cp.goto(BASE + "/#all_classes"); cp.wait_for_selector("[data-do=acOpen]")
            txt = cp.locator("main").inner_text(); check("Ustaza Fathimath" in txt and "A1" in txt and "Your class" in txt, f"{w}: every class with its teacher")
            check(cp.evaluate("document.documentElement.scrollWidth <= innerWidth"), f"{w}: the list fits the screen")
            cp.screenshot(path=os.path.join(OUT, f"v0890-list-{w}.png"), full_page=True)
            cp.click(f"[data-do=acOpen][data-id='{b1}']"); cp.wait_for_selector("[data-tabs=all_classes]")
            want = {"attendance": "Aishath Ali", "assignments": "Class test 1", "gradebook": "Aishath Ali", "class_docs": "", "materials": "Verb list", "recordings": "Lesson 1", "tutorials": "Past tense", "schedule": "10:00", "final_test": "Final test A1"}
            for k, word in want.items():
                cp.click(e2e_shim.subtab("all_classes", k)); cp.wait_for_selector(e2e_shim.subtab("all_classes", k) + "[aria-selected=true]"); cp.wait_for_timeout(300)
                bad = [x for x in cp.evaluate("[...document.querySelectorAll('main [data-do]')].map(e=>e.dataset.do)") if x in WRITES]
                forms = cp.locator("main form").count(); err = cp.locator("main .msg.err").count()
                check(word in cp.locator("main").inner_text() and not bad and not forms and not err, f"{w}: {k} shown, nothing to change {bad or ''}")
                check(cp.evaluate("document.documentElement.scrollWidth <= innerWidth"), f"{w}: {k} fits the screen")
                if k == "final_test":
                    cp.click("[data-do=ftSee]"); cp.wait_for_selector(".ft-open"); f = cp.locator(".ft-pr")
                    check("71 / 100" in f.inner_text() and "Well done" in f.inner_text() and cp.locator("main input, main textarea, [data-do=ftGrade], [data-do=ftMove]").count() == 0, f"{w}: the final test grade, not editable")
                if k == "assignments":
                    cp.click("[data-do=selA]"); cp.wait_for_selector("#gradep"); g = cp.locator("#gradep")
                    check("22/30" in g.inner_text() and "Good work" in g.inner_text() and g.locator("input, select").count() == 0, f"{w}: marks and the teacher's comment, not editable")
                    cp.screenshot(path=os.path.join(OUT, f"v0890-marks-{w}.png"), full_page=True)
            cp.goto(BASE + "/#classroom"); cp.wait_for_selector("[data-tabs=classroom]")
            check("D1" in cp.locator("main").inner_text() and "A1" not in cp.locator("main").inner_text(), f"{w}: Classroom is still his own class")
            if w == 390:
                cp.click(e2e_shim.subtab("classroom", "materials")); cp.wait_for_selector("#fm"); check(True, "His own class still has its forms")
            cp.goto(BASE + "/#all_classes"); cp.wait_for_selector("[data-do=acPapers], [data-tabs=all_classes]")
            if cp.locator("[data-do=acPapers]").count() == 0: cp.click(".crumb a, #topBack"); cp.wait_for_selector("[data-do=acPapers]")
            cp.click("[data-do=acPapers]"); cp.wait_for_selector("[data-do=tpOpen]")
            check("Ustaza Fathimath" in cp.locator(".cl", has_text="Mid-term").inner_text(), f"{w}: sees the teacher's test paper")
            cp.click("[data-do=tpOpen]"); cp.wait_for_selector("#tp_ct")
            check(cp.locator("[data-dec=approved], [data-dec=changes], [data-do=tpDel], [data-do=tpEdit], [data-do=tpVersion]").count() == 0, f"{w}: can comment, not approve or change")
            cp.fill("#tp_ct", f"Please make question 3 shorter ({w})"); cp.click("[data-dec='']"); cp.wait_for_timeout(900)
            check(f"shorter ({w})" in cp.locator(".tpl").inner_text(), f"{w}: the comment is there")
            cp.screenshot(path=os.path.join(OUT, f"v0890-paper-{w}.png"), full_page=True); cp.context.close()
        check(sql("SELECT COUNT(*) FROM notifications WHERE user_id=? AND title LIKE 'Comment on your test paper%'", (t1,))[0][0] == 2, "The teacher is told about each comment")
        tp.reload(); tp.wait_for_selector("main h1"); tp.evaluate(f"openNoteLink('staff_room:{sql('SELECT id FROM test_papers')[0][0]}')"); tp.wait_for_selector(".tpl")
        check("Chairman Ibrahim" in tp.locator(".tpl").inner_text(), "The teacher reads the chairman's comment")
        br.close()
finally:
    srv.terminate()
print("ALL PASS" if not errors else f"{len(errors)} FAILED: {errors}")
sys.exit(1 if errors else 0)
