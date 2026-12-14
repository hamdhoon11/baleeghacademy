"""Optional browser test, v0.8.78: Office -> Updates. At 390 px and 1280 px: the admin is told about the version running now (bell), the
notification opens Office -> Updates at that version, the newest version is open with its sections and folded technical details, older
versions load when opened, search filters the list, the "(1)" goes once seen. A teacher has no Updates tab. Run: python tests/e2e_v0877.py"""
import os, sys, time, subprocess, tempfile, json, sqlite3, urllib.request
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import e2e_shim  # noqa: F401
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); import portalupdates as P
CUR = P.load(ROOT)[0]
tmp = tempfile.mkdtemp(); DB = os.path.join(tmp, "v.db")
env = dict(os.environ, DATABASE_PATH=DB, ADMIN_EMAIL="admin@v.test", ADMIN_PASSWORD="AdminPass123", PORT="5098", SECRET_KEY="w" * 32, SEED_DEMO="0")
subprocess.run([sys.executable, "seed.py"], cwd=ROOT, env=env, check=True, capture_output=True)
def sql(q, a=()):
    c = sqlite3.connect(DB)
    try: r = c.execute(q, a).fetchall(); c.commit(); return r
    finally: c.close()
sql("UPDATE users SET must_change_password=0")
srv = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(2)
BASE = "http://127.0.0.1:5098"; errors = []
OUT = os.environ.get("E2E_SHOTS") or tempfile.gettempdir()
def check(ok, m):
    print("PASS" if ok else "FAIL", m)
    if not ok: errors.append(m)
def api(path, body=None, tok=None):
    r = urllib.request.Request(BASE + "/api" + path, data=json.dumps(body).encode() if body is not None else None,
                               headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    return json.load(urllib.request.urlopen(r))
try:
    adm = api("/auth/login", {"login": "admin@v.test", "password": "AdminPass123"})["token"]
    for w in (390, 1280):
        api("/users", {"email": f"a{w}@v.test", "password": "Password123", "full_name": f"Admin {w}", "role": "admin", "phone": "7771234"}, adm)
    api("/users", {"email": "t@v.test", "password": "Password123", "full_name": "Teacher Tee", "role": "teacher", "phone": "7771234"}, adm)
    sql("UPDATE users SET must_change_password=0")
    api("/office/summary", None, adm)                     # the first admin visit after the version goes live tells every admin
    with sync_playwright() as p:
        br = p.chromium.launch()
        for w in (390, 1280):
            ctx = br.new_context(viewport={"width": w, "height": 900}); pg = ctx.new_page(); pg.on("pageerror", lambda e: errors.append(str(e)))
            e2e_shim.login(pg, BASE, f"a{w}@v.test", "Password123", db=DB)
            pg.wait_for_selector("#bell"); pg.wait_for_timeout(800)
            pg.click("#bell"); it = pg.locator(f"button.it[data-kind=portal_update]")
            it.first.wait_for()
            check(f"Portal updated: v{CUR['version']}" in it.first.inner_text(), f"Bell: Portal updated: v{CUR['version']} ({w})")
            it.first.click(); pg.wait_for_selector("details.upc")
            tab = pg.locator("[data-tabs=of] [data-key=updates]")
            check(tab.get_attribute("aria-selected") == "true" or "on" in (tab.get_attribute("class") or ""), f"The notification opens Office → Updates ({w})")
            top = pg.locator("details.upc").first
            check(top.get_attribute("data-ver") == CUR["version"] and top.get_attribute("open") is not None, f"Newest version first and open ({w})")
            check("New" in top.locator(":scope > summary").inner_text() and "Running now" in top.locator(":scope > summary").inner_text(), f"Marked New and Running now ({w})")
            top.locator(".upb h3").first.wait_for()
            tech = top.locator("details.uptech")
            check(tech.count() == 1 and tech.get_attribute("open") is None, f"Technical details folded away ({w})")
            old = pg.locator('details.upc[data-ver="0.8.71"]')
            old.locator(":scope > summary").click(); old.locator(".upb h3").first.wait_for()
            check("The chat list" in old.locator(".upb").inner_text() and old.locator(".upb ul ul").count() > 0, f"An older version opens with nested lists ({w})")
            pg.evaluate("window.scrollTo(0,0)"); pg.screenshot(path=os.path.join(OUT, f"v0878-list-{w}.png"), full_page=False)
            pg.fill("#up_q", "test papers"); pg.wait_for_timeout(200)
            vis = pg.locator("details.upc:not(.upnone)")
            check(vis.count() >= 1 and all("test papers" in x.lower() for x in vis.locator(".upt").all_text_contents()), f"Search filters the list ({w})")
            pg.fill("#up_q", "zzzz nothing"); pg.wait_for_timeout(200)
            check(pg.locator("#up_none").is_visible(), f"'No update matches' when nothing matches ({w})")
            pg.screenshot(path=os.path.join(OUT, f"v0878-updates-{w}.png"), full_page=False)
            pg.click("[data-tabs=of] [data-key=chats]"); pg.wait_for_timeout(500)
            check("(" not in pg.locator("[data-tabs=of] [data-key=updates]").inner_text(), f"Updates no longer counted once seen ({w})")
            ctx.close()
        # v0.8.79: the superadmin has eight Office tabs; on a phone every one of them must be on screen (they wrap, no sideways scrolling)
        ctx = br.new_context(viewport={"width": 390, "height": 900}); pg = ctx.new_page()
        e2e_shim.login(pg, BASE, "admin@v.test", "AdminPass123", db=DB)
        pg.goto(BASE + "/#office"); pg.wait_for_selector("[data-tabs=of]")
        keys = pg.locator("[data-tabs=of] [data-key]").evaluate_all("els => els.filter(e => { const r = e.getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth; }).map(e => e.dataset.key)")
        check(len(keys) == 8 and "updates" in keys and "urgent" in keys, f"Superadmin on a phone sees all eight Office tabs: {keys}")
        ctx.close()
        ctx = br.new_context(viewport={"width": 390, "height": 900}); pg = ctx.new_page()
        e2e_shim.login(pg, BASE, "t@v.test", "Password123", db=DB)
        pg.goto(BASE + "/#office"); pg.wait_for_selector("[data-tabs=of]")
        check(pg.locator("[data-tabs=of] [data-key=updates]").count() == 0, "A teacher has no Updates tab")
        ctx.close(); br.close()
finally:
    srv.terminate()
print("\nALL PASS" if not errors else f"\n{len(errors)} PROBLEM(S): {errors}")
sys.exit(1 if errors else 0)
