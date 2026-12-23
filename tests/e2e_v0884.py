"""Optional browser test, v0.8.84: Classroom -> Outline and rules. The admin uploads an outline (course) and rules (every batch); the teacher opens
them from the notification and has no upload or delete; the student sees them on top of Materials and opens one; the admin deletes one.
At 390 px and 1280 px. Run: python tests/e2e_v0884.py"""
import os, sys, time, subprocess, tempfile, json, urllib.request
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import e2e_shim  # noqa: F401
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(); DB = os.path.join(tmp, "v.db")
env = dict(os.environ, DATABASE_PATH=DB, ADMIN_EMAIL="admin@v.test", ADMIN_PASSWORD="AdminPass123", PORT="5099", SECRET_KEY="v" * 32, SEED_DEMO="0", FILE_STORAGE="db")
subprocess.run([sys.executable, "seed.py"], cwd=ROOT, env=env, check=True, capture_output=True)
srv = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(2)
BASE = "http://127.0.0.1:5099"; errors = []
OUT = os.environ.get("E2E_SHOTS") or tempfile.gettempdir()
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
def check(ok, m):
    print("PASS" if ok else "FAIL", m)
    if not ok: errors.append(m)
def api(path, body=None, tok=None):
    r = urllib.request.Request(BASE + "/api" + path, data=json.dumps(body).encode() if body is not None else None,
                               headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    return json.load(urllib.request.urlopen(r))
TAB = e2e_shim.subtab("classroom", "class_docs")
try:
    e2e_shim.clear_forced_change(DB)
    adm = api("/auth/login", {"login": "admin@v.test", "password": "AdminPass123"})["token"]
    with sync_playwright() as p:
        br = p.chromium.launch()
        def page(w, who, pw):
            P = br.new_context(viewport={"width": w, "height": 900}).new_page(); P.on("pageerror", lambda e: errors.append(str(e)))
            e2e_shim.login(P, BASE, who, pw, db=DB); return P
        def fits(P, m): check(P.evaluate("document.documentElement.scrollWidth <= innerWidth"), m + ": no sideways scroll")
        for w in (390, 1280):
            mk = lambda n, role: api("/users", {"email": f"{n}{w}@v.test", "password": "Password123", "full_name": f"{role.title()} {w}", "role": role, "phone": "7771111"}, adm)["id"]
            t, s = mk("t", "teacher"), mk("s", "student")
            course = api("/courses", {"name": f"Arabic {w}", "monthly_fee_mvr": 0, "status": "open"}, adm)["id"]
            batch = api("/batches", {"course_id": course, "code": f"A{w}", "teacher_id": t, "capacity": 9}, adm)["id"]
            api("/enrollments", {"student_id": s, "batch_id": batch}, adm)
            A = page(w, "admin@v.test", "AdminPass123")
            A.goto(BASE + "/#classroom"); A.wait_for_selector("[data-ch=batch]"); A.select_option("[data-ch=batch]", str(batch))
            A.wait_for_function(f"document.querySelector('[data-ch=batch]').value === '{batch}'"); A.click(TAB); A.wait_for_selector("#cd_f")
            check(A.input_value("#cd_s") == "course", f"An outline is for the course by default ({w})")
            A.click("#fcd button"); A.wait_for_selector("#fcd [role=alert], .msg.err")
            check("Choose the file" in A.inner_text("main"), f"No file: asked for one ({w})")
            f = {"mimeType": "application/pdf", "buffer": PDF}
            A.set_input_files("#cd_f", {"name": "outline.pdf", **f}); A.fill("#cd_t", f"Outline {w}"); A.fill("#cd_n", "Week by week plan")
            A.click("#fcd button"); A.wait_for_selector(f"#cd_outline:has-text('Outline {w}')")
            A.select_option("#cd_k", "rules"); check(A.input_value("#cd_s") == "all", f"Rules are for every batch by default ({w})")
            A.set_input_files("#cd_f", {"name": "rules.pdf", **f}); A.fill("#cd_t", f"Rules {w}")
            A.click("#fcd button"); A.wait_for_selector(f"#cd_rules .cl:has-text('Rules {w}')")
            fits(A, f"Admin ({w})"); A.screenshot(path=os.path.join(OUT, f"v0884-admin-{w}.png"), full_page=True)
            # teacher: from the bell
            T = page(w, f"t{w}@v.test", "Password123")
            T.click("#bell"); T.click(f"#npanel .it:has-text('Outline {w}')"); T.wait_for_selector("#cd_outline")
            x = T.inner_text("main"); check(f"Outline {w}" in x and f"Rules {w}" in x, f"The notification opens the teacher's Outline and rules ({w})")
            check(T.locator("#fcd, [data-do=cdDel]").count() == 0, f"The teacher has no upload or delete ({w})")
            check(e2e_shim.preview_bytes(T, f"#cd_rules .cl:has-text('Rules {w}') [data-do=cdOpen]") == PDF, f"The teacher opens the rules ({w})")
            fits(T, f"Teacher ({w})"); T.screenshot(path=os.path.join(OUT, f"v0884-teacher-{w}.png"), full_page=True); T.context.close()
            # student: Materials
            S = page(w, f"s{w}@v.test", "Password123")
            S.goto(BASE + "/#materials"); S.wait_for_selector("#cdp"); x = S.inner_text("#cdp")
            check(f"Outline {w}" in x and f"Rules {w}" in x and "Week by week plan" in x, f"The student sees both on Materials ({w})")
            check(S.locator("[data-do=cdDel]").count() == 0, f"The student cannot delete ({w})")
            check(e2e_shim.preview_bytes(S, f"#cdp .cl:has-text('Outline {w}') [data-do=cdOpen]") == PDF, f"The student opens the outline ({w})")
            fits(S, f"Student ({w})"); S.screenshot(path=os.path.join(OUT, f"v0884-student-{w}.png"), full_page=True); S.context.close()
            # delete asks first
            A.click(f"#cd_rules .cl:has-text('Rules {w}') [data-do=cdDel]"); A.wait_for_selector("dialog.dlg[open]")
            check("every batch of the academy" in A.inner_text("dialog.dlg[open]"), f"Delete says it is for every batch ({w})")
            e2e_shim.dialog(A); A.wait_for_selector(f"#cd_rules .cl:has-text('Rules {w}')", state="detached")
            check(len([d for d in api("/class-docs", None, adm) if d["title"] == f"Rules {w}"]) == 0, f"Deleted ({w})"); A.context.close()
        br.close()
finally:
    srv.terminate()
print("\n" + ("ALL PASS" if not errors else "FAILURES:\n" + "\n".join(errors)))
sys.exit(1 if errors else 0)
