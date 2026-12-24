"""v0.8.87: Meeting room. Meetings and orientations inside the portal: everyone can talk, show their camera and write; hosts present.

Who does what
  Setting up      admins and teachers with the area "hold_meetings" (part of "everything"). A teacher can invite the staff or a batch they teach.
  Host            the person who made the meeting, the hosts chosen on it, and every admin with the area. Hosts present, mute, remove, end.
  Everyone else   sees the meetings meant for them, joins, talks, writes, raises a hand; presents when the meeting allows it.

How people are connected (meetings.mode, chosen when the first person comes in)
  livekit   A LiveKit media server passes the sound and picture on. Used when LIVEKIT_URL, LIVEKIT_API_KEY and LIVEKIT_API_SECRET are set.
  direct    No account needed: every browser connects straight to every other one (WebRTC). Each person then sends their sound and picture to
            everybody separately, so it is only for small meetings: at most DIRECT_MAX people.
In both, the portal decides who is in the room and who is presenting; a page plays only the people in the list the portal gives it.
NOTHING IS RECORDED. Messages and who came (and for how long) are kept.

  GET    /api/meetings                     the meetings this person may see
  GET    /api/meetings/options             batches and possible hosts, for the form
  POST   /api/meetings                     {title, note, audience, batch_id, now | date+time, duration_min, present, host_ids}
  GET    /api/meetings/<id>                hosts: settings and attendance
  PATCH  /api/meetings/<id>                who made it, or an admin with the area
  DELETE /api/meetings/<id>                the same
  POST   /api/meetings/<id>/enter          {client}: a place in the room, and how to connect
  POST   /api/meetings/<id>/beat           {client, mic, cam, hand, after}: every few seconds; answers with the state of the room
  POST   /api/meetings/<id>/leave          {client}
  POST   /api/meetings/<id>/signal         {client, to, to_client, kind, data}: direct connections only
  POST   /api/meetings/<id>/messages       {client, body}
  POST   /api/meetings/<id>/present        {client, on}
  POST   /api/meetings/<id>/control        hosts: {action: mute | mute_all | lower | remove | allow | stop_present | present_rule, user_id, value}
  POST   /api/meetings/<id>/end            hosts
"""
import datetime as dt
import json
import os
import re
import urllib.request

import jwt
from flask import g, jsonify, request

AREA = "hold_meetings"
FMT = "%Y-%m-%d %H:%M:%S"
UTC = dt.timezone.utc
MVT = dt.timezone(dt.timedelta(hours=5))
DIRECT_MAX = 8
ONLINE_SECONDS = 20
OPENS_MIN = 15               # people can come in this long before the start (or as soon as a host is in)
GRACE_MIN = 120              # a meeting nobody ended closes this long after its planned end
SIGNAL_SECONDS = 60
MAX_SIGNAL = 60_000
CLIENT = re.compile(r"^[A-Za-z0-9]{8,40}$")
ROLES = ("admin", "teacher", "student", "invigilator")
STUN = ["stun:stun.l.google.com:19302", "stun:stun.cloudflare.com:3478"]


def register(app, c, now, setting):
    """now() -> timezone-aware datetime; setting(key) -> the saved value or its default."""
    db, rows, one, audit, err, auth = c.db, c.rows, c.one, c.audit, c.err, c.auth
    ANY = auth(*ROLES)
    MAKER = auth("admin", "teacher", perm=AREA)

    def utcnow(): return now().astimezone(UTC).replace(microsecond=0)
    def text(d): return d.astimezone(UTC).strftime(FMT)
    def parse(s): return dt.datetime.strptime(s, FMT).replace(tzinfo=UTC)
    def ts(d): return int(d.timestamp())
    def local(d): return d.astimezone(MVT).strftime("%d %b %Y, %H:%M")
    def mins(n): return dt.timedelta(minutes=n)
    def body(): return request.get_json(silent=True) or {}

    # ---------- LiveKit ----------
    def lk():
        """(url, key, secret) or None. From the server's environment only: the secret is never kept in the database or shown on a screen."""
        v = [str(app.config.get(k) or os.environ.get(k) or "").strip() for k in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET")]
        return v if all(v) else None

    def lk_token(video, identity=None, name=None, minutes=10):
        _, key, secret = lk()
        n = dt.datetime.now(UTC)   # the real time: LiveKit checks it
        p = {"iss": key, "nbf": n - dt.timedelta(seconds=30), "exp": n + mins(minutes), "video": video}
        if identity: p.update(sub=identity, name=name)
        return jwt.encode(p, secret, "HS256")

    def room_name(mid): return f"baleegh-meeting-{mid}"

    def lk_call(method, data):
        """RemoveParticipant or DeleteRoom. Best effort: the portal has already taken the person off its own list."""
        if not lk(): return
        url = re.sub(r"^ws", "http", lk()[0].rstrip("/")) + "/twirp/livekit.RoomService/" + method
        head = {"Content-Type": "application/json", "Authorization": "Bearer " + lk_token({"roomAdmin": True, "roomCreate": True, "room": data["room"]}, minutes=2)}
        send = app.extensions.get("livekit_send")   # tests
        try:
            if send: send(url, head, data)
            else: urllib.request.urlopen(urllib.request.Request(url, json.dumps(data).encode(), head), timeout=4).close()
        except Exception as x: app.logger.warning("LiveKit %s: %s", method, x)

    # ---------- who may do what ----------
    def meeting(mid): return one("SELECT m.*, b.code AS batch_code, u.full_name AS made_by FROM meetings m LEFT JOIN batches b ON b.id=m.batch_id LEFT JOIN users u ON u.id=m.created_by WHERE m.id=?", (mid,))
    def boss(u): return u["role"] == "admin" and c.has_perm(u, AREA)
    def host_ids(mid): return {r["user_id"] for r in rows("SELECT user_id FROM meeting_hosts WHERE meeting_id=?", (mid,))}
    def is_host(M, u, hosts=None): return boss(u) or M["created_by"] == u["id"] or u["id"] in (host_ids(M["id"]) if hosts is None else hosts)
    def manages(M, u): return boss(u) or (M["created_by"] == u["id"] and c.has_perm(u, AREA))

    def my_batches(u):
        if u["role"] == "teacher": return set(app.extensions["teacher_batches"](u["id"]))
        if u["role"] == "student": return {r["batch_id"] for r in rows("SELECT batch_id FROM enrollments WHERE student_id=? AND status='active'", (u["id"],))}
        return set()

    def invited(M, u, batches):
        a = M["audience"]
        return a == "everyone" or (a == "staff" and u["role"] != "student") or (a == "students" and u["role"] == "student") or (a == "batch" and M["batch_id"] in batches)

    def find(mid):
        """(meeting, is this person a host) or (None, False). A meeting not meant for someone does not exist for them."""
        M = meeting(mid)
        if not M: return None, False
        h = is_host(M, g.user)
        return (M, h) if h or invited(M, g.user, my_batches(g.user)) else (None, False)

    def audience(M):
        """Everyone the meeting is for, and its hosts (active accounts)."""
        a = M["audience"]
        if a == "batch":
            t = one("SELECT teacher_id FROM batches WHERE id=?", (M["batch_id"],))
            ids = {r["student_id"] for r in rows("SELECT e.student_id FROM enrollments e JOIN users u ON u.id=e.student_id WHERE e.batch_id=? AND e.status='active' AND u.is_active=1", (M["batch_id"],))} | ({t["teacher_id"]} if t and t["teacher_id"] else set())
        else:
            who = {"everyone": ROLES, "staff": ("admin", "teacher", "invigilator"), "students": ("student",)}[a]
            ids = {r["id"] for r in rows(f"SELECT id FROM users WHERE is_active=1 AND role IN ({','.join('?' * len(who))})", who)}
        return ids | host_ids(M["id"]) | ({M["created_by"]} if M["created_by"] else set())

    # ---------- times and people ----------
    def seen(n): return text(n - dt.timedelta(seconds=ONLINE_SECONDS))
    def inside(mid, n): return rows("SELECT p.*, u.full_name, u.role FROM meeting_people p JOIN users u ON u.id=p.user_id WHERE p.meeting_id=? AND p.status='in' AND p.last_seen_at>=? ORDER BY p.first_at, p.user_id", (mid, seen(n)))
    def closes(M): return parse(M["starts_at"]) + mins(M["duration_min"] + GRACE_MIN)

    def phase(M, n, host_in=False):
        if M["ended_at"] or n >= closes(M): return "over"
        return "open" if host_in or n >= parse(M["starts_at"]) - mins(OPENS_MIN) else "early"

    def host_inside(M, people, hosts):
        return any(p["user_id"] in hosts or p["user_id"] == M["created_by"] or p["role"] == "admin" for p in people)

    def card(M, u, n, hosts, people):
        s = parse(M["starts_at"])
        return {"id": M["id"], "title": M["title"], "note": M["note"], "audience": M["audience"], "batch_id": M["batch_id"], "batch_code": M["batch_code"], "starts_at": ts(s), "ends_at": ts(s + mins(M["duration_min"])),
                "opens_at": ts(s - mins(OPENS_MIN)), "duration_min": M["duration_min"], "present": M["present"], "made_by": M["made_by"], "phase": phase(M, n, host_inside(M, people, hosts)), "ended": bool(M["ended_at"]),
                "inside": len(people), "host": is_host(M, u, hosts), "manage": manages(M, u)}

    # ---------- the list ----------
    @app.get("/api/meetings")
    @ANY
    def mr_list():
        u, n, mine, out = g.user, utcnow(), my_batches(g.user), []
        hosts, people = {}, {}
        for r in rows("SELECT meeting_id,user_id FROM meeting_hosts"): hosts.setdefault(r["meeting_id"], set()).add(r["user_id"])
        for r in rows("SELECT p.meeting_id,p.user_id,u.role FROM meeting_people p JOIN users u ON u.id=p.user_id WHERE p.status='in' AND p.last_seen_at>=?", (seen(n),)): people.setdefault(r["meeting_id"], []).append(r)
        for M in rows("SELECT m.*, b.code AS batch_code, u.full_name AS made_by FROM meetings m LEFT JOIN batches b ON b.id=m.batch_id LEFT JOIN users u ON u.id=m.created_by ORDER BY m.starts_at DESC, m.id DESC LIMIT 300"):
            hs = hosts.get(M["id"], set())
            if is_host(M, u, hs) or invited(M, u, mine): out.append(card(M, u, n, hs, people.get(M["id"], [])))
        can = u["role"] in ("admin", "teacher") and c.has_perm(u, AREA)
        return jsonify(meetings=out[:100], now=ts(n), can_add=can, big=bool(lk()), direct_max=DIRECT_MAX)

    @app.get("/api/meetings/options")
    @MAKER
    def mr_options():
        u, own = g.user, my_batches(g.user)
        bs = rows("SELECT b.id,b.code,b.status,c.name AS course_name FROM batches b JOIN courses c ON c.id=b.course_id WHERE b.status<>'closed' ORDER BY b.id DESC")
        return jsonify(batches=[b for b in bs if u["role"] == "admin" or b["id"] in own], audiences=["batch", "staff", "students", "everyone"] if u["role"] == "admin" else ["batch", "staff"],
                       staff=rows("SELECT id,full_name,role FROM users WHERE role<>'student' AND is_active=1 AND id<>? ORDER BY full_name", (u["id"],)))

    # ---------- setting up ----------
    def fields(d, old=None):
        """(values, None) or (None, message). old=None: a new meeting."""
        out, new, u = {}, old is None, g.user
        if new or "title" in d:
            v = re.sub(r"\s+", " ", str(d.get("title") or "")).strip()
            if not v: return None, "Give the meeting a title"
            out["title"] = v[:160]
        if new or "note" in d: out["note"] = str(d.get("note") or "").strip()[:2000] or None
        if new or "audience" in d or "batch_id" in d:
            a = d.get("audience", None if new else old["audience"])
            if a not in ("everyone", "staff", "students", "batch"): return None, "Choose who the meeting is for"
            b = None
            if a == "batch":
                try: b = int(d.get("batch_id") or (old or {}).get("batch_id"))
                except (TypeError, ValueError): return None, "Choose the batch"
                if not one("SELECT id FROM batches WHERE id=?", (b,)): return None, "Batch not found"
            if u["role"] == "teacher" and (a not in ("batch", "staff") or (b and b not in my_batches(u))): return None, "You can invite the staff or a batch you teach"
            out["audience"], out["batch_id"] = a, b
        if new and d.get("now"): out["starts_at"] = text(utcnow())
        elif new or "date" in d or "time" in d:
            was = parse(old["starts_at"]).astimezone(MVT) if old else None   # only one of the two may be sent when changing
            day, hm = d.get("date") or (was and was.strftime("%Y-%m-%d")), d.get("time") or (was and was.strftime("%H:%M"))
            try: s = dt.datetime.strptime(f"{day} {hm}", "%Y-%m-%d %H:%M").replace(tzinfo=MVT)
            except ValueError: return None, "Enter the date and the start time"
            out["starts_at"] = text(s)
            if (new or out["starts_at"][:16] != old["starts_at"][:16]) and s < now() - mins(5): return None, "The start time is in the past"
            if not new and out["starts_at"][:16] == old["starts_at"][:16]: out["starts_at"] = old["starts_at"]   # a meeting started "now" has seconds
        if new or "duration_min" in d:
            try: v = int(d.get("duration_min") or 60)
            except (TypeError, ValueError): return None, "Length: enter a whole number"
            if not 5 <= v <= 480: return None, "Length: must be between 5 and 480 minutes"
            out["duration_min"] = v
        if new or "present" in d:
            out["present"] = d.get("present") or "hosts"
            if out["present"] not in ("hosts", "everyone"): return None, "Choose who may present"
        return out, None

    def set_hosts(mid, ids):
        """Replaces the hosts. Returns an error message or None. Does not commit."""
        try: ids = {int(i) for i in ids or []}
        except (TypeError, ValueError): return "Host not found"
        ok, had = {r["id"] for r in rows("SELECT id FROM users WHERE role<>'student' AND is_active=1")}, host_ids(mid)
        if ids - ok - had: return "Only staff can be hosts"
        for i in had - ids: db().execute("DELETE FROM meeting_hosts WHERE meeting_id=? AND user_id=?", (mid, i))
        for i in ids - had: db().execute("INSERT INTO meeting_hosts(meeting_id,user_id) VALUES(?,?)", (mid, i))
        return None

    def tell(M, title, words, skip=()):
        c.notify(audience(M) - {g.user["id"]} - set(skip), "meeting", title, words, f"meeting_room:{M['id']}")

    @app.post("/api/meetings")
    @MAKER
    def mr_add():
        d = body(); v, m = fields(d)
        if m: return err(m)
        n = text(utcnow())
        if d.get("now"): v["opened_at"] = n   # everyone is told now, not again when the host comes in
        mid = db().execute(f"INSERT INTO meetings({','.join(v)},created_by,created_at) VALUES({','.join('?' * (len(v) + 2))})", (*v.values(), g.user["id"], n)).lastrowid
        m = set_hosts(mid, d.get("host_ids"))
        if m: db().rollback(); return err(m)
        M = meeting(mid)
        if d.get("now"): tell(M, f"Meeting now: {M['title']}", "It is starting. Tap to join.")
        else: tell(M, f"Meeting: {M['title']}", f"Starts {local(parse(M['starts_at']))} in the Meeting room.")
        audit("meeting_add", "meeting", mid, f"{M['title']}, {local(parse(M['starts_at']))}", batch_id=M["batch_id"]); db().commit()
        return jsonify(id=mid), 201

    @app.get("/api/meetings/<int:mid>")
    @ANY
    def mr_get(mid):
        M, h = find(mid)
        if not M: return err("Meeting not found", 404)
        if not h: return err("Only a host can see this", 403)
        n, hs = utcnow(), host_ids(mid)
        came = rows("SELECT p.user_id AS id,u.full_name,u.login_id,u.role,p.status,p.first_at,p.last_seen_at,p.seconds FROM meeting_people p JOIN users u ON u.id=p.user_id WHERE p.meeting_id=? ORDER BY u.full_name", (mid,))
        missing = []
        if M["audience"] == "batch":
            ids = {p["id"] for p in came}
            missing = [r for r in rows("SELECT u.id,u.full_name,u.login_id FROM enrollments e JOIN users u ON u.id=e.student_id WHERE e.batch_id=? AND e.status='active' ORDER BY u.full_name", (M["batch_id"],)) if r["id"] not in ids]
        s = parse(M["starts_at"]).astimezone(MVT)
        return jsonify(**card(M, g.user, n, hs, inside(mid, n)), date=s.strftime("%Y-%m-%d"), time=s.strftime("%H:%M"), host_ids=sorted(hs), came=came, missing=missing)

    @app.patch("/api/meetings/<int:mid>")
    @MAKER
    def mr_edit(mid):
        M = meeting(mid)
        if not M or not manages(M, g.user): return err("Meeting not found", 404)
        d = body(); v, m = fields(d, M)
        if m: return err(m)
        ch = {k: x for k, x in v.items() if x != M[k]}
        if phase(M, utcnow()) == "over" and set(ch) - {"title", "note"}: return err("This meeting is over. Set up a new one.", 409)
        before = audience(M)
        if ch: db().execute(f"UPDATE meetings SET {','.join(k + '=?' for k in ch)} WHERE id=?", (*ch.values(), mid))
        if "host_ids" in d:
            m = set_hosts(mid, d["host_ids"])
            if m: db().rollback(); return err(m)
        M2 = meeting(mid)
        if "starts_at" in ch: tell(M2, f"New time: {M2['title']}", f"The meeting now starts {local(parse(M2['starts_at']))}")
        elif phase(M2, utcnow()) != "over": tell(M2, f"Meeting: {M2['title']}", f"Starts {local(parse(M2['starts_at']))} in the Meeting room.", skip=before)   # only people added now
        audit("meeting_update", "meeting", mid, "; ".join(f"{k}: {M[k]} -> {ch[k]}"[:120] for k in ch) or "no change", batch_id=M2["batch_id"]); db().commit()
        return jsonify(ok=True)

    @app.delete("/api/meetings/<int:mid>")
    @MAKER
    def mr_delete(mid):
        M = meeting(mid)
        if not M or not manages(M, g.user): return err("Meeting not found", 404)
        n = utcnow()
        if inside(mid, n): return err("People are in this meeting. End it first.", 409)
        if phase(M, n) != "over" and parse(M["starts_at"]) > n: tell(M, f"Cancelled: {M['title']}", f"The meeting of {local(parse(M['starts_at']))} will not take place.")
        for t in ("signals", "messages", "people", "hosts"): db().execute(f"DELETE FROM meeting_{t} WHERE meeting_id=?", (mid,))
        db().execute("DELETE FROM meetings WHERE id=?", (mid,))
        audit("meeting_delete", "meeting", mid, M["title"], batch_id=M["batch_id"]); db().commit()
        return jsonify(ok=True)

    # ---------- in the room ----------
    W = " WHERE meeting_id=? AND user_id=?"

    def ice():
        out = [{"urls": STUN}]
        if setting("turn_url"): out.append({"urls": [x.strip() for x in setting("turn_url").split(",") if x.strip()], "username": setting("turn_username"), "credential": setting("turn_credential")})
        return out

    def place(mid, d):
        """(meeting, host, my row, None) when this page holds this person's place in the room, else (.., answer)."""
        M, h = find(mid)
        if not M: return None, False, None, err("Meeting not found", 404)
        p = one("SELECT * FROM meeting_people" + W, (mid, g.user["id"]))
        if not p or p["status"] != "in" or p["client_id"] != d.get("client") or phase(M, utcnow(), True) == "over": return M, h, None, err("You are not in this meeting", 409)
        return M, h, p, None

    @app.post("/api/meetings/<int:mid>/enter")
    @ANY
    def mr_enter(mid):
        M, h = find(mid)
        if not M: return err("Meeting not found", 404)
        cl, uid, n = str(body().get("client") or ""), g.user["id"], utcnow()
        if not CLIENT.match(cl): return err("Reload the page and try again")
        people = inside(mid, n); others = [p for p in people if p["user_id"] != uid]
        ph = phase(M, n, h or host_inside(M, people, host_ids(mid)))
        if ph == "over": return err("This meeting is over", 409)
        if ph == "early": return err(f"The meeting opens at {local(parse(M['starts_at']) - mins(OPENS_MIN))}", 409)
        old = one("SELECT * FROM meeting_people" + W, (mid, uid))
        if old and old["status"] == "removed" and not h: return err("A host has removed you from this meeting", 403)
        mode = M["mode"] if others and M["mode"] else "livekit" if lk() else "direct"   # everyone inside must be connected the same way
        if mode == "livekit" and not lk(): mode = "direct"
        if mode == "direct" and len(others) >= DIRECT_MAX: return err(f"This meeting is full. Without the video service a meeting can hold {DIRECT_MAX} people.", 409)
        if mode != M["mode"]: db().execute("UPDATE meetings SET mode=? WHERE id=?", (mode, mid))
        db().execute("INSERT OR IGNORE INTO meeting_people(meeting_id,user_id,first_at,last_seen_at) VALUES(?,?,?,?)", (mid, uid, text(n), text(n)))
        db().execute("UPDATE meeting_people SET status='in', client_id=?, last_seen_at=?, mic=0, cam=0, hand=0, mute_req=0" + W, (cl, text(n), mid, uid))
        db().execute("DELETE FROM meeting_signals WHERE meeting_id=? AND (to_user=? OR from_user=?)", (mid, uid, uid))
        if M["presenter_id"] == uid: db().execute("UPDATE meetings SET presenter_id=NULL WHERE id=?", (mid,))
        if h and not M["opened_at"]:
            db().execute("UPDATE meetings SET opened_at=? WHERE id=?", (text(n), mid))
            tell(M, f"Meeting now: {M['title']}", "The room is open. Tap to join.", skip=[p["user_id"] for p in others])
        db().commit()
        out = {"mode": mode, "id": uid, "host": h}
        if mode == "livekit":
            out.update(url=lk()[0], token=lk_token({"room": room_name(mid), "roomJoin": True, "canPublish": True, "canSubscribe": True, "canPublishData": False}, f"{uid}-{cl}", g.user["full_name"]))
        else: out["ice"] = ice()
        return jsonify(out)

    @app.post("/api/meetings/<int:mid>/beat")
    @ANY
    def mr_beat(mid):
        M, h = find(mid); d = body(); uid, n = g.user["id"], utcnow()
        if not M: return jsonify(state="ended")   # deleted, or no longer meant for this person
        p = one("SELECT * FROM meeting_people" + W, (mid, uid))
        if phase(M, n, True) == "over": return jsonify(state="ended")
        if not p or p["status"] == "left": return jsonify(state="out")
        if p["status"] == "removed": return jsonify(state="removed")
        if p["client_id"] != d.get("client"): return jsonify(state="moved")
        gap = max(0, int((n - parse(p["last_seen_at"])).total_seconds()))
        mute = bool(p["mute_req"])
        hand = int(d["hand"]) if isinstance(d.get("hand"), bool) else p["hand"]   # sent only when pressed; a host may lower it
        db().execute("UPDATE meeting_people SET last_seen_at=?, seconds=seconds+?, mic=?, cam=?, hand=?, mute_req=0" + W + " AND status='in'",
                     (text(n), gap if gap <= ONLINE_SECONDS else 0, 0 if mute else int(d.get("mic") is True), int(d.get("cam") is True), hand, mid, uid))
        sig = rows("SELECT id,from_user,from_client,kind,data FROM meeting_signals WHERE meeting_id=? AND to_user=? AND to_client=? ORDER BY id", (mid, uid, p["client_id"])) if M["mode"] == "direct" else []
        if sig: db().execute(f"DELETE FROM meeting_signals WHERE id IN ({','.join('?' * len(sig))})", [s["id"] for s in sig])
        db().commit()
        people, hs = inside(mid, n), host_ids(mid)
        # an admin who may hold meetings is a host too; one lookup for the few admins inside
        full = {r["id"] for r in rows("SELECT id,role,permissions FROM users WHERE id IN (SELECT user_id FROM meeting_people WHERE meeting_id=? AND status='in') AND role='admin'", (mid,)) if c.has_perm(r, AREA)}
        try: after = int(d.get("after") or 0)
        except (TypeError, ValueError): after = 0
        msgs = rows("SELECT m.id,m.user_id,m.body,m.at,u.full_name AS who FROM meeting_messages m LEFT JOIN users u ON u.id=m.user_id WHERE m.meeting_id=? AND m.id>? ORDER BY m.id DESC LIMIT 200", (mid, after))[::-1]
        out = [] if not h else rows("SELECT u.id,u.full_name FROM meeting_people p JOIN users u ON u.id=p.user_id WHERE p.meeting_id=? AND p.status='removed' ORDER BY u.full_name", (mid,))
        return jsonify(state="ok", title=M["title"], now=ts(n), ends_at=ts(parse(M["starts_at"]) + mins(M["duration_min"])), closes_at=ts(closes(M)), host=h, present=M["present"], mute=mute, hand=bool(hand),
                       presenter=M["presenter_id"] if any(x["user_id"] == M["presenter_id"] for x in people) else None, messages=msgs, removed=out,
                       signals=[{"from": s["from_user"], "client": s["from_client"], "kind": s["kind"], "data": s["data"]} for s in sig],
                       people=[{"id": x["user_id"], "client": x["client_id"], "name": x["full_name"], "role": x["role"], "mic": bool(x["mic"]), "cam": bool(x["cam"]), "hand": bool(x["hand"]),
                                "host": x["user_id"] in hs or x["user_id"] in full or x["user_id"] == M["created_by"]} for x in people])

    @app.post("/api/meetings/<int:mid>/leave")
    @ANY
    def mr_leave(mid):
        db().execute("UPDATE meeting_people SET status='left', client_id=NULL, mic=0, cam=0, hand=0" + W + " AND status='in' AND client_id=?", (mid, g.user["id"], str(body().get("client") or "")))
        db().execute("UPDATE meetings SET presenter_id=NULL WHERE id=? AND presenter_id=? AND NOT EXISTS (SELECT 1 FROM meeting_people WHERE meeting_id=? AND user_id=? AND status='in')", (mid, g.user["id"], mid, g.user["id"]))
        db().commit()
        return jsonify(ok=True)

    @app.post("/api/meetings/<int:mid>/signal")
    @ANY
    def mr_signal(mid):
        d = body(); M, h, p, no = place(mid, d)
        if no: return no
        data = d.get("data")
        if d.get("kind") not in ("offer", "answer") or not isinstance(data, str) or len(data) > MAX_SIGNAL: return err("Bad connection note")
        to = one("SELECT client_id FROM meeting_people WHERE meeting_id=? AND user_id=? AND status='in'", (mid, d.get("to") if isinstance(d.get("to"), int) else 0))
        if not to or to["client_id"] != d.get("to_client"): return jsonify(ok=False)   # they left or reloaded a moment ago
        n = utcnow()
        db().execute("DELETE FROM meeting_signals WHERE meeting_id=? AND at<?", (mid, text(n - dt.timedelta(seconds=SIGNAL_SECONDS))))
        db().execute("INSERT INTO meeting_signals(meeting_id,to_user,to_client,from_user,from_client,kind,data,at) VALUES(?,?,?,?,?,?,?,?)",
                     (mid, d["to"], d["to_client"], g.user["id"], p["client_id"], d["kind"], data, text(n))); db().commit()
        return jsonify(ok=True)

    @app.post("/api/meetings/<int:mid>/messages")
    @ANY
    def mr_message(mid):
        d = body(); M, h, p, no = place(mid, d)
        if no: return no
        b = str(d.get("body") or "").strip()[:1000]
        if not b: return err("Write a message")
        db().execute("INSERT INTO meeting_messages(meeting_id,user_id,body,at) VALUES(?,?,?,?)", (mid, g.user["id"], b, text(utcnow()))); db().commit()
        return jsonify(ok=True), 201

    @app.post("/api/meetings/<int:mid>/present")
    @ANY
    def mr_present(mid):
        d = body(); M, h, p, no = place(mid, d)
        if no: return no
        uid = g.user["id"]
        if not d.get("on"):
            db().execute("UPDATE meetings SET presenter_id=NULL WHERE id=? AND presenter_id=?", (mid, uid)); db().commit(); return jsonify(ok=True)
        if not h and M["present"] != "everyone": return err("Only hosts can present in this meeting. Raise your hand to ask.", 403)
        cur = next((x for x in inside(mid, utcnow()) if x["user_id"] == M["presenter_id"]), None)
        if cur and cur["user_id"] != uid and not h: return err(f"{cur['full_name']} is presenting now", 409)   # a host can take over
        db().execute("UPDATE meetings SET presenter_id=? WHERE id=?", (uid, mid)); db().commit()
        return jsonify(ok=True)

    @app.post("/api/meetings/<int:mid>/control")
    @ANY
    def mr_control(mid):
        M, h = find(mid)
        if not M: return err("Meeting not found", 404)
        if not h: return err("Only a host can do this", 403)
        d = body(); a, who, me = d.get("action"), d.get("user_id"), g.user["id"]
        if a == "mute_all": db().execute("UPDATE meeting_people SET mute_req=1, mic=0 WHERE meeting_id=? AND status='in' AND mic=1 AND user_id<>?", (mid, me))
        elif a == "stop_present": db().execute("UPDATE meetings SET presenter_id=NULL WHERE id=?", (mid,))
        elif a == "present_rule":
            if d.get("value") not in ("hosts", "everyone"): return err("Choose who may present")
            db().execute("UPDATE meetings SET present=? WHERE id=?", (d["value"], mid))
        elif a in ("mute", "lower", "remove", "allow"):
            p = one("SELECT p.*, u.role, u.permissions, u.full_name FROM meeting_people p JOIN users u ON u.id=p.user_id WHERE p.meeting_id=? AND p.user_id=?", (mid, who if isinstance(who, int) else 0))
            if not p: return err("Person not found in this meeting", 404)
            if a == "mute": db().execute("UPDATE meeting_people SET mute_req=1, mic=0" + W, (mid, who))
            elif a == "lower": db().execute("UPDATE meeting_people SET hand=0" + W, (mid, who))
            elif a == "allow": db().execute("UPDATE meeting_people SET status='left'" + W + " AND status='removed'", (mid, who))
            else:
                if is_host(M, {"id": who, "role": p["role"], "permissions": p["permissions"]}): return err("A host cannot be removed", 409)
                db().execute("UPDATE meeting_people SET status='removed', client_id=NULL, mic=0, cam=0, hand=0" + W, (mid, who))
                db().execute("DELETE FROM meeting_signals WHERE meeting_id=? AND (to_user=? OR from_user=?)", (mid, who, who))
                if M["presenter_id"] == who: db().execute("UPDATE meetings SET presenter_id=NULL WHERE id=?", (mid,))
                audit("meeting_remove", "meeting", mid, f"{M['title']}: {p['full_name']} removed", batch_id=M["batch_id"])
        else: return err("Unknown action")
        db().commit()
        if a == "remove" and M["mode"] == "livekit" and p["client_id"]: lk_call("RemoveParticipant", {"room": room_name(mid), "identity": f"{who}-{p['client_id']}"})
        return jsonify(ok=True)

    @app.post("/api/meetings/<int:mid>/end")
    @ANY
    def mr_end(mid):
        M, h = find(mid)
        if not M: return err("Meeting not found", 404)
        if not h: return err("Only a host can do this", 403)
        if not M["ended_at"]:
            db().execute("UPDATE meetings SET ended_at=?, ended_by=?, presenter_id=NULL WHERE id=?", (text(utcnow()), g.user["id"], mid))
            db().execute("UPDATE meeting_people SET status='left', client_id=NULL, mic=0, cam=0, hand=0 WHERE meeting_id=? AND status='in'", (mid,))
            db().execute("DELETE FROM meeting_signals WHERE meeting_id=?", (mid,))
            audit("meeting_end", "meeting", mid, M["title"], batch_id=M["batch_id"]); db().commit()
            if M["mode"] == "livekit": lk_call("DeleteRoom", {"room": room_name(mid)})
        return jsonify(ok=True)
