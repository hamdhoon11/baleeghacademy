"""v0.8.70: pop-up notifications on phones and computers (Web Push).

How it works:
- A person taps "Turn on phone notifications" (Office, or the bell). The browser asks them; if they allow it, the page sends this server the
  device's push address, which is kept in push_subs (one row per device).
- Everything that lands in the bell (ns.notify) also pops up on every device of that person that said yes, and Office chat messages pop up
  too (ns.push_now). Nothing is sent while the request that caused it fails: pop-ups are queued during the request and sent only after a
  successful answer, so a refused or rolled-back action never notifies anyone.
- Android (Chrome, Edge, Samsung) and computers work in the browser. iPhone and iPad need iOS 16.4 or later AND the portal added to the
  Home Screen (Share -> Add to Home Screen), then the switch turned on inside that app. Apple allows nothing else.
- Keys (VAPID): VAPID_PUBLIC_KEY / VAPID_PRIVATE_KEY from the environment if set, otherwise made once and kept in the settings table under a
  hidden name (never shown or edited on the Settings screen). Changing keys makes every device turn the switch on again.
- Urgent (v0.8.70, Office): the pop-up stays on screen until tapped, vibrates, is never folded into an earlier one, and is sent with
  "Urgency: high" so the push service delivers it at once even when the phone saves battery. No website can override Do Not Disturb by
  itself: it gets through only where the person let the portal through (Office -> "Let urgent alerts through Do Not Disturb").
- A device the push service says is gone (404/410) is deleted. A device that fails 5 times in a row is deleted too.

  GET  /api/push/key            everyone signed in   {enabled, public_key, devices}
  POST /api/push/subscribe      {endpoint, keys:{p256dh, auth}, device}
  POST /api/push/unsubscribe    {endpoint}
  POST /api/push/test           send "Notifications are on" to my own devices; {urgent: true} sends an urgent test (to check Do Not Disturb)
"""
import base64, json, os, concurrent.futures as cf
from urllib.parse import quote

from flask import g, jsonify, request

KEY_SETTING = "_vapid_keys"          # hidden: not in settings_schema.SETTING_KEYS
MAX_FAILS = 5


def _b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def make_keys():
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives import serialization
    k = ec.generate_private_key(ec.SECP256R1())
    priv = _b64(k.private_numbers().private_value.to_bytes(32, "big"))
    pub = _b64(k.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))
    return {"public": pub, "private": priv}


def real_send(sub, payload, keys, subject):
    """Send one push. Returns 'ok', 'gone' (device unsubscribed) or 'fail'."""
    try:
        from pywebpush import webpush, WebPushException
    except ImportError:
        return "fail"
    try:
        webpush(subscription_info={"endpoint": sub["endpoint"], "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]}},
                data=json.dumps(payload), vapid_private_key=keys["private"], vapid_claims={"sub": subject}, ttl=86400, timeout=6,
                headers={"Urgency": "high" if payload.get("urgent") else "normal"})
        return "ok"
    except WebPushException as x:
        code = getattr(getattr(x, "response", None), "status_code", None)
        return "gone" if code in (404, 410) else "fail"
    except Exception:
        return "fail"


def register(app, c):
    db, rows, one, err, auth = c.db, c.rows, c.one, c.err, c.auth
    app.extensions["push_sender"] = real_send          # tests replace this
    app.extensions.setdefault("push_sent", None)        # tests may put a list here to see what would have been sent

    def available():
        try:
            import pywebpush  # noqa: F401
            return True
        except ImportError:
            return False

    def on():
        v = (c.raw_setting("push_enabled") or "1").strip()
        return v not in ("0", "false", "off", "no") and (c.raw_setting("notify_enabled") or "1").strip() not in ("0", "false", "off", "no")

    def keys():
        if os.environ.get("VAPID_PUBLIC_KEY") and os.environ.get("VAPID_PRIVATE_KEY"):
            return {"public": os.environ["VAPID_PUBLIC_KEY"].strip(), "private": os.environ["VAPID_PRIVATE_KEY"].strip()}
        raw = c.raw_setting(KEY_SETTING)
        if raw:
            try: return json.loads(raw)
            except ValueError: pass
        k = make_keys()
        db().execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (KEY_SETTING, json.dumps(k)))
        db().commit()
        return k

    def subject():
        mail = (c.raw_setting("contact_email") or "").strip() or os.environ.get("ADMIN_EMAIL", "")
        return "mailto:" + mail if mail and "@" in mail else "https://baleegh.academy"

    # ---------- queue during a request, send after a good answer ----------
    def queue(user_ids, title, body=None, link=None, tag=None, urgent=False):
        """Called by ns.notify and by Office. Outside a request (scripts) nothing is queued."""
        try: q = g.setdefault("_push_q", [])
        except RuntimeError: return
        q.append((list(dict.fromkeys(u for u in user_ids if u)), str(title)[:120], (str(body)[:240] if body else ""), link, tag, bool(urgent)))

    def flush(q):
        if not q or not on(): return 0
        ids = sorted({u for item in q for u in item[0]})
        if not ids: return 0
        subs = rows(f"SELECT * FROM push_subs WHERE user_id IN ({','.join('?' * len(ids))})", ids)
        if not subs: return 0
        k, subj, send = keys(), subject(), app.extensions["push_sender"]
        jobs = []
        for uids, title, body, link, tag, urgent in q:
            tab = (link or "").split(":")[0]
            url = (f"/?n={quote(link, safe=':')}#{tab}" if ":" in (link or "") else "/#" + tab) if tab else "/"   # the page opens the item itself
            for s in subs:
                if s["user_id"] in uids:
                    jobs.append((s, {"title": title, "body": body, "url": url, "link": link or "", "tag": tag or "", "urgent": urgent}))
        if app.extensions.get("push_sent") is not None:
            app.extensions["push_sent"].extend({"user_id": s["user_id"], **p} for s, p in jobs)
        results = []
        with cf.ThreadPoolExecutor(max_workers=min(8, len(jobs) or 1)) as ex:
            futs = {ex.submit(send, s, p, k, subj): s for s, p in jobs}
            for f in cf.as_completed(futs, timeout=20):
                try: results.append((futs[f], f.result()))
                except Exception: results.append((futs[f], "fail"))
        now = c.utc_stamp()
        for s, r in results:
            if r == "ok": db().execute("UPDATE push_subs SET last_ok_at=?, fails=0 WHERE id=?", (now, s["id"]))
            elif r == "gone": db().execute("DELETE FROM push_subs WHERE id=?", (s["id"],))
            else: db().execute("UPDATE push_subs SET fails=fails+1 WHERE id=?", (s["id"],)); db().execute("DELETE FROM push_subs WHERE id=? AND fails>=?", (s["id"], MAX_FAILS))
        db().commit()
        return len(jobs)

    @app.after_request
    def push_after(resp):
        q = g.pop("_push_q", None)
        if q and resp.status_code < 400:
            try: flush(q)
            except Exception: app.logger.exception("push failed")   # a pop-up must never break the answer
        return resp

    c.push_now = queue
    app.extensions["push"] = {"queue": queue, "flush": flush, "keys": keys}

    # ---------- routes ----------
    @app.get("/api/push/key")
    @auth()
    def push_key():
        ok = available() and on()
        n = one("SELECT COUNT(*) AS n FROM push_subs WHERE user_id=?", (g.user["id"],))["n"]
        return jsonify(enabled=ok, public_key=keys()["public"] if ok else None, devices=n)

    @app.post("/api/push/subscribe")
    @auth()
    def push_sub():
        d = request.get_json(silent=True) or {}
        ep, ks = (d.get("endpoint") or "").strip(), d.get("keys") or {}
        if not ep.startswith("https://") or len(ep) > 1000: return err("This device's notification address is not valid")
        p, a = (ks.get("p256dh") or "").strip(), (ks.get("auth") or "").strip()
        if not p or not a or len(p) > 200 or len(a) > 100: return err("This device's notification keys are missing")
        dev = (d.get("device") or request.headers.get("User-Agent") or "")[:160]
        old = one("SELECT id,user_id FROM push_subs WHERE endpoint=?", (ep,))
        if old: db().execute("UPDATE push_subs SET user_id=?, p256dh=?, auth=?, device=?, fails=0 WHERE id=?", (g.user["id"], p, a, dev, old["id"]))
        else: db().execute("INSERT INTO push_subs(user_id,endpoint,p256dh,auth,device,created_at) VALUES(?,?,?,?,?,?)", (g.user["id"], ep, p, a, dev, c.utc_stamp()))
        c.audit("push_on", "user", g.user["id"], dev[:120])
        db().commit()
        return jsonify(ok=True)

    @app.post("/api/push/unsubscribe")
    @auth()
    def push_unsub():
        ep = ((request.get_json(silent=True) or {}).get("endpoint") or "").strip()
        n = db().execute("DELETE FROM push_subs WHERE endpoint=? AND user_id=?", (ep, g.user["id"])).rowcount
        if n: c.audit("push_off", "user", g.user["id"])
        db().commit()
        return jsonify(ok=True, removed=bool(n))

    @app.post("/api/push/test")
    @auth()
    def push_test():
        if not one("SELECT 1 AS x FROM push_subs WHERE user_id=?", (g.user["id"],)): return err("Notifications are not turned on on any of your devices", 409)
        if (request.get_json(silent=True) or {}).get("urgent"):
            queue([g.user["id"]], "URGENT · Test alert", "If you see this while Do Not Disturb is on, urgent alerts reach you.", "", "test-urgent", urgent=True)
        else:
            queue([g.user["id"]], "Notifications are on", "You will see messages, tasks and approvals here.", "", "test")
        return jsonify(ok=True)
