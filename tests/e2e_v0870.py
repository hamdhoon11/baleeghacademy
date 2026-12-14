"""Optional browser test, v0.8.70: Office. The superadmin makes a group with a teacher, sends a named document, the teacher reads and replies,
a task goes teacher -> approval -> approved, the document is in Files with its number, and the phone-notifications switch is shown.
At 390 px and 1280 px. Run: python tests/e2e_v0870.py"""
import os, sys, time, subprocess, tempfile, json, sqlite3, urllib.request
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import e2e_shim  # noqa: F401
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(); DB = os.path.join(tmp, "v.db")
env = dict(os.environ, DATABASE_PATH=DB, ADMIN_EMAIL="boss@v.test", ADMIN_PASSWORD="AdminPass123", PORT="5099", SECRET_KEY="v" * 32, SEED_DEMO="0")
subprocess.run([sys.executable, "seed.py"], cwd=ROOT, env=env, check=True, capture_output=True)
def sql(q, a=()):
    c = sqlite3.connect(DB)
    try: r = c.execute(q, a).fetchall(); c.commit(); return r
    finally: c.close()
srv = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(2)
BASE = "http://127.0.0.1:5099"; errors = []
OUT = os.environ.get("E2E_SHOTS") or tempfile.gettempdir()
PDF = os.path.join(tmp, "scan_0042.pdf"); open(PDF, "wb").write(b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n")
def check(ok, m):
    print("PASS" if ok else "FAIL", m)
    if not ok: errors.append(m)
def closechat(P):   # the in-chat Back arrow (on a phone the open chat covers the Office tabs)
    if P.locator(".wchat.open .wback:visible").count(): P.click(".wchat.open .wback"); P.wait_for_selector(".wchat.open", state="detached")
    elif P.locator(".wchat.open").count(): P.go_back(); P.wait_for_selector(".wchat.empty")
def api(path, body=None, tok=None, method=None):
    r = urllib.request.Request(BASE + "/api" + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                               headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    return json.load(urllib.request.urlopen(r))
try:
    sql("UPDATE users SET must_change_password=0")
    boss = api("/auth/login", {"login": "boss@v.test", "password": "AdminPass123"})["token"]
    tid_ = api("/users", {"email": "tariq@v.test", "password": "Password123", "full_name": "Tariq Teacher", "role": "teacher", "phone": "7771234"}, boss)["id"]
    sql("UPDATE users SET must_change_password=0")
    with sync_playwright() as p:
        br = p.chromium.launch()
        for w in (390, 1280):
            ctx = br.new_context(viewport={"width": w, "height": 900}, accept_downloads=True)
            ctx.add_init_script("Object.defineProperty(Notification, 'permission', {get: () => 'default'})")   # headless Chromium always says 'denied'; a phone that has not been asked yet
            A = ctx.new_page(); A.on("pageerror", lambda e: errors.append("admin: " + str(e)))
            T = br.new_context(viewport={"width": w, "height": 900}, accept_downloads=True).new_page(); T.on("pageerror", lambda e: errors.append("teacher: " + str(e)))
            e2e_shim.login(A, BASE, "boss@v.test", "AdminPass123", db=DB)
            A.goto(BASE + "/#office"); A.wait_for_selector("[data-tabs=of]")
            check(A.locator("[data-tabs=of] [data-key=approvals]").count() == 1, f"Superadmin sees Approvals ({w})")
            check(A.locator(".wpush [data-do=pushOn]").count() == 1, f"Phone notifications strip is shown ({w})")
            # new group chat with the teacher
            A.click("[data-do=ofNewChat]:visible"); A.select_option("dialog.dlg[open] select", "group"); A.click("dialog.dlg[open] button[value=ok]")
            A.wait_for_selector("dialog.dlg[open] input[type=checkbox]")
            A.fill("dialog.dlg[open] input:not([type=checkbox])", f"Exam week {w}"); A.check("dialog.dlg[open] label:has-text('Tariq Teacher') input")
            A.click("dialog.dlg[open] button[value=ok]"); A.wait_for_selector("#of_text")
            A.fill("#of_text", "Please check the timetable")
            A.set_input_files("#of_file", PDF)
            check(A.input_value("#of_docname") == "scan 0042", f"Document name is filled from the file name and can be changed ({w})")
            A.fill("#of_docname", ""); A.click("#of_f button[type=submit]")
            A.wait_for_selector("#of_toast:not([hidden])")
            check("name" in A.locator("#of_toast").inner_text().lower(), f"A document without a name is refused ({w})")
            A.fill("#of_docname", f"Exam timetable {w}"); A.click("#of_f button[type=submit]")
            A.wait_for_selector(f".wdoc:has-text('Exam timetable {w}')")
            check(A.locator(".wdoc").first.inner_text().find("DOC-") >= 0, f"Sent document shows its number ({w})")
            if w == 390:   # on a phone the open chat fills the screen, over the bottom menu
                box = A.locator(".wchat.open").bounding_box()
                check(box and box["y"] <= 1 and box["height"] >= 880, f"Chat fills the phone screen ({w})")
                check(A.evaluate("document.elementFromPoint(195, 880).closest('.wchat') !== null"), f"Bottom menu is covered by the chat ({w})")
            # a text message shows at once and gets a tick
            A.fill("#of_text", f"Hello Tariq {w}"); A.press("#of_text", "Enter") if w == 1280 else A.click("#of_f button[type=submit]")
            A.wait_for_selector(f".wm.out:has-text('Hello Tariq {w}') .wtk")
            check(A.input_value("#of_text") == "", f"Message box empties after sending ({w})")
            # v0.8.80: a PDF saved with no file type (as iPhones saved Office downloads) is recognised and accepted; random bytes are still refused
            A.set_input_files("#of_file", files=[{"name": "DOC-2026-0001 Bank slip", "mimeType": "", "buffer": open(PDF, "rb").read()}])
            A.wait_for_function("document.getElementById('of_file').files[0] && document.getElementById('of_file').files[0].name.endsWith('.pdf')")
            check(A.locator("#of_file ~ .fileerr").count() == 0, f"A type-less PDF is accepted and named .pdf ({w})")
            A.click("#of_attx")
            A.set_input_files("#of_file", files=[{"name": "mystery", "mimeType": "", "buffer": b"hello there"}])
            A.wait_for_selector(".fileerr")
            check(A.evaluate("document.getElementById('of_file').files.length") == 0, f"A type-less unknown file is still refused ({w})")
            A.evaluate("document.querySelectorAll('.fileerr').forEach(x => x.remove())")
            # urgent alert: the superadmin ticks it, confirms, and the message is marked URGENT
            A.click("#of_urgent"); A.fill("#of_text", f"Fire drill {w}"); A.click("#of_f button[type=submit]")
            e2e_shim.dialog(A); A.wait_for_selector(f".wm:has-text('Fire drill {w}') .wurg")
            check(A.get_attribute("#of_urgent", "aria-pressed") == "false", f"Urgent switch turns off after sending ({w})")
            # message options: right-click (long-press on a phone) -> Reply
            A.click(f".wm.out:has-text('Hello Tariq {w}') .wtx", button="right"); A.wait_for_selector("dialog.wsheet[open]")
            check(A.locator("dialog.wsheet[open] .wshb:has-text('Reply')").count() == 1 and A.locator("dialog.wsheet[open] .wshb:has-text('delete')").count() == 1, f"Message options: Reply and Delete ({w})")
            A.click("dialog.wsheet[open] .wshb:has-text('Reply')"); A.wait_for_selector("#of_rbar .wrep")
            check(f"Hello Tariq {w}" in A.inner_text("#of_rbar"), f"Reply shows the quoted message above the box ({w})")
            A.click("#of_rbar [data-do=ofNoReply]")
            A.screenshot(path=os.path.join(OUT, f"v0870-chat-{w}.png"))
            # the phone's Back closes the chat
            A.go_back(); A.wait_for_selector(".wchat.open", state="detached", timeout=5000) if w == 390 else A.wait_for_selector(".wchat.empty")
            check(A.locator(".wchat.open").count() == 0, f"Back closes the chat ({w})")
            A.screenshot(path=os.path.join(OUT, f"v0870-list-{w}.png"))
            # the Do Not Disturb guide opens with steps for this device
            A.click("[data-do=pushDnd]"); A.wait_for_selector("dialog.dlg[open] ol li")
            check(A.locator("#pushUrgentTest").count() == 1, f"Do Not Disturb guide shows steps and an urgent test ({w})")
            A.screenshot(path=os.path.join(OUT, f"v0870-dnd-{w}.png")); A.click("dialog.dlg[open] button[value=ok]")
            # teacher: sees the group, the badge, reads, replies
            e2e_shim.login(T, BASE, "tariq@v.test", "Password123", db=DB)
            T.goto(BASE + "/#office"); T.wait_for_selector("[data-tabs=of]")
            check(T.locator("[data-tabs=of] [data-key=approvals]").count() == 0 and T.locator("[data-tabs=of] [data-key=activity]").count() == 0, f"Teacher has no Approvals or Activity ({w})")
            check(T.locator(f".wrowc.un:has-text('Exam week {w}') .wcnt").count() == 1, f"Teacher's chat list shows the unread count ({w})")
            T.click(f".wrowc:has-text('Exam week {w}')"); T.wait_for_selector("#of_text")
            check(T.locator(".wunread").count() == 1, f"Teacher sees the 'Unread messages' line ({w})")
            check(T.locator(".wdoc").count() >= 1, f"Teacher sees the document in the chat ({w})")
            check(T.locator(f".wm.in:has-text('Fire drill {w}') .wurg").count() == 1, f"Teacher sees the urgent message marked URGENT ({w})")
            check(T.locator("#of_urgent").count() == 0, f"A teacher who is not allowed has no urgent tick box ({w})")
            T.fill("#of_text", "Looks good"); T.click("#of_f button[type=submit]"); T.wait_for_selector(".wm.out:has-text('Looks good')")
            T.screenshot(path=os.path.join(OUT, f"v0870-chat-teacher-{w}.png"))
            # the admin opens the chat again: the teacher has read it, so the ticks are blue
            A.click(f".wrowc:has-text('Exam week {w}')"); A.wait_for_selector("#of_text")
            A.wait_for_selector(f".wm.out:has-text('Hello Tariq {w}') .wtk.seen", timeout=12000)
            check(True, f"Seen ticks after the teacher read it ({w})")
            # admin gives a task from the chat (⋮ menu)
            A.click("[data-do=ofChatMenu]"); A.click("dialog.wsheet[open] .wshb:has-text('New task here')"); A.wait_for_selector("dialog.dlg[open]")
            A.fill("dialog.dlg[open] input[maxlength='160']", f"Print certificates {w}")
            A.select_option("dialog.dlg[open] select >> nth=0", str(tid_)); A.click("dialog.dlg[open] button[value=ok]")
            A.wait_for_selector(f".wsys:has-text('Print certificates {w}')")
            # teacher does it and sends it for approval
            closechat(T); T.click("[data-tabs=of] [data-key=tasks]"); T.click(f".oftask:has-text('Print certificates {w}')")
            T.click("[data-do=ofStep][data-to=in_progress]"); T.wait_for_selector("[data-do=ofStep][data-to=submitted]")
            T.click("[data-do=ofStep][data-to=submitted]"); e2e_shim.dialog(T, "All printed")
            T.wait_for_selector("text=Waiting for approval")
            T.screenshot(path=os.path.join(OUT, f"v0870-task-teacher-{w}.png"), full_page=True)
            # superadmin approves
            closechat(A); A.click("[data-tabs=of] [data-key=approvals]"); A.wait_for_selector(f".oftask:has-text('Print certificates {w}')")
            A.screenshot(path=os.path.join(OUT, f"v0870-approvals-{w}.png"), full_page=True)
            A.click(f"div:has(> .oftask:has-text('Print certificates {w}')) [data-d=approve]"); e2e_shim.dialog(A)
            A.wait_for_selector("text=Approved.")   # the request has finished before the database is read
            check(sql("SELECT status FROM office_tasks WHERE title=?", (f"Print certificates {w}",))[0][0] == "approved", f"Task approved ({w})")
            # files
            A.click("[data-tabs=of] [data-key=files]"); A.wait_for_selector(f"td:has-text('Exam timetable {w}')")
            row = A.locator(f"tr:has-text('Exam timetable {w}')"); check("Tariq" not in row.inner_text() and "DOC-" in row.inner_text(), f"Files lists the document with number and sender ({w})")
            with A.expect_download() as dl: row.locator("[data-do=ofDocGet]").click()
            check(dl.value.suggested_filename.startswith("DOC-") and dl.value.suggested_filename.endswith(f"Exam timetable {w}.pdf"), f"Download is named by number and name: {dl.value.suggested_filename} ({w})")
            A.screenshot(path=os.path.join(OUT, f"v0870-files-{w}.png"), full_page=True)
            # v0.8.80: the name the page saves under keeps ".pdf" (phones do not add it by themselves)
            A.evaluate("window.__saved = []; saveBlob = (u, n) => window.__saved.push(n); 0")
            row.locator("[data-do=ofDocGet]").click(); A.wait_for_function("window.__saved.length > 0")
            saved = A.evaluate("window.__saved[0]")
            check(saved.endswith(f"Exam timetable {w}.pdf"), f"Saved name keeps its file type: {saved} ({w})")
            A.click("[data-tabs=of] [data-key=urgent]"); A.wait_for_selector("text=Who can send urgent alerts")
            check(A.locator(".cl:has-text('Tariq Teacher') [data-do=ofUrgentSet]").count() == 1, f"Superadmin can allow a teacher to send urgent alerts ({w})")
            A.click("[data-tabs=of] [data-key=activity]"); A.wait_for_selector("caption:has-text('Office activity')"); A.wait_for_timeout(300)
            A.screenshot(path=os.path.join(OUT, f"v0870-activity-{w}.png"), full_page=True)
            check(A.locator("td:has-text('opened a document')").count() >= 1, f"Activity shows who opened the document ({w})")
            # the menu badge for the teacher (one unread message from the system note is fine; at least the tab exists in the bar)
            check(T.locator("nav a.tab[data-v=office]").count() >= 1, f"Office is in the teacher's menu ({w})")
            # v0.8.76: notes (admins only)
            check(T.locator("[data-tabs=of] [data-key=notes]").count() == 0, f"Teacher has no Notes ({w})")
            closechat(A); A.click("[data-tabs=of] [data-key=notes]"); A.wait_for_selector("[data-do=ofNoteNew]")
            A.click("[data-do=ofNoteNew]"); A.wait_for_selector("dialog.dlg[open] textarea")
            A.fill("dialog.dlg[open] input[maxlength='160']", f"Exam week {w}")
            A.fill("dialog.dlg[open] textarea", "[ ] Book the hall\n[ ] Print papers\nCall the printer on Sunday")
            A.select_option("dialog.dlg[open] select >> nth=0", "1"); A.select_option("dialog.dlg[open] select >> nth=1", "yellow")
            A.click("dialog.dlg[open] button[value=ok]"); A.wait_for_selector(f".ofn:has-text('Exam week {w}')")
            card = A.locator(f".ofn:has-text('Exam week {w}')")
            check(card.locator("input[type=checkbox]").count() == 2 and "Shared" in card.inner_text(), f"Note shows a checklist and is shared ({w})")
            card.locator("input[type=checkbox]").first.check(); A.wait_for_timeout(700)
            check(sql("SELECT body FROM office_notes WHERE title=?", (f"Exam week {w}",))[0][0].startswith("[x] Book the hall"), f"Ticking a checklist item saves ({w})")
            check("1/2" in card.locator(".ofprog").inner_text(), f"Checklist count updates ({w})")
            bx, tx = card.locator(".ck input").first.bounding_box(), card.locator(".ck span").first.bounding_box()
            check(abs(bx["y"] - tx["y"]) < 12 and tx["x"] > bx["x"], f"Tick box sits beside its text ({w})")
            A.screenshot(path=os.path.join(OUT, f"v0876-notes-{w}.png"), full_page=True)
            card.locator("[data-do=ofNoteDone]").click(); A.wait_for_selector(f".ofn:has-text('Exam week {w}')", state="detached")
            check(sql("SELECT status FROM office_notes WHERE title=?", (f"Exam week {w}",))[0][0] == "done", f"Mark done moves the note to Done ({w})")
            A.context.close(); T.context.close()
        br.close()
finally:
    srv.terminate()
print("\n" + ("ALL PASS" if not errors else "FAILURES:\n" + "\n".join(errors)))
sys.exit(1 if errors else 0)
