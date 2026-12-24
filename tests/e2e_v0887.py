"""Optional browser test, v0.8.87: a meeting with three people at once (Chrome's pretend camera and microphone) over real direct connections: an admin
(computer), a teacher (co-host, computer) and a student (390 px). Setting up, joining, being heard and seen, slides from a PDF, sharing a screen, messages,
hands, mute, remove, let back in, a reload, end, who came. Then the LiveKit way with a stand-in for its library (no LiveKit server is available to tests),
and the real library against an address that does not answer. Run: python tests/e2e_v0887.py"""
import os, sys, time, subprocess, tempfile, json, sqlite3, urllib.request, io, datetime as dt
from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import e2e_shim
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.environ.get("E2E_SHOTS") or tempfile.gettempdir(); errors = []
def check(ok, m):
    print("PASS" if ok else "FAIL", m, flush=True)
    if not ok: errors.append(m)
def start(port, **more):
    db = os.path.join(tempfile.mkdtemp(), "v.db")
    env = dict(os.environ, DATABASE_PATH=db, ADMIN_EMAIL="admin@v.test", ADMIN_PASSWORD="AdminPass123", PORT=str(port), SECRET_KEY="v" * 32, SEED_DEMO="0", **more)
    subprocess.run([sys.executable, "seed.py"], cwd=ROOT, env=env, check=True, capture_output=True)
    c = sqlite3.connect(db); c.execute("UPDATE users SET must_change_password=0"); c.commit(); c.close()
    s = subprocess.Popen([sys.executable, "app.py"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(2); return s, db, f"http://127.0.0.1:{port}"
def api(base, path, body=None, tok=None):
    r = urllib.request.Request(base + "/api" + path, data=json.dumps(body).encode() if body is not None else None, headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    return json.load(urllib.request.urlopen(r))
def pdf():
    from reportlab.pdfgen import canvas
    b = io.BytesIO(); c = canvas.Canvas(b, pagesize=(960, 540))
    for n, col in ((1, (.05, .4, .45)), (2, (.75, .3, .15)), (3, (.2, .5, .2))):
        c.setFillColorRGB(*col); c.rect(0, 0, 960, 540, fill=1, stroke=0); c.setFillColorRGB(1, 1, 1); c.setFont("Helvetica-Bold", 60); c.drawString(80, 260, f"Orientation {n}"); c.showPage()
    c.save(); return b.getvalue()
def people(base):
    adm = api(base, "/auth/login", {"login": "admin@v.test", "password": "AdminPass123"})["token"]
    mk = lambda e, n, r: api(base, "/users", {"email": e, "password": "Password123", "full_name": n, "role": r}, adm)["id"]
    t = mk("t@v.test", "Silah Teacher", "teacher"); s = mk("s@v.test", "Aishath Nadha", "student"); mk("i@v.test", "Shua Invigilator", "invigilator")
    course = api(base, "/courses", {"name": "Dhivehi", "status": "open"}, adm)["id"]; b = api(base, "/batches", {"course_id": course, "code": "DL1", "capacity": 20, "status": "running"}, adm)["id"]
    api(base, "/enrollments", {"student_id": s, "batch_id": b}, adm); return adm, t, s, b
SEEN = """(sel)=>{const v=document.querySelector(sel);if(!v||!v.videoWidth)return null;const c=document.createElement('canvas');c.width=c.height=9;const g=c.getContext('2d');g.drawImage(v,v.videoWidth*.8,v.videoHeight*.8,9,9,0,0,9,9);return [...g.getImageData(4,4,1,1).data].slice(0,3)}"""
def until(pg, fn, ms=20000):
    end = time.time() + ms / 1000
    while time.time() < end:
        try:
            if fn(): return True
        except Exception as x:
            if "closed" in str(x): raise
        pg.wait_for_timeout(250)
    return False
near = lambda a, b: bool(a) and all(abs(x - y) < 45 for x, y in zip(a, b))

srv, DB, BASE = start(5107); srv2 = None
try:
    adm, tid, sid, bid = people(BASE)
    with sync_playwright() as p:
        br = p.chromium.launch(args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required", "--auto-select-desktop-capture-source=Entire screen"])
        def person(base, db, who, pw, w, js=None, h=800):
            cx = br.new_context(viewport={"width": w, "height": h}, permissions=["camera", "microphone"], has_touch=w < 500)
            if js: cx.add_init_script(js)
            pg = cx.new_page(); pg.on("pageerror", lambda e: errors.append(f"{who}: {e}")); pg.on("dialog", lambda d: d.accept())
            pg.on("response", lambda r: errors.append(f"{who}: {r.status} {r.url}") if r.status >= 500 or (r.status in (400, 403, 404) and "/api/" in r.url) else None)
            e2e_shim.login(pg, base, who, pw, db=db); return pg
        A = person(BASE, DB, "admin@v.test", "AdminPass123", 1280); T = person(BASE, DB, "t@v.test", "Password123", 1280); S = person(BASE, DB, "s@v.test", "Password123", 390)
        # ---- setting up ----
        A.goto(BASE + "/#meeting_room"); A.wait_for_selector("text=Meetings can hold up to 8 people"); A.click("summary:has-text('Set up a meeting')")
        A.fill("#mr_title", "Orientation, Dhivehi Level 1"); A.select_option("#mr_batch", str(bid)); A.check(f"input[name=mr_host][value='{tid}']"); A.fill("#mr_note", "Bring your questions.")
        A.screenshot(path=os.path.join(OUT, "v0887-setup.png"), full_page=True)
        A.select_option("#mr_when", "now"); check(not A.is_visible("#mr_date"), "Now: no date is asked"); A.click("#mrf button.alt"); A.wait_for_selector("#ftroom .mr-tile"); check(True, "Set up for now: the admin is in the room at once")
        # ---- joining ----
        S.goto(BASE + "/#meeting_room"); S.wait_for_selector("text=On now: 1 inside"); S.screenshot(path=os.path.join(OUT, "v0887-list-phone.png")); S.click("[data-do=mrJoin]"); S.wait_for_selector("#ftroom .mr-tile")
        T.goto(BASE + "/#meeting_room"); T.click("[data-do=mrJoin]")
        for P, n in ((A, "admin"), (T, "teacher"), (S, "student")): check(until(P, lambda: P.locator(".mr-tile").count() == 3 and P.locator(".mr-net:visible").count() == 0, 30000), f"The {n} is connected to the other two")
        # ---- voice and camera ----
        level = lambda P, uid: P.evaluate("""async u=>{const a=document.querySelector(`audio[data-k="m${u}"]`);if(!a||!a.srcObject||a.paused)return -1;const x=new AudioContext();await x.resume();const n=x.createAnalyser();x.createMediaStreamSource(a.srcObject).connect(n);let m=0;for(let i=0;i<25;i++){await new Promise(r=>setTimeout(r,80));const d=new Uint8Array(n.fftSize);n.getByteTimeDomainData(d);m=Math.max(m,...d.map(v=>Math.abs(v-128)))}x.close();return m}""", uid)
        check(level(A, sid) <= 2, "Everyone joins with the microphone off"); S.click("[data-mr=mic]"); S.wait_for_selector("[data-mr=mic][aria-pressed=true]")
        check(until(A, lambda: level(A, sid) > 5), "The student speaks: the admin hears it"); check(until(T, lambda: level(T, sid) > 5), "and so does the teacher"); check(until(A, lambda: A.locator(f".mr-tile.talk[data-u='{sid}']").count() == 1), "The tile of who speaks is marked")
        S.click("[data-mr=cam]"); T.click("[data-mr=cam]")
        moving = lambda P, uid: P.evaluate("u=>{const v=document.querySelector(`.mr-tile[data-u='${u}'] video`);return v&&!v.hidden&&v.videoWidth>0&&v.currentTime>0}", uid)
        check(until(A, lambda: moving(A, sid) and moving(A, tid)), "The admin sees both cameras"); check(until(S, lambda: moving(S, tid)), "The student sees the teacher's camera"); A.wait_for_timeout(700); A.screenshot(path=os.path.join(OUT, "v0887-room.png")); S.screenshot(path=os.path.join(OUT, "v0887-room-phone.png"))
        # ---- slides ----
        check(not S.is_visible("[data-mr=present]"), "A student has no Present button when only hosts present")
        f = os.path.join(tempfile.mkdtemp(), "orientation.pdf"); open(f, "wb").write(pdf())
        A.click("[data-mr=present]"); A.wait_for_selector(".mr-menu:visible"); A.screenshot(path=os.path.join(OUT, "v0887-menu.png")); A.set_input_files(".mr-menu input", f); A.wait_for_selector(".mr-pg:has-text('1 / 3')")
        check(until(S, lambda: near(S.evaluate(SEEN, ".mr-stage video"), (13, 102, 115))), "Slides from a PDF: the student sees page 1")
        A.click("[data-mr=page][data-by='1']"); check(until(S, lambda: near(S.evaluate(SEEN, ".mr-stage video"), (191, 77, 38))) and until(T, lambda: near(T.evaluate(SEEN, ".mr-stage video"), (191, 77, 38))), "Next page: the student and the teacher see page 2")
        A.keyboard.press("ArrowRight"); A.wait_for_selector(".mr-pg:has-text('3 / 3')"); A.keyboard.press("ArrowLeft"); A.wait_for_selector(".mr-pg:has-text('2 / 3')"); check(True, "The arrow keys turn the pages"); A.wait_for_timeout(1500)
        A.screenshot(path=os.path.join(OUT, "v0887-present.png")); S.screenshot(path=os.path.join(OUT, "v0887-present-phone.png"))
        # someone who reloads in the middle still gets the picture
        S.reload(); S.wait_for_selector("[data-do=mrJoin]"); S.click("[data-do=mrJoin]"); check(until(S, lambda: near(S.evaluate(SEEN, ".mr-stage video"), (191, 77, 38)), 30000), "After a reload in the middle the student sees the page again")
        # ---- the co-host takes over with a shared screen ----
        T.click("[data-mr=present]"); T.click("[data-mr=screen]"); T.wait_for_selector(".mr-cap:has-text('You are presenting')"); check(until(T, lambda: T.evaluate("()=>{const v=document.querySelector('.mr-stage video');return v&&v.videoWidth>0&&!v.paused&&v.currentTime>0}")), "v0.8.88: who shares a screen sees it too"); T.wait_for_timeout(500); T.screenshot(path=os.path.join(OUT, "v0888-own-screen.png")); A.wait_for_selector("text=Your presentation was stopped"); check(until(A, lambda: A.evaluate("()=>{const v=document.querySelector('.mr-stage video');return v&&v.videoWidth>0}")), "The teacher shares a screen and takes over; the admin sees it")
        T.click("[data-mr=present]"); check(until(A, lambda: not A.is_visible(".mr-stage")) and until(S, lambda: not S.is_visible(".mr-stage")), "Stop presenting: the stage closes for everyone")
        # ---- messages and hands ----
        S.click(".ft-bot [data-mr=side][data-k=chat]"); S.fill("#mr_msg", "When is the first class?"); S.click(".ft-cf button"); check(until(A, lambda: A.inner_text(".ft-un") == "1"), "A message: the admin sees a count of 1"); A.click(".ft-bot [data-mr=side][data-k=chat]"); A.wait_for_selector(".ft-msgs li:has-text('When is the first class?')"); S.screenshot(path=os.path.join(OUT, "v0887-chat-phone.png")); S.click("[data-side=chat] .ft-ch button")
        S.click("[data-mr=hand]"); check(until(A, lambda: A.locator(".mr-tile.hand").count() == 1), "A raised hand shows on the tile"); A.click(".ft-bot [data-mr=side][data-k=people]"); A.click(".mr-ppl li:has-text('Aishath') [data-a=lower]"); check(until(S, lambda: S.get_attribute("[data-mr=hand]", "aria-pressed") == "false"), "The host lowers the hand")
        # ---- mute, let everyone present, remove, let back in ----
        S.click("[data-mr=mic]"); A.wait_for_selector(".mr-ppl li:has-text('Aishath') [data-a=mute]"); A.screenshot(path=os.path.join(OUT, "v0887-people.png")); A.click("[data-mr=muteAll]"); S.wait_for_selector("text=A host has turned your microphone off"); check(S.get_attribute("[data-mr=mic]", "aria-pressed") == "false" and until(A, lambda: level(A, sid) <= 2), "Mute everyone: the student is off and silent")
        A.click("[data-mr=rule]"); check(until(S, lambda: S.is_visible("[data-mr=present]")), "Let everyone present: the student gets the button")
        S.click("[data-mr=present]"); check(S.locator(".mr-menu [data-mr=screen]").count() == 1 and S.locator(".mr-menu input[type=file]").count() == 1, "with slides or pictures to choose"); S.set_input_files(".mr-menu input", f); check(until(A, lambda: near(A.evaluate(SEEN, ".mr-stage video"), (13, 102, 115))), "The student presents from the phone-size page; the admin sees it"); S.click("[data-mr=present]")
        A.click(".mr-ppl li:has-text('Aishath') [data-a=remove]"); A.click("dialog[open] button:has-text('Remove')"); S.wait_for_selector("text=A host has removed you"); A.click(".mr-ppl [data-a=allow]"); A.wait_for_selector(".mr-ppl [data-a=allow]", state="detached")
        S.click("[data-mr=x]"); S.wait_for_selector("[data-do=mrJoin]"); S.click("[data-do=mrJoin]"); check(until(S, lambda: S.locator(".mr-tile").count() == 3 and S.locator(".mr-net:visible").count() == 0, 30000), "Removed, let back in, joined again")
        # ---- the end ----
        A.click("[data-mr=end]"); A.click("dialog[open] button:has-text('End for all')"); S.wait_for_selector("text=The meeting has ended"); T.wait_for_selector("text=The meeting has ended"); check(True, "End for all: everyone is out")
        A.wait_for_selector("h2:has-text('Past meetings')"); A.click("[data-do=mrWho]"); A.wait_for_selector("text=Who came (3)"); A.screenshot(path=os.path.join(OUT, "v0887-came.png"), full_page=True); check(True, "Who came lists the three")
        check(S.evaluate("document.documentElement.scrollWidth<=innerWidth"), "No sideways scrolling on a phone")
        I = person(BASE, DB, "i@v.test", "Password123", 390); I.goto(BASE + "/#meeting_room"); I.wait_for_selector("text=No meetings now"); check(I.locator("summary:has-text('Set up a meeting')").count() == 0, "An invigilator has the tab and cannot set meetings up")
        for P in (A, T, S, I): P.context.close()

        # ---- LiveKit: the portal's side, with a stand-in for the library ----
        srv2, DB2, B2 = start(5108, LIVEKIT_URL="ws://127.0.0.1:9", LIVEKIT_API_KEY="k", LIVEKIT_API_SECRET="s" * 40); adm, tid, sid, bid = people(B2)
        m = api(B2, "/meetings", {"title": "Big", "audience": "everyone", "now": True, "duration_min": 60}, adm)["id"]
        FAKE = """(()=>{const S={Microphone:'microphone',Camera:'camera',ScreenShare:'screen_share',ScreenShareAudio:'screen_share_audio'},E={ParticipantConnected:'pc',TrackPublished:'tp',Reconnected:'rc',TrackSubscribed:'ts',TrackUnsubscribed:'tu',TrackUnpublished:'tup',ParticipantDisconnected:'pd',Disconnected:'d'};
          const log=window.LKLOG=[];class Room{constructor(){window.LKROOM=this;this.h={};this.remoteParticipants=new Map();this.localParticipant={publishTrack:async(t,o)=>{log.push('pub '+o.source)},unpublishTrack:async(t)=>{log.push('unpub '+t.kind)}}}
          on(e,f){(this.h[e]=this.h[e]||[]).push(f)}emit(e){(this.h[e]||[]).forEach(f=>f())}async connect(u,t,o){log.push('connect '+u+' '+o.autoSubscribe);window.LKTOKEN=t}disconnect(){log.push('disconnect')}}
          window.LivekitClient={Room,RoomEvent:E,Track:{Source:S},VideoPresets:{h180:{}}};
          window.LKADD=(identity)=>{const pubs=new Map(),mk=(source,kind)=>{const p={source,track:null,setSubscribed(w){log.push('sub '+source+' '+w);if(w){const s=kind==='video'?document.createElement('canvas'):null;if(s){s.width=64;s.height=48;const g=s.getContext('2d');setInterval(()=>{g.fillStyle='#c02020';g.fillRect(0,0,64,48)},100);p.track={mediaStreamTrack:s.captureStream(10).getTracks()[0]}}else p.track={mediaStreamTrack:new AudioContext().createMediaStreamDestination().stream.getTracks()[0]}}else p.track=null;LKROOM.emit('ts')}};pubs.set(source,p)};mk(S.Microphone,'audio');mk(S.Camera,'video');mk(S.ScreenShare,'video');
            LKROOM.remoteParticipants.set(identity,{identity,isSpeaking:true,trackPublications:pubs,getTrackPublication:s=>pubs.get(s)});LKROOM.emit('tp')}})()"""
        A = person(B2, DB2, "admin@v.test", "AdminPass123", 1280, FAKE); A.goto(B2 + "/#meeting_room"); A.wait_for_selector("[data-do=mrJoin]"); check(A.locator("text=Meetings can hold up to").count() == 0, "LiveKit is set: no note about small meetings"); A.click("[data-do=mrJoin]"); A.wait_for_selector(".mr-tile")
        log = lambda: A.evaluate("LKLOG"); check(until(A, lambda: log()[:1] == ["connect ws://127.0.0.1:9 false"]), "The room connects to the LiveKit address with the portal's pass")
        A.click("[data-mr=mic]"); A.click("[data-mr=cam]"); check(until(A, lambda: {"pub microphone", "pub camera"} <= set(log())), "Microphone and camera are sent"); A.click("[data-mr=cam]"); check(until(A, lambda: "unpub video" in log()), "Camera off takes it away")
        st = api(B2, "/auth/login", {"login": "s@v.test", "password": "Password123"})["token"]; cl = "studentclient1"; api(B2, f"/meetings/{m}/enter", {"client": cl}, st); beat = lambda: api(B2, f"/meetings/{m}/beat", {"client": cl, "mic": True, "cam": True}, st); beat()
        A.evaluate(f"LKADD('{sid}-{cl}');LKADD('999-stranger00')")
        check(until(A, lambda: beat() and "sub microphone true" in log() and "sub camera true" in log()), "Someone on the portal's list is heard and seen"); check(log().count("sub microphone true") == 1 and "sub screen_share true" not in log(), "A stranger is not; a screen of someone who is not presenting is not")
        check(until(A, lambda: beat() and A.locator(f".mr-tile.talk[data-u='{sid}'] video:visible").count() == 1), "Their tile shows the camera and who is talking")
        api(B2, f"/meetings/{m}/control", {"action": "present_rule", "value": "everyone"}, adm); api(B2, f"/meetings/{m}/present", {"client": cl, "on": True}, st); check(until(A, lambda: beat() and near(A.evaluate(SEEN, ".mr-stage video"), (192, 32, 32))), "When they present, the screen shows")
        A.evaluate("LKROOM.emit('d')"); A.wait_for_selector("text=The connection was lost"); A.click("[data-mr=again]"); A.wait_for_selector(".mr-tile"); check(True, "A lost connection says so, and Join again works"); A.context.close()
        A = person(B2, DB2, "admin@v.test", "AdminPass123", 1280); A.goto(B2 + "/#meeting_room"); A.click("[data-do=mrJoin]"); A.wait_for_selector("text=The video service did not answer", timeout=60000); check(A.evaluate("typeof LivekitClient.Room") == "function", "The real library loads; an address that does not answer gives a clear message")
        br.close()
finally:
    srv.terminate(); srv2 and srv2.terminate()
print("\n".join(["", "FAILED:", *errors]) if errors else "\nAll browser checks passed.", flush=True); sys.exit(bool(errors))
