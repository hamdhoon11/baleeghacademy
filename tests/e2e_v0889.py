"""Optional browser test, v0.8.89: results per course. The admin sets up a course; the teacher enters a class test already held; the student sees the
parts and marks so far; the admin publishes; the student sees the final result. At 390 px and 1280 px. Run: python tests/e2e_v0889.py"""
import os, sys, time, subprocess, tempfile, json, urllib.request
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import e2e_shim  # noqa: E402
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp(); DB = os.path.join(tmp, "v.db")
env = dict(os.environ, DATABASE_PATH=DB, ADMIN_EMAIL="admin@v.test", ADMIN_PASSWORD="AdminPass123", PORT="5098", SECRET_KEY="v" * 32, SEED_DEMO="0", FILE_STORAGE="db")
subprocess.run([sys.executable, "seed.py"], cwd=ROOT, env=env, check=True, capture_output=True)
srv = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(2)
BASE = "http://127.0.0.1:5098"; errors = []
OUT = os.environ.get("E2E_SHOTS") or tempfile.gettempdir()
def check(ok, m):
    print("PASS" if ok else "FAIL", m)
    if not ok: errors.append(m)
def api(path, body=None, tok=None, method=None):
    r = urllib.request.Request(BASE + "/api" + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                               headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    return json.load(urllib.request.urlopen(r))
T_AS, T_GB = e2e_shim.subtab("classroom", "assignments"), e2e_shim.subtab("classroom", "gradebook")
try:
    e2e_shim.clear_forced_change(DB)
    adm = api("/auth/login", {"login": "admin@v.test", "password": "AdminPass123"})["token"]
    with sync_playwright() as p:
        br = p.chromium.launch()
        def page(w, who, pw):
            P = br.new_context(viewport={"width": w, "height": 900}).new_page(); P.on("pageerror", lambda e: errors.append(str(e)))
            e2e_shim.login(P, BASE, who, pw, db=DB); return P
        def shot(P, n, w):
            check(P.evaluate("document.documentElement.scrollWidth <= innerWidth"), f"{n} ({w}): no sideways scroll"); P.screenshot(path=os.path.join(OUT, f"v0889-{n}-{w}.png"), full_page=True)
        for w in (390, 1280):
            mk = lambda n, role: api("/users", {"email": f"{n}{w}@v.test", "password": "Password123", "full_name": f"{role.title()} {n} {w}", "role": role, "phone": "7771111"}, adm)["id"]
            t, s, s2 = mk("t", "teacher"), mk("s", "student"), mk("z", "student")
            course = api("/courses", {"name": f"Arabic Level 1 {w}", "monthly_fee_mvr": 0, "status": "open"}, adm)["id"]
            batch = api("/batches", {"course_id": course, "code": f"A{w}", "teacher_id": t, "capacity": 9}, adm)["id"]
            for x in (s, s2): api("/enrollments", {"student_id": x, "batch_id": batch}, adm)
            A = page(w, "admin@v.test", "AdminPass123")
            A.goto(BASE + "/#courses"); A.click(f"[data-do=ecEdit][data-id='{course}']"); A.wait_for_selector("#frs")
            check("Not set up" in A.inner_text("#rs_sum"), f"A new course has no setup ({w})")
            A.fill("#rs_assignments", "20"); A.fill("#rs_class_test", "30"); check("must be 100" in A.inner_text("#rs_sum"), f"The total is counted while typing ({w})")
            A.click("#frs button"); A.wait_for_selector("text=must add up to 100")
            A.fill("#rs_final_test", "50"); check("Total: 100 of 100" in A.inner_text("#rs_sum"), f"100 is right ({w})"); shot(A, "setup", w)
            A.click("#frs button"); A.wait_for_timeout(900)
            check(api(f"/courses/{course}/results-setup", tok=adm)["parts"] == {"assignments": 20, "class_test": 30, "final_test": 50}, f"Setup saved ({w})")
            # teacher: the class test that was held on Google Meet
            T = page(w, f"t{w}@v.test", "Password123"); T.goto(BASE + "/#classroom"); T.click(T_AS); T.wait_for_selector("#fa")
            T.fill("#at", "Class test on Meet"); T.select_option("#ak", "test"); T.fill("#ad", "2026-01-10"); T.fill("#am", "40"); T.click("#fa button")
            T.click("[data-do=selA]"); T.wait_for_selector(f"#g_{s}"); T.fill(f"#g_{s}", "30"); T.fill(f"#g_{s2}", "36"); T.click("[data-do=saveGAll]"); T.wait_for_selector("#gradep .saved[data-err]"); shot(T, "marks", w)
            T.click(T_GB); T.wait_for_selector("#resp"); check("22.5" in T.inner_text("#resp") and T.locator("[data-do=resPub]").count() == 0, f"The teacher sees the marks and cannot publish ({w})")
            S = page(w, f"s{w}@v.test", "Password123"); S.goto(BASE + "/#progress"); S.wait_for_selector(".res"); x = S.inner_text("main")
            check("22.5 / 30" in x and "30 / 40" in x and "Tutorials" not in x and "36" not in x, f"The student sees the course's parts and only their own marks ({w})"); shot(S, "student", w)
            tk = api("/auth/login", {"login": f"t{w}@v.test", "password": "Password123"})["token"]
            for kind, n in (("assignment", 15), ("final_test", 16)):
                i = api(f"/batches/{batch}/assignments", {"title": kind, "kind": kind, "max_points": 20}, tk)["id"]; api(f"/assignments/{i}/grades", {"student_id": s, "grade": n}, tk)
            A.goto(BASE + "/#classroom"); A.wait_for_selector("[data-ch=batch]"); A.select_option("[data-ch=batch]", str(batch))
            A.wait_for_function(f"document.querySelector('[data-ch=batch]').value === '{batch}'"); A.click(T_GB); A.wait_for_selector("[data-do=resPub]")
            check("No mark yet: Final test" in A.inner_text("#resp"), f"The list says what is missing ({w})")
            A.click("[data-do=resPub]"); A.wait_for_selector("dialog[open]"); check("1 student(s) are not ready" in A.inner_text("dialog[open]"), f"Asks first ({w})")
            A.locator("dialog[open] button.btn:not(.alt)").last.click(); A.wait_for_selector("[data-do=resBack]"); shot(A, "gradebook", w)
            S.reload(); S.wait_for_selector(".res"); x = S.inner_text("main"); check("77.5 / 100" in x and "Pass mark reached" in x, f"The student sees the final result ({w})"); shot(S, "final", w)
            for P in (A, T, S): P.context.close()
        br.close()
finally: srv.terminate()
print("ALL PASS" if not errors else f"{len(errors)} problem(s): {errors}"); sys.exit(bool(errors))
