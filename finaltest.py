"""v0.8.85: Final tests. An admin sets a test up, gives students access and chooses the invigilator, who watches the test live.

Who does what
  Admin (area "final_test")  makes the test (Classroom -> Final test): link, date, time, length, rules, camera, invigilators; ticks which students
                             have access; can watch any test, add time, end it, read the log.
  Invigilator (own role)     sees only the tests an admin gave them, and watches those. No other part of the portal answers them (app.auth).
  Student                    sees the final tests of their batches. A test opens only when an admin has given THEM access to it.
  Teacher                    sees the tests of their own batches and who has access. Never the link. v0.8.91: may join the room of those tests to see,
                             listen, talk and write; time, ending, removing and letting in stay with the invigilator and the admins.

Voice (v0.8.94). Staff in the room (invigilator, teacher, admin) are connected to each other and can talk privately, one to one; no student is part of
that connection. "Talk to everyone" also reaches the other staff. A student can answer only while somebody of the staff talks to them.
The voice goes from browser to browser like the camera. The page of each staff member is on record in final_test_staff while it is open.

Question paper, hand-in and grading (v0.8.86): finalpapers.py.

Several batches (v0.8.93). final_tests.batch_id is the first batch, final_test_batches holds the others; everybody shares the time and the room. A
student takes the test with ONE batch (final_test_students.batch_id): that batch's teacher watches and grades them and its gradebook gets the grade.
A teacher sees and reaches only the students of their own batches, everywhere (own()). Papers: paper_of().

Times. Everyone has the same start and end: start (+ reading time when there is a question paper), then the length + time added for everyone (+ time added for that student). Entering late gives no
extra time. The area opens `early_min` before the start; nobody new enters later than `late_min` after it (the invigilator can let one in); after the
end there are `handin_min` minutes to press Submit, then it closes. "End the test" moves the end to now. The server decides every step; the page
only shows it. The link is sent to a student only between the start and the close, and (when the camera is required) while their camera is on.

Camera. The picture goes straight from the student's browser to the invigilator's (WebRTC); the portal only passes the short connection notes
(final_test_signals). NOTHING IS RECORDED. When a network blocks the direct connection the student's page sends a small still picture every few
seconds instead; only the newest is kept (final_test_students.frame) and it is emptied when the student finishes or the test closes.

  GET    /api/final-tests?batch_id=                    the tests this person may see (all roles)
  POST   /api/final-tests                              admin: make a test
  GET    /api/final-tests/options                      admin: batches, invigilators and the standard rules, for the form
  GET    /api/final-tests/<id>                         admin, the batch's teacher: settings, who has access, the log
  PATCH  /api/final-tests/<id>                         admin
  DELETE /api/final-tests/<id>                         admin
  POST   /api/final-tests/<id>/access                  admin: {student_ids, on}
  POST   /api/final-tests/<id>/reopen                  admin: undo "End the test"
  -- the invigilator's room (admin with the area, or an invigilator of this test; v0.8.91: the batch's own teacher for monitor, frame, hand_down)
  GET    /api/final-tests/<id>/monitor?peer=&after=    everything on the screen, and the connection notes for this page
  POST   /api/final-tests/<id>/students/<sid>/action   {action: remove | allow | add_time | hand_down | pages_ok | pages_back, minutes, reason}
  GET    /api/final-tests/<id>/students/<sid>/frame    the newest still picture
  POST   /api/final-tests/<id>/add-time                {minutes}: for everyone
  POST   /api/final-tests/<id>/end
  -- the student's test area
  POST   /api/final-tests/<id>/enter                   {client, accept_rules}
  POST   /api/final-tests/<id>/beat                    {client, cam, mic, away, hand, after}: every few seconds; answers with the state of the test
  POST   /api/final-tests/<id>/frame                   {client, image}
  POST   /api/final-tests/<id>/hand-in                 {client}: v0.8.92, a test with pages: the invigilator checks them now (finalpapers.py)
  POST   /api/final-tests/<id>/finish                  {client}; a test with pages: only after the invigilator's OK
  -- both
  POST   /api/final-tests/<id>/messages                {body, student_id}
  POST   /api/final-tests/<id>/signal                  {peer, to, kind, data}
"""
import base64
import datetime as dt
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from flask import Response, g, jsonify, request

AREA = "final_test"
FMT = "%Y-%m-%d %H:%M:%S"
UTC = dt.timezone.utc
MVT = dt.timezone(dt.timedelta(hours=5))
ONLINE_SECONDS = 20          # a student not heard from for this long shows as "No connection"
MAX_FRAME = 60_000           # bytes of one still picture
MAX_SIGNAL = 30_000
CHECK_MIN = 30               # v0.8.92: a student who handed in may wait this long after the close for the invigilator to check the pages
REDO_MIN = 5                 # and has at least this long when the pages are sent back
STAFF_SECONDS = 30           # v0.8.94: a staff page not heard from for this long has left the room
SIGNAL_SECONDS = 120         # connection notes older than this are useless
STAFF_PEER = re.compile(r"v:(\d+):[A-Za-z0-9]{8,40}")
CLIENT = re.compile(r"^[A-Za-z0-9]{8,40}$")
ENROLLED = "('active','completed')"
STUN = ["stun:stun.l.google.com:19302", "stun:stun.cloudflare.com:3478"]


def embed_url(url):
    """Google Forms allows itself inside another page only with embedded=true."""
    p = urlsplit(url)
    if p.netloc.lower() == "docs.google.com" and p.path.startswith("/forms/"):
        q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if k not in ("embedded", "usp")] + [("embedded", "true")]
        return urlunsplit((p.scheme, p.netloc, p.path, urlencode(q), ""))
    return url


def register(app, c, now, setting):
    """now() -> timezone-aware datetime; setting(key) -> the saved value or its default."""
    db, rows, one, audit, err, auth = c.db, c.rows, c.one, c.audit, c.err, c.auth
    ADMIN = auth("admin", perm=AREA)
    STAFF = auth("admin", "invigilator", perm={"admin": AREA})
    ROOM = auth("admin", "teacher", "invigilator", perm={"admin": AREA, "teacher": "classroom"})   # v0.8.91: teachers join, they do not run the test
    STUDENT = auth("student")

    # ---------- times ----------
    def utcnow(): return now().astimezone(UTC).replace(microsecond=0)
    def text(d): return d.astimezone(UTC).strftime(FMT)
    def parse(s): return dt.datetime.strptime(s, FMT).replace(tzinfo=UTC)
    def mins(n): return dt.timedelta(minutes=int(n or 0))
    def ts(d): return int(d.timestamp())
    def local(d): return d.astimezone(MVT).strftime("%d %b %Y, %H:%M")

    def reading(T): return T["reading_min"] if T["paper_file"] else 0

    def clock(T, st=None):
        """opens, starts, ends, closes for the whole test, or for one student (with their own extra time)."""
        s = parse(T["starts_at"])
        w = s + mins(reading(T))   # v0.8.86: reading first, then the writing time
        e = w + mins(T["duration_min"]) + mins(T["extra_min"]) + mins(st["extra_min"] if st else 0)
        if T["ended_at"]: e = min(e, parse(T["ended_at"]))
        if st and st["wrote_at"]: e = min(e, parse(st["wrote_at"]))   # this student stopped writing early: their hand-in time runs from then
        return {"opens": s - mins(T["early_min"]), "starts": s, "writes": w, "ends": e,
                "closes": e + mins(T["handin_min"]) + mins(st["handin_extra"] if st else 0) + mins(CHECK_MIN if st and st["check_state"] in ("waiting", "ok") else 0)}

    def phase(k, n=None):
        n = n or utcnow()
        if n >= k["closes"]: return "over"
        if n >= k["ends"]: return "handin"
        if n >= k["writes"]: return "running"
        if n >= k["starts"]: return "reading"
        return "waiting" if n >= k["opens"] else "early"

    def times(k): return {f"{x}_at": ts(v) for x, v in k.items()}

    # ---------- reading ----------
    TQ = ("SELECT t.*, b.code AS batch_code, b.teacher_id, c.name AS course_name, c.level AS course_level FROM final_tests t "
          "JOIN batches b ON b.id=t.batch_id JOIN courses c ON c.id=b.course_id")

    def test(tid): return one(TQ + " WHERE t.id=?", (tid,))
    IN_BATCH = "(t.batch_id IN ({q}) OR t.id IN (SELECT test_id FROM final_test_batches WHERE batch_id IN ({q})))"   # q: a list or a subquery, used twice

    def batches(T):
        """Every batch of the test, the first one first: id, code, course_name, course_level, teacher_id, paper_id, assignment_id."""
        if "_batches" not in T:
            more = {r["id"]: r for r in rows("SELECT b.id,b.code,b.teacher_id,c.name AS course_name,c.level AS course_level,x.paper_id,x.assignment_id FROM final_test_batches x "
                                             "JOIN batches b ON b.id=x.batch_id JOIN courses c ON c.id=b.course_id WHERE x.test_id=? ORDER BY c.name,b.code", (T["id"],))}
            first = {"id": T["batch_id"], "code": T["batch_code"], "teacher_id": T["teacher_id"], "course_name": T["course_name"], "course_level": T["course_level"],
                     "paper_id": (more.pop(T["batch_id"], None) or {}).get("paper_id"), "assignment_id": T["assignment_id"]}
            T["_batches"] = [first, *more.values()]
        return T["_batches"]

    def batch_of(T, st):
        """The batch this student takes the test with."""
        return next((b for b in batches(T) if b["id"] == st["batch_id"]), batches(T)[0])

    def enrolled(T, sid=None):
        """{student: the batch of this test they are in}; a student of two of its batches takes it with the first."""
        ids = [b["id"] for b in batches(T)]; out = {}
        for r in rows(f"SELECT student_id,batch_id FROM enrollments WHERE batch_id IN ({','.join('?' * len(ids))}) AND status IN {ENROLLED}" + (" AND student_id=?" if sid else ""), (*ids, *([sid] if sid else []))):
            if r["student_id"] not in out or ids.index(r["batch_id"]) < ids.index(out[r["student_id"]]): out[r["student_id"]] = r["batch_id"]
        return out

    def teaches(T, uid=None):
        """The batches of this test that this teacher teaches."""
        return {b["id"] for b in batches(T)} & set(app.extensions["teacher_batches"](uid or g.user["id"]))

    def own(T, st):
        """May the signed-in person deal with this student? Everyone but a teacher: yes, when they reach the test at all. A teacher: their own batch."""
        return g.user["role"] != "teacher" or batch_of(T, st)["id"] in teaches(T)

    def paper_of(T, st):
        """The question paper of this student: {id (0 = the test's own), label, file, name, url}."""
        pid = st["paper_id"] if st["paper_id"] is not None else batch_of(T, st)["paper_id"]
        p = one("SELECT * FROM final_test_papers WHERE id=? AND test_id=?", (pid, T["id"])) if pid else None
        if p: return {"id": p["id"], "label": p["label"], "file": p["file"], "name": p["file_name"], "url": p["test_url"]}
        return {"id": 0, "label": None, "file": T["paper_file"], "name": T["paper_name"], "url": T["test_url"]}

    def papers_of(T):
        return rows("SELECT id,label,file_name,test_url,(file IS NOT NULL) AS has_file FROM final_test_papers WHERE test_id=? ORDER BY id", (T["id"],))
    def row(tid, sid): return one("SELECT * FROM final_test_students WHERE test_id=? AND student_id=?", (tid, sid))

    def invigilators(tid):
        return rows("SELECT u.id,u.full_name FROM final_test_invigilators i JOIN users u ON u.id=i.user_id WHERE i.test_id=? ORDER BY u.full_name", (tid,))

    def watch(tid):
        """The test when this person may watch it (STAFF routes), else None. A test someone may not see does not exist for them."""
        T = test(tid)
        if T and (g.user["role"] == "admin" or one("SELECT 1 AS x FROM final_test_invigilators WHERE test_id=? AND user_id=?", (tid, g.user["id"]))): return T

    def sit(tid):
        """v0.8.91: the test when this person may be in its room (ROOM routes): whoever may watch it, and the teacher of its own batch. Kept apart from
        watch(), which also decides who runs the test and who checks the papers."""
        if g.user["role"] != "teacher": return watch(tid)
        T = test(tid)
        return T if T and teaches(T) else None

    def seat(tid, sid):
        """(test, student's row) for someone in the room and a student they may deal with, else (None, None)."""
        T = sit(tid); st = row(tid, sid) if T else None
        return (T, st) if st and own(T, st) else (None, None)

    def mine(tid):
        """(test, this student's row) or (None, None): in the batch, or already given access."""
        T = test(tid)
        if not T or not enrolled(T, g.user["id"]): return None, None
        return T, row(tid, g.user["id"])

    def event(tid, sid, kind, detail=None, by=None):
        db().execute("INSERT INTO final_test_events(test_id,student_id,kind,detail,by_user,at) VALUES(?,?,?,?,?,?)", (tid, sid, kind, detail, by, text(utcnow())))

    def close_out(T):
        """After the close: whoever is still inside counts as finished; the still pictures and connection notes go. Commits only when needed."""
        n = utcnow()
        if n < clock(T)["closes"]: return
        done = False
        for r in rows("SELECT * FROM final_test_students WHERE test_id=? AND (status='in' OR frame IS NOT NULL)", (T["id"],)):
            k = clock(T, r)
            if n < k["closes"]: continue   # this student has extra time
            if r["status"] == "in":
                db().execute("UPDATE final_test_students SET status='finished', work='submitted', handed_in_at=COALESCE(handed_in_at,?), finished_at=?, client_id=NULL, frame=NULL, hand=0, away=0, cam=0, mic=0 WHERE test_id=? AND student_id=? AND status='in'",
                             (text(k["closes"]), text(k["closes"]), T["id"], r["student_id"]))
                event(T["id"], r["student_id"], "time_up")
            else: db().execute("UPDATE final_test_students SET frame=NULL WHERE test_id=? AND student_id=?", (T["id"], r["student_id"]))
            done = True
        if done:
            for t in ("signals", "staff"): db().execute(f"DELETE FROM final_test_{t} WHERE test_id=?", (T["id"],))
            db().commit()

    def rules_of(T): return (T["rules"] or "").strip() or setting("final_test_rules")

    def card(T, st=None):
        """What everyone who may see the test gets about it (never the link)."""
        k = clock(T, st)
        # room: the test room can be opened, also after the close while someone still waits for the invigilator's OK (v0.8.92)
        room = phase(clock(T)) != "over" or bool(one("SELECT 1 AS x FROM final_test_students WHERE test_id=? AND status='in'", (T["id"],)))
        bs = batches(T)
        if g.user["role"] == "student": bs = [batch_of(T, st)] if st else [b for b in bs if b["id"] == enrolled(T, g.user["id"]).get(g.user["id"])] or bs[:1]   # their own batch only
        return {"room": room, "id": T["id"], "title": T["title"], "batch_id": bs[0]["id"], "batch_code": ", ".join(b["code"] for b in bs), "course_name": " / ".join(dict.fromkeys(b["course_name"] for b in bs)), "course_level": bs[0]["course_level"],
                "batches": [{k: b[k] for k in ("id", "code", "course_name")} for b in bs],
                "duration_min": T["duration_min"], "camera": T["camera"], "mic": bool(T["mic"]), "handin_min": T["handin_min"], "late_min": T["late_min"], "early_min": T["early_min"],
                "reading_min": reading(T), "has_paper": bool(T["paper_file"]), "uploads": bool(T["uploads"]), "max_points": T["max_points"],
                "phase": phase(k), "ended": bool(T["ended_at"]), "invigilators": [i["full_name"] for i in invigilators(T["id"])], **times(k)}

    # ---------- the list ----------
    @app.get("/api/final-tests")
    @auth("admin", "teacher", "student", "invigilator", perm={"admin": AREA, "teacher": "classroom"})
    def ft_list():
        u, w, a = g.user, [], []
        if u["role"] == "teacher" and not (request.args.get("batch_id", type=int) and app.extensions["reads_all"]()):   # v0.8.90: any one batch, to look at
            ids = sorted(app.extensions["teacher_batches"](u["id"])) or [0]
            w.append(IN_BATCH.format(q=",".join("?" * len(ids)))); a += ids * 2
        elif u["role"] == "student":
            w.append(IN_BATCH.format(q=f"SELECT batch_id FROM enrollments WHERE student_id=? AND status IN {ENROLLED}")); a += [u["id"]] * 2
        elif u["role"] == "invigilator":
            w.append("t.id IN (SELECT test_id FROM final_test_invigilators WHERE user_id=?)"); a.append(u["id"])
        bid = request.args.get("batch_id", type=int)
        if bid: w.append(IN_BATCH.format(q="?")); a += [bid] * 2
        out = []
        for T in rows(TQ + (" WHERE " + " AND ".join(w) if w else "") + " ORDER BY t.starts_at DESC, t.id DESC LIMIT 200", a):
            close_out(T)
            if u["role"] == "student":
                st = row(T["id"], u["id"])
                x = card(T, st); x["rules"] = rules_of(T); x.update(access=bool(st), status=st["status"] if st else None, result=papers.result(T, st))
            else:
                x = card(T)
                x["counts"] = {r["status"]: r["n"] for r in rows("SELECT status, COUNT(*) AS n FROM final_test_students WHERE test_id=? GROUP BY status", (T["id"],))}
                x["work"] = papers.counts(T)
                x["can_join"] = u["role"] != "teacher" or bool(teaches(T))
                if u["role"] == "invigilator": x["rules"] = rules_of(T)
                if u["role"] == "admin": x["has_link"] = bool(T["test_url"])
            out.append(x)
        return jsonify(tests=out, now=ts(utcnow()), rules=setting("final_test_rules"), can_manage=u["role"] == "admin")

    # ---------- setting a test up (admins) ----------
    @app.get("/api/final-tests/options")
    @ADMIN
    def ft_options():
        return jsonify(batches=rows("SELECT b.id,b.code,b.status,b.test_date,b.test_time,c.name AS course_name FROM batches b JOIN courses c ON c.id=b.course_id ORDER BY b.id DESC"),
                       invigilators=rows("SELECT id,full_name FROM users WHERE role='invigilator' AND is_active=1 ORDER BY full_name"), rules=setting("final_test_rules"))

    NUMS = {"duration_min": ("Length of the test", 5, 360, 60), "early_min": ("Opens before the start", 0, 120, 15), "late_min": ("Latest entry", 0, 360, 15), "handin_min": ("Time to hand in", 0, 60, 10),
            "reading_min": ("Reading time", 0, 60, 10), "max_points": ("Marks for the whole test", 1, 1000, 100)}

    def fields(d, old=None):
        """(values, None) or (None, message). old=None: a new test."""
        out, new = {}, old is None
        if new or "title" in d:
            v = re.sub(r"\s+", " ", str(d.get("title") or "")).strip()
            if not v: return None, "Give the test a title"
            out["title"] = v[:160]
        if new:
            try: b = int(d.get("batch_id"))
            except (TypeError, ValueError): return None, "Choose the batch"
            if not one("SELECT id FROM batches WHERE id=?", (b,)): return None, "Batch not found"
            out["batch_id"] = b
        if new or "date" in d or "time" in d:
            try: s = dt.datetime.strptime(f"{d.get('date')} {d.get('time')}", "%Y-%m-%d %H:%M").replace(tzinfo=MVT)
            except ValueError: return None, "Enter the date and the start time"
            out["starts_at"] = text(s)
            if (new or out["starts_at"] != old["starts_at"]) and s < now() - dt.timedelta(minutes=5): return None, "The start time is in the past"
        for k, (label, lo, hi, dflt) in NUMS.items():
            if not new and k not in d: continue
            v = d.get(k)
            if v in (None, ""): v = dflt
            try: v = int(v)
            except (TypeError, ValueError): return None, f"{label}: enter a whole number"
            if not lo <= v <= hi: return None, f"{label}: must be between {lo} and {hi}" + ("" if k == "max_points" else " minutes")
            out[k] = v
        if new or "camera" in d:
            out["camera"] = d.get("camera") or "required"
            if out["camera"] not in ("required", "optional", "off"): return None, "Choose required, optional or off for the camera"
        for k, dflt in (("mic", 0), ("embed", 1), ("uploads", 1)):
            if new or k in d: out[k] = 1 if d.get(k, dflt) in (1, True, "1", "true") else 0
        if new or "rules" in d:
            r = str(d.get("rules") or "").strip()
            if len(r) > 4000: return None, "The rules are too long"
            out["rules"] = None if not r or r == setting("final_test_rules") else r
        if new or "test_url" in d: out["test_url"] = str(d.get("test_url") or "").strip() or None
        url, emb = out.get("test_url", old and old["test_url"]), out.get("embed", old["embed"] if old else 1)
        m = link_error(url, emb, "test_url" in out)
        for p in papers_of(old) if old and not m else []: m = m or link_error(p["test_url"], emb, False)   # "inside the test area" chosen later
        return (None, m) if m else (out, None)

    def link_error(url, emb, changed=True):
        if not url: return None
        if changed:
            if not re.match(r"^https://[^\s/]+\.[^\s]+$", url) or len(url) > 1500: return "The test link must start with https://"
            if urlsplit(url).netloc.lower() == request.host.lower(): return "The test link must be the link to the test, not to this portal"
            if re.match(r"^https://docs\.google\.com/forms/.*/edit([?#]|$)", url): return "This is the link for editing the form. In Google Forms press Send (or Publish), copy the link for students and paste that."
        if emb and urlsplit(url).netloc.lower() == "forms.gle":
            return "A short forms.gle link cannot be shown inside the test area. Open it, copy the long address that starts with https://docs.google.com/forms/ and paste that, or choose to open the test in a new tab."

    def set_batches(tid, first, ids):
        """v0.8.93: the other batches of a test. Returns an error message or None. Does not commit."""
        try: ids = {int(i) for i in ids or []} - {first}
        except (TypeError, ValueError): return "Batch not found"
        if len(ids) > 30: return "At most 30 batches can take one test"
        have = {r["batch_id"] for r in rows("SELECT batch_id FROM final_test_batches WHERE test_id=?", (tid,))} - {first}
        for b in sorted(ids - have):
            if not one("SELECT id FROM batches WHERE id=?", (b,)): return "Batch not found"
            db().execute("INSERT INTO final_test_batches(test_id,batch_id) VALUES(?,?)", (tid, b))
        for b in sorted(have - ids):
            if one("SELECT 1 AS x FROM final_test_students WHERE test_id=? AND batch_id=?", (tid, b)):
                return f"Students of batch {one('SELECT code FROM batches WHERE id=?', (b,))['code']} have access to this test. Take their access away first."
            db().execute("DELETE FROM final_test_batches WHERE test_id=? AND batch_id=?", (tid, b))

    def set_invigilators(T, ids, starts):
        """Replaces the invigilators; tells the new ones. Returns an error message or None. Does not commit."""
        try: ids = sorted({int(i) for i in ids or []})
        except (TypeError, ValueError): return "Invigilator not found"
        ok = {r["id"] for r in rows("SELECT id FROM users WHERE role='invigilator' AND is_active=1")}
        had = {r["user_id"] for r in rows("SELECT user_id FROM final_test_invigilators WHERE test_id=?", (T,))}
        if any(i not in ok and i not in had for i in ids): return "Invigilator not found"
        for i in had - set(ids): db().execute("DELETE FROM final_test_invigilators WHERE test_id=? AND user_id=?", (T, i))
        for i in set(ids) - had: db().execute("INSERT INTO final_test_invigilators(test_id,user_id) VALUES(?,?)", (T, i))
        x = one("SELECT title FROM final_tests WHERE id=?", (T,))
        c.notify(set(ids) - had, "final_test", f"You are the invigilator: {x['title']}", f"Starts {local(starts)}", f"final_test:{T}")
        return None

    @app.post("/api/final-tests")
    @ADMIN
    def ft_add():
        d = request.get_json(silent=True) or {}
        v, m = fields(d)
        if m: return err(m)
        tid = db().execute(f"INSERT INTO final_tests({','.join(v)},created_by,created_at) VALUES({','.join('?' * (len(v) + 2))})", (*v.values(), g.user["id"], text(utcnow()))).lastrowid
        m = set_invigilators(tid, d.get("invigilator_ids"), parse(v["starts_at"])) or set_batches(tid, v["batch_id"], d.get("batch_ids"))
        if m: db().rollback(); return err(m)
        audit("final_test_add", "final_test", tid, f"{v['title']}, {local(parse(v['starts_at']))}", batch_id=v["batch_id"]); db().commit()
        return jsonify(id=tid), 201

    @app.get("/api/final-tests/<int:tid>")
    @auth("admin", "teacher", perm={"admin": AREA, "teacher": "classroom"})
    def ft_get(tid):
        T, adm = test(tid), g.user["role"] == "admin"
        look = adm or app.extensions["reads_all"]()   # everyone's students; a teacher sees only their own
        if not T or not (look or teaches(T)): return err("Final test not found", 404)
        close_out(T)
        x = card(T)
        where = enrolled(T); ids = sorted(where) or [0]
        people = rows("SELECT u.id,u.full_name,u.login_id,s.batch_id,s.paper_id,s.status,s.granted_at,s.entered_at,s.finished_at,s.away_count,s.extra_min,(s.student_id IS NOT NULL) AS access FROM users u "
                      "LEFT JOIN final_test_students s ON s.student_id=u.id AND s.test_id=? WHERE s.student_id IS NOT NULL OR u.id IN "
                      f"({','.join('?' * len(ids))}) ORDER BY u.full_name", (tid, *ids))
        for p in people:
            p["access"] = bool(p["access"]); b = batch_of(T, p if p["access"] else {"batch_id": where.get(p["id"])}); p["batch_id"], p["batch_code"] = b["id"], b["code"]
        if not look: people = [p for p in people if p["batch_id"] in teaches(T)]
        if not adm:
            for p in people: p.pop("paper_id")
        x.update(students=people, can_manage=adm, rules=rules_of(T), extra_min=T["extra_min"])
        if adm:
            s = parse(T["starts_at"]).astimezone(MVT)
            x.update(papers=papers_of(T), batch_papers={b["id"]: b["paper_id"] for b in batches(T)}, test_url=T["test_url"], embed=bool(T["embed"]), own_rules=bool(T["rules"]), date=s.strftime("%Y-%m-%d"), time=s.strftime("%H:%M"),
                     invigilator_ids=[i["id"] for i in invigilators(tid)], events=events(tid, 0, 500))
        return jsonify(x)

    @app.patch("/api/final-tests/<int:tid>")
    @ADMIN
    def ft_edit(tid):
        T = test(tid)
        if not T: return err("Final test not found", 404)
        d = request.get_json(silent=True) or {}
        v, m = fields(d, T)
        if m: return err(m)
        ch = {k: x for k, x in v.items() if x != T[k]}
        if "max_points" in ch:
            if any(b["assignment_id"] for b in batches(T)): return err("Grades of this test are already in the gradebook, so its marks cannot change", 409)
            if one("SELECT 1 AS x FROM final_test_students WHERE test_id=? AND grade>?", (tid, ch["max_points"])): return err("Some grades are higher than that. Change those first.", 409)
        if "title" in ch:
            for b in batches(T):
                if b["assignment_id"]: db().execute("UPDATE assignments SET title=? WHERE id=?", (ch["title"], b["assignment_id"]))
        if ch: db().execute(f"UPDATE final_tests SET {','.join(k + '=?' for k in ch)}, updated_at=? WHERE id=?", (*ch.values(), text(utcnow()), tid))
        if "invigilator_ids" in d:
            m = set_invigilators(tid, d["invigilator_ids"], parse(v.get("starts_at", T["starts_at"])))
            if m: db().rollback(); return err(m)
        if "batch_ids" in d:
            m = set_batches(tid, T["batch_id"], d["batch_ids"])
            if m: db().rollback(); return err(m, 409)
        if "starts_at" in ch:
            who = [r["student_id"] for r in rows("SELECT student_id FROM final_test_students WHERE test_id=? AND status='allowed'", (tid,))] + [i["id"] for i in invigilators(tid)]
            c.notify(who, "final_test", f"New time: {v.get('title', T['title'])}", f"The test now starts {local(parse(ch['starts_at']))}", f"final_test:{tid}")
        audit("final_test_update", "final_test", tid, "; ".join("test link changed" if k == "test_url" else "rules changed" if k == "rules" else f"{k}: {T[k]} -> {ch[k]}" for k in ch) or "no change", batch_id=T["batch_id"])
        db().commit()
        return jsonify(ok=True)

    @app.delete("/api/final-tests/<int:tid>")
    @ADMIN
    def ft_delete(tid):
        T = test(tid)
        if not T: return err("Final test not found", 404)
        if phase(clock(T)) in ("reading", "running", "handin"): return err("This test is running. End it first.", 409)
        papers.delete_files(T); entries = [b["assignment_id"] for b in batches(T) if b["assignment_id"]]
        for t in ("files", "signals", "staff", "messages", "events", "students", "invigilators", "batches", "papers"): db().execute(f"DELETE FROM final_test_{t} WHERE test_id=?", (tid,))
        db().execute("DELETE FROM final_tests WHERE id=?", (tid,))
        for a in entries:   # its results leave the gradebooks with it (the page says so before it asks)
            db().execute("DELETE FROM submissions WHERE assignment_id=?", (a,)); db().execute("DELETE FROM assignments WHERE id=?", (a,))
        audit("final_test_delete", "final_test", tid, T["title"], batch_id=T["batch_id"]); db().commit()
        return jsonify(ok=True)

    @app.post("/api/final-tests/<int:tid>/access")
    @ADMIN
    def ft_access(tid):
        T = test(tid)
        if not T: return err("Final test not found", 404)
        d = request.get_json(silent=True) or {}
        try: ids = {int(i) for i in d.get("student_ids") or []}
        except (TypeError, ValueError): return err("Student not found")
        if not ids: return err("Choose at least one student")
        have = {r["student_id"]: r for r in rows("SELECT * FROM final_test_students WHERE test_id=?", (tid,))}
        if d.get("on"):
            allowed = enrolled(T)
            if ids - set(allowed) - set(have): return err("Only students of the batches of this test can be given access")
            new = ids - set(have)
            for i in new: db().execute("INSERT OR IGNORE INTO final_test_students(test_id,student_id,granted_by,granted_at,batch_id) VALUES(?,?,?,?,?)", (tid, i, g.user["id"], text(utcnow()), allowed[i]))
            c.notify(new, "final_test", f"Final test: {T['title']}", f"You have been given access. It starts {local(parse(T['starts_at']))}. Read the rules before the day.", f"final_test:{tid}")
        else:
            new = ids & set(have)
            if any(have[i]["status"] == "in" for i in new): return err("A student who is in the test now can only be removed from the invigilator's room", 409)
            if any(have[i]["entered_at"] for i in new): return err("A student who has taken the test stays on its record", 409)
            for i in new: db().execute("DELETE FROM final_test_students WHERE test_id=? AND student_id=?", (tid, i))
        for i in sorted(new): audit("final_test_access" if d.get("on") else "final_test_access_removed", "final_test", tid, f"student {i}", batch_id=T["batch_id"])
        db().commit()
        return jsonify(ok=True, changed=len(new))

    @app.post("/api/final-tests/<int:tid>/reopen")
    @ADMIN
    def ft_reopen(tid):
        T = test(tid)
        if not T: return err("Final test not found", 404)
        if not T["ended_at"]: return err("This test has not been ended", 409)
        if utcnow() >= clock({**T, "ended_at": None})["ends"]: return err("The time of this test is over. Add a new test instead.", 409)
        db().execute("UPDATE final_tests SET ended_at=NULL, ended_by=NULL WHERE id=?", (tid,))
        event(tid, None, "reopened", by=g.user["id"]); audit("final_test_reopen", "final_test", tid, T["title"], batch_id=T["batch_id"]); db().commit()
        return jsonify(ok=True)

    # ---------- the invigilator's room ----------
    def events(tid, after, limit):
        e = rows("SELECT e.id,e.student_id,e.kind,e.detail,e.at,s.full_name AS student,b.full_name AS by_name FROM final_test_events e LEFT JOIN users s ON s.id=e.student_id "
                 "LEFT JOIN users b ON b.id=e.by_user WHERE e.test_id=? AND e.id>? ORDER BY e.id DESC LIMIT ?", (tid, after, limit))
        return e[::-1]

    def take_signals(tid, peer):
        """The connection notes waiting for one page. Read once. Does not commit."""
        s = rows("SELECT id,from_peer,kind,data FROM final_test_signals WHERE test_id=? AND to_peer=? ORDER BY id", (tid, peer))
        if s: db().execute(f"DELETE FROM final_test_signals WHERE id IN ({','.join('?' * len(s))})", [x["id"] for x in s])
        return [{"from": x["from_peer"], "kind": x["kind"], "data": x["data"]} for x in s]

    def staff_in(tid, peer):
        """v0.8.94: notes that this page is in the room, and answers with the other people of the staff who are. Commits when it writes."""
        n = utcnow(); m = STAFF_PEER.fullmatch(peer)
        if not m or int(m.group(1)) != g.user["id"]: return []
        was = one("SELECT seen_at FROM final_test_staff WHERE test_id=? AND peer=?", (tid, peer))
        if not was:
            db().execute("DELETE FROM final_test_staff WHERE test_id=? AND seen_at<?", (tid, text(n - dt.timedelta(seconds=STAFF_SECONDS))))
            db().execute("INSERT OR IGNORE INTO final_test_staff(test_id,peer,user_id,seen_at) VALUES(?,?,?,?)", (tid, peer, g.user["id"], text(n))); db().commit()
        elif was["seen_at"] < text(n - dt.timedelta(seconds=8)):   # not at every question of the page
            db().execute("UPDATE final_test_staff SET seen_at=? WHERE test_id=? AND peer=?", (text(n), tid, peer)); db().commit()
        return rows("SELECT f.peer,u.id,u.full_name,u.role FROM final_test_staff f JOIN users u ON u.id=f.user_id WHERE f.test_id=? AND f.user_id<>? AND f.seen_at>=? AND u.is_active=1 ORDER BY u.full_name,f.peer",
                    (tid, g.user["id"], text(n - dt.timedelta(seconds=STAFF_SECONDS))))

    def ice():
        out = [{"urls": STUN}]
        if setting("turn_url"): out.append({"urls": [u.strip() for u in setting("turn_url").split(",") if u.strip()], "username": setting("turn_username"), "credential": setting("turn_credential")})
        return out

    @app.get("/api/final-tests/<int:tid>/monitor")
    @ROOM
    def ft_monitor(tid):
        T = sit(tid)
        if not T: return err("Final test not found", 404)
        close_out(T)
        n, peer = utcnow(), request.args.get("peer") or ""
        seen = text(n - dt.timedelta(seconds=ONLINE_SECONDS))
        ss = rows("SELECT s.student_id AS id,u.full_name,u.login_id,s.status,s.entered_at,s.finished_at,s.last_seen_at,s.extra_min,s.handin_extra,s.wrote_at,s.cam,s.mic,s.away,s.away_count,s.hand,s.client_id,s.late_ok,s.check_state,s.batch_id,s.paper_id,"
                  "CASE WHEN s.frame IS NULL THEN NULL ELSE s.frame_at END AS frame_at FROM final_test_students s JOIN users u ON u.id=s.student_id WHERE s.test_id=? ORDER BY u.full_name", (tid,))
        pages = {r["student_id"]: r["n"] for r in rows("SELECT student_id, COUNT(*) AS n FROM final_test_files WHERE test_id=? GROUP BY student_id", (tid,))}
        ss = [s for s in ss if own(T, s)]; seen_ids, many = {s["id"] for s in ss}, len(batches(T)) > 1
        for s in ss:
            s["batch_code"] = batch_of(T, s)["code"] if many else None
            if g.user["role"] != "teacher": s["paper"] = paper_of(T, s)["label"]
            s.pop("paper_id")
            s["online"] = s["status"] == "in" and (s["last_seen_at"] or "") >= seen
            k = clock(T, s); s["ends_at"], s["stage"], s["pages"] = ts(k["ends"]), phase(k, n), pages.get(s["id"], 0)
            for k in ("cam", "mic", "away", "hand", "late_ok"): s[k] = bool(s[k])
        mates = staff_in(tid, peer)
        sig = take_signals(tid, peer) if peer.startswith(f"v:{g.user['id']}:") else []
        if sig: db().commit()
        after, aev = request.args.get("after", 0, type=int), request.args.get("after_event", 0, type=int)
        msgs = rows("SELECT m.id,m.student_id,m.from_staff,m.body,m.at,m.batch_id,u.full_name AS author,s.full_name AS student FROM final_test_messages m LEFT JOIN users u ON u.id=m.user_id "
                    "LEFT JOIN users s ON s.id=m.student_id WHERE m.test_id=? AND m.id>? ORDER BY m.id LIMIT 300", (tid, after))
        evs = events(tid, aev, 200)
        if g.user["role"] == "teacher":   # only about their own students, or for everyone
            mine_b = teaches(T)
            msgs = [m for m in msgs if (m["student_id"] in seen_ids if m["student_id"] else m["batch_id"] is None or m["batch_id"] in mine_b)]
            evs = [e for e in evs if not e["student_id"] or e["student_id"] in seen_ids]
        return jsonify(test=card(T), now=ts(n), students=ss, messages=msgs, events=evs, signals=sig, staff=mates, ice=ice(), can_control=g.user["role"] != "teacher")

    @app.post("/api/final-tests/<int:tid>/students/<int:sid>/action")
    @ROOM
    def ft_action(tid, sid):
        T, st = seat(tid, sid)
        if not st: return err("Student not found in this test", 404)
        d = request.get_json(silent=True) or {}
        a, me = d.get("action"), g.user["id"]
        if g.user["role"] == "teacher" and a != "hand_down": return err("Only the invigilator or an admin can do this", 403)
        W = " WHERE test_id=? AND student_id=?"
        if a == "remove":
            if st["status"] == "removed": return jsonify(ok=True)
            why = str(d.get("reason") or "").strip()[:300]
            if not why: return err("Write the reason")
            db().execute("UPDATE final_test_students SET status='removed', client_id=NULL, frame=NULL, cam=0, mic=0, hand=0, away=0, finished_at=?" + W, (text(utcnow()), tid, sid))
            event(tid, sid, "removed", why, me); audit("final_test_remove", "final_test", tid, f"student {sid}: {why}", batch_id=T["batch_id"])
        elif a == "allow":   # after "removed", "finished" by mistake, or too late to enter
            if st["status"] == "in": return err("This student is already in the test", 409)
            if st["work"] in ("sent", "released", "graded", "published"): return err("This student's work has already been sent on", 409)
            db().execute("UPDATE final_test_students SET status='allowed', late_ok=1, finished_at=NULL, work=NULL, handed_in_at=NULL, wrote_at=NULL, check_state=NULL, check_note=NULL" + W, (tid, sid))
            event(tid, sid, "allowed", None, me); audit("final_test_allow", "final_test", tid, f"student {sid}", batch_id=T["batch_id"])
            c.notify([sid], "final_test", f"You can enter the test: {T['title']}", "The invigilator has let you in.", f"final_test:{tid}")
        elif a == "add_time":
            m = minutes(d)
            if not m: return err("Enter 1 to 120 minutes")
            if st["extra_min"] + m > 240: return err("That is too much extra time")
            col = "handin_extra" if phase(clock(T, st)) == "handin" else "extra_min"   # while handing in: more time to upload
            db().execute(f"UPDATE final_test_students SET {col}={col}+?" + W, (m, tid, sid))
            event(tid, sid, "time_added", str(m), me); audit("final_test_time", "final_test", tid, f"student {sid}: {m} minutes added", batch_id=T["batch_id"])
        elif a in ("pages_ok", "pages_back"):   # v0.8.92: the student has handed in and waits
            if st["status"] != "in" or st["check_state"] not in ("waiting", "ok"): return err("This student has no pages waiting to be checked", 409)
            if a == "pages_ok":
                if st["check_state"] == "ok": return jsonify(ok=True)
                db().execute("UPDATE final_test_students SET check_state='ok', check_note=NULL" + W, (tid, sid)); event(tid, sid, "pages_ok", None, me)
            else:
                why = str(d.get("reason") or "").strip()[:300]
                if not why: return err("Write what the student should do")
                left = (clock(T, {**st, "check_state": None})["closes"] - utcnow()).total_seconds()   # enough time to do it, also when the hand-in time is nearly or already over
                more = max(0, -int(-(REDO_MIN * 60 - left) // 60))
                db().execute("UPDATE final_test_students SET check_state='back', check_note=?, handed_in_at=NULL, handin_extra=handin_extra+?" + W, (why, more, tid, sid)); event(tid, sid, "pages_back", why, me)
            audit("final_test_" + a, "final_test", tid, f"student {sid}" + (f": {why}" if a == "pages_back" else ""), batch_id=T["batch_id"])
        elif a == "hand_down": db().execute("UPDATE final_test_students SET hand=0" + W, (tid, sid))
        else: return err("Unknown action")
        db().commit()
        return jsonify(ok=True)

    def minutes(d):
        try: m = int(d.get("minutes"))
        except (TypeError, ValueError): return None
        return m if 1 <= m <= 120 else None

    @app.get("/api/final-tests/<int:tid>/students/<int:sid>/frame")
    @ROOM
    def ft_frame_get(tid, sid):
        st = seat(tid, sid)[1]
        if not st or not st["frame"]: return err("No picture", 404)
        return Response(base64.b64decode(st["frame"]), mimetype="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.post("/api/final-tests/<int:tid>/add-time")
    @STAFF
    def ft_add_time(tid):
        T = watch(tid)
        if not T: return err("Final test not found", 404)
        m = minutes(request.get_json(silent=True) or {})
        if not m: return err("Enter 1 to 120 minutes")
        if phase(clock(T)) in ("handin", "over"): return err("The time of this test is over", 409)
        if T["extra_min"] + m > 240: return err("That is too much extra time")
        db().execute("UPDATE final_tests SET extra_min=extra_min+? WHERE id=?", (m, tid))
        event(tid, None, "time_added", str(m), g.user["id"]); audit("final_test_time", "final_test", tid, f"{m} minutes added for everyone", batch_id=T["batch_id"]); db().commit()
        return jsonify(ok=True)

    @app.post("/api/final-tests/<int:tid>/end")
    @STAFF
    def ft_end(tid):
        T = watch(tid)
        if not T: return err("Final test not found", 404)
        if phase(clock(T)) in ("early", "waiting"): return err("This test has not started yet", 409)
        if not T["ended_at"]:
            db().execute("UPDATE final_tests SET ended_at=?, ended_by=? WHERE id=?", (text(utcnow()), g.user["id"], tid))
            event(tid, None, "ended", None, g.user["id"]); audit("final_test_end", "final_test", tid, T["title"], batch_id=T["batch_id"]); db().commit()
        return jsonify(ok=True)

    # ---------- the student's test area ----------
    def inside(tid):
        """(test, row, error answer): this student is in the test on THIS device."""
        T, st = mine(tid)
        if not st: return None, None, err("Final test not found", 404)
        cl = str((request.get_json(silent=True) or {}).get("client") or request.form.get("client") or request.args.get("client") or "")
        if st["status"] != "in" or not cl or st["client_id"] != cl: return T, st, err("You are not in the test area on this device", 409)
        return T, st, None

    @app.post("/api/final-tests/<int:tid>/enter")
    @STUDENT
    def ft_enter(tid):
        T, st = mine(tid)
        if not T: return err("Final test not found", 404)
        if not st: return err("An admin has to give you access to this test first", 403)
        d = request.get_json(silent=True) or {}
        cl = str(d.get("client") or "")
        if not CLIENT.match(cl): return err("Reload the page and try again")
        k = clock(T, st); ph = phase(k)
        if st["status"] == "removed": return err("The invigilator has removed you from this test. Contact the academy.", 403)
        if st["status"] == "finished": return err("You have already finished this test", 409)
        if ph == "early": return err(f"The test area opens at {local(k['opens'])}", 409)
        if ph == "over" or (ph == "handin" and st["status"] != "in" and not (T["uploads"] and st["entered_at"])): return err("This test is over", 409)   # a reload while handing in is fine
        if not st["entered_at"] and not st["late_ok"] and T["late_min"] and utcnow() > k["starts"] + mins(T["late_min"]):
            return err("It is too late to enter this test. Contact the academy: the invigilator can let you in.", 409)
        if d.get("accept_rules") is not True: return err("Read the rules and tick the box first")
        n = text(utcnow())
        kind = "entered" if not st["entered_at"] else "other_device" if st["status"] == "in" and st["client_id"] != cl else "entered_again"
        db().execute("UPDATE final_test_students SET status='in', client_id=?, entered_at=COALESCE(entered_at,?), last_seen_at=?, away=0, hand=0, cam=0, mic=0, frame=NULL WHERE test_id=? AND student_id=?",
                     (cl, n, n, tid, g.user["id"]))
        db().execute("DELETE FROM final_test_signals WHERE test_id=? AND to_peer=?", (tid, f"s:{g.user['id']}"))
        event(tid, g.user["id"], kind); db().commit()
        return jsonify(ok=True, ice=ice())

    @app.post("/api/final-tests/<int:tid>/beat")
    @STUDENT
    def ft_beat(tid):
        T, st = mine(tid)
        if not st: return err("Final test not found", 404)
        d, n = request.get_json(silent=True) or {}, utcnow()
        k = clock(T, st); ph = phase(k, n)
        base = {"now": ts(n), "phase": ph, "title": T["title"], "camera": T["camera"], "mic": bool(T["mic"]), **times(k)}
        if st["status"] != "in": return jsonify(status=st["status"], **base)
        if st["client_id"] != str(d.get("client") or ""): return jsonify(status="elsewhere", **base)
        if ph == "over": close_out(T); return jsonify(status="finished", **base)
        sid, flag = g.user["id"], lambda x: 1 if d.get(x) is True else 0
        cam, mic, away = flag("cam"), flag("mic"), flag("away")
        hand = flag("hand") if isinstance(d.get("hand"), bool) else st["hand"]   # sent only when the student presses it; the invigilator may lower it
        gap = int((n - parse(st["last_seen_at"])).total_seconds()) if st["last_seen_at"] else 0
        if gap > 45: event(tid, sid, "gap", str(gap))
        paper_handin = ph == "handin" and T["uploads"]   # v0.8.86: the phone is used to scan now, so another app or a camera that goes off is expected
        if cam != st["cam"] and not paper_handin: event(tid, sid, "cam_on" if cam else "cam_off")
        if ph == "waiting" or paper_handin: away = 0   # before the start a student may look elsewhere
        if away != st["away"]: event(tid, sid, "left_page" if away else "back")
        if hand and not st["hand"]: event(tid, sid, "hand")
        db().execute("UPDATE final_test_students SET last_seen_at=?, cam=?, mic=?, away=?, away_count=away_count+?, hand=? WHERE test_id=? AND student_id=? AND status='in'",
                     (text(n), cam, mic, away, 1 if away and not st["away"] else 0, hand, tid, sid))
        sig = take_signals(tid, f"s:{sid}")
        db().commit()
        ready = T["camera"] != "required" or cam
        P = paper_of(T, st)
        url = P["url"] if ph in ("running", "handin") else None
        msgs = rows("SELECT m.id,m.student_id,m.from_staff,m.body,m.at,CASE WHEN u.role='teacher' THEN u.full_name END AS teacher FROM final_test_messages m LEFT JOIN users u ON u.id=m.user_id "
                    "WHERE m.test_id=? AND m.id>? AND (m.student_id=? OR (m.student_id IS NULL AND m.from_staff=1 AND (m.batch_id IS NULL OR m.batch_id=?))) ORDER BY m.id LIMIT 100",
                    (tid, int(d.get("after") or 0) if str(d.get("after") or 0).isdigit() else 0, sid, batch_of(T, st)["id"]))
        return jsonify(status="in", url=(embed_url(url) if T["embed"] else url) if url and ready else None, embed=bool(T["embed"]), has_link=bool(P["url"]),
                       signals=sig, messages=msgs, hand=bool(hand), **base,
                       has_paper=bool(P["file"]), paper=P["file"][:12] if P["file"] and ready and ph in ("reading", "running") else None,
                       uploads=bool(T["uploads"]), files=papers.files(tid, sid) if paper_handin else [], check=st["check_state"], check_note=st["check_note"], paper_id=P["id"])

    @app.post("/api/final-tests/<int:tid>/frame")
    @STUDENT
    def ft_frame(tid):
        T, st, bad = inside(tid)
        if bad: return bad
        if T["camera"] == "off": return err("The camera is off for this test", 409)
        s = str((request.get_json(silent=True) or {}).get("image") or "")
        if len(s) > MAX_FRAME * 4 // 3 + 4: return err("The picture is too large", 413)
        try: raw = base64.b64decode(s, validate=True)
        except ValueError: return err("Not a picture")
        if raw[:3] != b"\xff\xd8\xff": return err("Not a picture")
        db().execute("UPDATE final_test_students SET frame=?, frame_at=? WHERE test_id=? AND student_id=? AND status='in'", (s, text(utcnow()), tid, g.user["id"])); db().commit()
        return jsonify(ok=True)

    @app.post("/api/final-tests/<int:tid>/finish")
    @STUDENT
    def ft_finish(tid):
        T, st, bad = inside(tid)
        if bad: return bad
        if phase(clock(T, st)) == "waiting":   # leaving before the start: not finished, may come back
            db().execute("UPDATE final_test_students SET status='allowed', client_id=NULL, frame=NULL, cam=0, mic=0, hand=0 WHERE test_id=? AND student_id=?", (tid, g.user["id"]))
            event(tid, g.user["id"], "left_before"); db().commit()
            return jsonify(ok=True, status="allowed")
        if T["uploads"] and st["check_state"] != "ok": return err("The invigilator has to check your pages first" if st["check_state"] == "waiting" else "Hand in your pages first", 409)
        db().execute("UPDATE final_test_students SET status='finished', work='submitted', handed_in_at=COALESCE(handed_in_at,?), finished_at=?, client_id=NULL, frame=NULL, cam=0, mic=0, hand=0, away=0 WHERE test_id=? AND student_id=?",
                     (text(utcnow()), text(utcnow()), tid, g.user["id"]))
        event(tid, g.user["id"], "finished")
        db().commit()
        return jsonify(ok=True, status="finished")

    # ---------- both sides ----------
    BOTH = auth("admin", "teacher", "invigilator", "student", perm={"admin": AREA, "teacher": "classroom"})

    @app.post("/api/final-tests/<int:tid>/messages")
    @BOTH
    def ft_message(tid):
        d = request.get_json(silent=True) or {}
        body = str(d.get("body") or "").strip()[:1000]
        if g.user["role"] == "student":
            T, st, bad = inside(tid)
            if bad: return bad
            sid, staff = g.user["id"], 0
        else:
            T, staff = sit(tid), 1
            if not T: return err("Final test not found", 404)
            sid = d.get("student_id") or None
            if sid is not None and not (str(sid).isdigit() and seat(tid, int(sid))[1]): return err("Student not found in this test", 404)
        if not body: return err("Write a message")
        to = sorted(teaches(T)) if g.user["role"] == "teacher" and not sid and len(batches(T)) > 1 else [None]   # "everyone" of a teacher = their own classes
        for b in to: mid = db().execute("INSERT INTO final_test_messages(test_id,student_id,from_staff,user_id,body,at,batch_id) VALUES(?,?,?,?,?,?,?)", (tid, sid, staff, g.user["id"], body, text(utcnow()), b)).lastrowid
        db().commit()
        return jsonify(id=mid), 201

    @app.post("/api/final-tests/<int:tid>/signal")
    @BOTH
    def ft_signal(tid):
        """Notes between one student's page and one staff page, or (v0.8.94) between two staff pages in the room. Everyone writes only as themselves, and a
        student never to or about another student."""
        d = request.get_json(silent=True) or {}
        to, kind, data = str(d.get("to") or ""), d.get("kind"), d.get("data")
        if g.user["role"] == "student":
            T, st, bad = inside(tid)
            if bad: return bad
            frm, ok = f"s:{g.user['id']}", kind == "offer" and re.fullmatch(r"v:\d+:[A-Za-z0-9]{8,40}", to)
            if ok:   # only to someone who may watch this test
                v = one("SELECT id,role,permissions FROM users WHERE id=? AND is_active=1", (int(to.split(":")[1]),))
                ok = v and ((v["role"] == "admin" and c.has_perm(v, AREA)) or (v["role"] == "teacher" and c.has_perm(v, "classroom") and batch_of(T, st)["id"] in teaches(T, v["id"])) or one("SELECT 1 AS x FROM final_test_invigilators WHERE test_id=? AND user_id=?", (tid, v["id"])))
        else:
            if not sit(tid): return err("Final test not found", 404)
            frm = str(d.get("peer") or "")
            m = re.fullmatch(r"s:(\d+)", to)
            ok = re.fullmatch(rf"v:{g.user['id']}:[A-Za-z0-9]{{8,40}}", frm)
            if ok and STAFF_PEER.fullmatch(to):   # another member of the staff, who is in the room now
                ok = kind in ("offer", "answer") and one("SELECT 1 AS x FROM final_test_staff WHERE test_id=? AND peer=? AND user_id<>? AND seen_at>=?", (tid, to, g.user["id"], text(utcnow() - dt.timedelta(seconds=STAFF_SECONDS))))
            else: ok = ok and kind in ("want", "answer", "snap") and m and seat(tid, int(m.group(1)))[1]
        if not ok or (data is not None and (not isinstance(data, str) or len(data) > MAX_SIGNAL)): return err("Not allowed", 400)
        db().execute("DELETE FROM final_test_signals WHERE test_id=? AND at<?", (tid, text(utcnow() - dt.timedelta(seconds=SIGNAL_SECONDS))))
        db().execute("INSERT INTO final_test_signals(test_id,to_peer,from_peer,kind,data,at) VALUES(?,?,?,?,?,?)", (tid, to, frm, kind, data, text(utcnow()))); db().commit()
        return jsonify(ok=True)

    # ---------- v0.8.86: question paper, hand-in and grading ----------
    import finalpapers
    from types import SimpleNamespace
    papers = finalpapers.register(app, c, SimpleNamespace(AREA=AREA, ENROLLED=ENROLLED, ADMIN=ADMIN, STUDENT=STUDENT, test=test, row=row, watch=watch, mine=mine, inside=inside, event=event,
                                  clock=clock, phase=phase, utcnow=utcnow, text=text, card=card, close_out=close_out, invigilators=invigilators, local=local, batches=batches, batch_of=batch_of,
                                  teaches=teaches, own=own, paper_of=paper_of, papers_of=papers_of, link_error=link_error))
