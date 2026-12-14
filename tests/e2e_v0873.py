"""Optional browser test, v0.8.73: Teachers' room -> Test papers. A teacher uploads a paper (390 px), the head teacher asks for changes
(1280 px), the teacher uploads a corrected version from the notification, the head teacher approves, another teacher sees nothing, an admin
sees it. Run: python tests/e2e_v0873.py"""
import os, sys, time, subprocess, tempfile, json, sqlite3, urllib.request
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import e2e_shim  # noqa: F401
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(); DB = os.path.join(tmp, "v.db")
env = dict(os.environ, DATABASE_PATH=DB, ADMIN_EMAIL="admin@v.test", ADMIN_PASSWORD="AdminPass123", PORT="5096", SECRET_KEY="v" * 32, SEED_DEMO="0")
subprocess.run([sys.executable, "seed.py"], cwd=ROOT, env=env, check=True, capture_output=True)
def sql(q, a=()):
    c = sqlite3.connect(DB)
    try: r = c.execute(q, a).fetchall(); c.commit(); return r
    finally: c.close()
sql("UPDATE users SET must_change_password=0")
srv = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(2)
BASE = "http://127.0.0.1:5096"; errors = []
OUT = os.environ.get("E2E_SHOTS") or tempfile.gettempdir()
PDF = os.path.join(tmp, "Mid-term Arabic L1.pdf"); open(PDF, "wb").write(b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n")
PDF2 = os.path.join(tmp, "Mid-term Arabic L1 v2.pdf"); open(PDF2, "wb").write(b"%PDF-1.4\n2 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n")
def check(ok, m):
    print("PASS" if ok else "FAIL", m)
    if not ok: errors.append(m)
def api(path, body=None, tok=None):
    r = urllib.request.Request(BASE + "/api" + path, data=json.dumps(body).encode() if body is not None else None, headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    return json.load(urllib.request.urlopen(r))
def page(br, w, who, pw="Password123"):
    pg = br.new_context(viewport={"width": w, "height": 900}).new_page(); pg.on("pageerror", lambda e: errors.append(str(e)))
    e2e_shim.login(pg, BASE, who, pw, db=DB); return pg
def papers(pg):
    pg.goto(BASE + "/#staff_room"); pg.wait_for_selector("[data-tabs=sr]"); pg.click(e2e_shim.subtab("sr", "papers"))
    pg.wait_for_selector("[data-do=tpAdd], [data-do=tpBack]")
    if pg.locator("[data-do=tpBack]").count(): pg.click("[data-do=tpBack]")   # already on a paper: back to the list
    pg.wait_for_selector("[data-do=tpAdd]")
try:
    adm = api("/auth/login", {"login": "admin@v.test", "password": "AdminPass123"})["token"]
    def mk(e, n, role="teacher"):
        i = api("/users", {"email": e, "password": "Password123", "full_name": n, "role": role, "phone": "7771234"}, adm)["id"]; sql("UPDATE users SET must_change_password=0"); return i
    head, t1, t2 = mk("h@v.test", "Ustaz Ahmed"), mk("t1@v.test", "Ustaza Fathimath"), mk("t2@v.test", "Ustaz Ali")
    api("/staff/head", {"user_id": head, "is_head": True}, adm)
    co = api("/courses", {"name": "Arabic Level 1", "monthly_fee_mvr": 500, "status": "open"}, adm)["id"]
    api("/batches", {"course_id": co, "code": "A1", "teacher_id": t1, "capacity": 9}, adm)
    with sync_playwright() as p:
        br = p.chromium.launch()
        # ---- teacher at 390: uploads ----
        tp = page(br, 390, "t1@v.test"); papers(tp)
        check("Only you, the head teachers and the admins" in tp.locator("main").inner_text(), "Teacher: told who can see the papers")
        tp.click("[data-do=tpAdd]"); d = tp.locator("dialog[open]"); d.wait_for()
        d.locator("input").first.fill("Mid-term test, Arabic Level 1"); d.locator("select").select_option(index=1)
        d.locator("input[type=date]").fill("2027-01-20"); d.locator("textarea").fill("Please check question 4")
        d.locator("input[type=file]").set_input_files(PDF); d.locator("button.btn:not(.alt)").last.click()
        tp.wait_for_selector("text=Versions")
        check(tp.locator("h2", has_text="Mid-term test").locator(".tag", has_text="To review").count() == 1, "Teacher: paper opens, To review")
        check(tp.locator("[data-dec=approved]").count() == 0, "Teacher: no Approve button on own paper")
        tp.screenshot(path=os.path.join(OUT, "v0873-teacher-paper-390.png"), full_page=True)
        pid = sql("SELECT id FROM test_papers")[0][0]
        check(sql("SELECT COUNT(*) FROM notifications WHERE user_id=? AND kind='test_paper'", (head,))[0][0] == 1, "Head teacher notified")
        # ---- another teacher: sees nothing ----
        op = page(br, 390, "t2@v.test"); papers(op)
        check(op.locator("[data-do=tpOpen]").count() == 0 and "No test papers yet" in op.locator("main").inner_text(), "Other teacher: sees no papers")
        op.context.close()
        # ---- head teacher at 1280: asks for changes ----
        hp = page(br, 1280, "h@v.test"); papers(hp)
        check(hp.locator(".cl", has_text="Mid-term test").locator("text=Ustaza Fathimath").count() == 1, "Head: sees the teacher's paper with her name")
        hp.click(f"[data-do=tpOpen][data-id='{pid}']"); hp.wait_for_selector("#tp_ct")
        hp.click("[data-dec=changes]"); hp.wait_for_timeout(300)
        check("Write what needs to change" in hp.locator("main").inner_text(), "Head: Needs changes asks for a reason")
        hp.fill("#tp_ct", "Question 4 has two right answers."); hp.click("[data-dec=changes]"); hp.wait_for_timeout(1000)
        check(sql("SELECT status FROM test_papers WHERE id=?", (pid,)) == [("changes",)], "Head: changes asked")
        hp.screenshot(path=os.path.join(OUT, "v0873-head-review-1280.png"), full_page=True)
        # ---- teacher: opens the notification, uploads a corrected version ----
        tp.goto(BASE + "/#home"); tp.wait_for_timeout(600); tp.evaluate(f"openNoteLink('staff_room:{pid}')"); tp.wait_for_selector("[data-do=tpVersion]")
        check("Question 4 has two right answers." in tp.locator("main").inner_text(), "Teacher: the notification opens the paper with the comment")
        tp.click("[data-do=tpVersion]"); d = tp.locator("dialog[open]"); d.wait_for()
        d.locator("input[type=file]").set_input_files(PDF2); d.locator("textarea").fill("Fixed question 4"); d.locator("button.btn:not(.alt)").last.click()
        tp.wait_for_timeout(1200)
        check(tp.locator(".cl", has_text="Version 2").count() >= 1 and sql("SELECT status, version FROM test_papers WHERE id=?", (pid,)) == [("submitted", 2)], "Teacher: version 2 sent for review")
        # ---- head approves ----
        papers(hp); hp.click(f"[data-do=tpOpen][data-id='{pid}']"); hp.wait_for_selector("#tp_ct")
        check(hp.locator(".cl", has_text="Version 2").count() >= 1 and "Fixed question 4" in hp.locator("main").inner_text(), "Head: sees version 2 and the teacher's note")
        hp.click("[data-dec=approved]"); hp.wait_for_timeout(1000)
        check(sql("SELECT status FROM test_papers WHERE id=?", (pid,)) == [("approved",)], "Head: approved")
        hp.context.close()
        papers(tp); tp.click(f"[data-do=tpOpen][data-id='{pid}']"); tp.wait_for_selector("text=Versions")
        check(tp.locator("[data-do=tpDel]").count() == 0, "Teacher: cannot delete an approved paper")
        tp.context.close()
        # ---- admin sees it ----
        ap = page(br, 1280, "admin@v.test", "AdminPass123"); papers(ap)
        check(ap.locator(".cl", has_text="Mid-term test").locator(".tag", has_text="Approved").count() == 1, "Admin: sees the approved paper")
        ap.context.close()
        br.close()
finally:
    srv.terminate()
print("ALL PASS" if not errors else f"{len(errors)} FAILED: {errors}")
sys.exit(1 if errors else 0)
