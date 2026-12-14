"""v0.8.78: Office -> Updates. What has changed in the portal, for the admins, newest first.

Where the words come from
  - Every version already ships a CHANGES-v0.8.NN.md file (CORRECTIONS-v0.8.33.md for the UI corrections). This module reads those
    files from the portal's own folder, so a new version shows up here by itself: nothing else has to be written or switched on.
  - The newest file is "the version running now". Sections an admin does not need (Server, For the next session, Checks run) are sent
    apart as technical details, folded away on the screen.
  - The files are turned into safe HTML here (headings, lists, bold, code, links; everything else escaped).

Telling the admins
  - The first time an admin with the Office area opens the portal after a new version goes live (the Office badge asks the server every
    few minutes), every admin with the Office area gets one notification, "Portal updated: v0.8.NN", in the bell and as a phone pop-up
    where they turned that on. Tapping it opens Office -> Updates at that version. It is sent once per version (dedupe key).
  - Each admin's newest version seen is kept (office_update_reads). Versions after it are marked "New", counted on the Updates tab and
    added to the Office badge, until the admin opens Updates. The first time, only the version running now counts as new.

Dates: when the version first ran on this portal (office_updates.first_seen_at). Versions from before v0.8.78 use the dates in DATES.

Routes (admins with the Office area; teachers and students are refused)
  GET  /api/office/updates              -> {current, seen_before, new, items: [{version, title, date, new}]}; marks everything as seen
  GET  /api/office/updates/<version>    -> {version, title, date, intro, sections: [{heading, html, technical}]}
"""
import datetime as dt, html, os, re

from flask import g, jsonify

ROOT = os.path.dirname(os.path.abspath(__file__))
FILE = re.compile(r"^(?:CHANGES|CORRECTIONS)-v(\d+)\.(\d+)\.(\d+)\.md$")
TECH = re.compile(r"^(server|for the next session|checks run|checks|tests|technical)\b", re.I)
NOTIFY_KIND = "portal_update"

# Versions written before Office -> Updates existed (v0.8.78): the day each was finished (Maldives time).
DATES = {
    "0.8.33": "2026-11-12", "0.8.34": "2026-11-12", "0.8.35": "2026-11-12", "0.8.36": "2026-11-12", "0.8.37": "2026-11-12", "0.8.38": "2026-11-12",
    "0.8.39": "2026-11-13", "0.8.40": "2026-11-13", "0.8.41": "2026-11-13", "0.8.42": "2026-11-13", "0.8.43": "2026-11-13", "0.8.44": "2026-11-13",
    "0.8.45": "2026-11-13", "0.8.46": "2026-11-13", "0.8.47": "2026-11-14", "0.8.48": "2026-11-14", "0.8.49": "2026-11-14", "0.8.50": "2026-11-14",
    "0.8.51": "2026-11-14", "0.8.52": "2026-11-14", "0.8.53": "2026-11-14", "0.8.54": "2026-11-14", "0.8.55": "2026-11-14", "0.8.56": "2026-11-16",
    "0.8.57": "2026-11-16", "0.8.58": "2026-11-17", "0.8.59": "2026-11-17", "0.8.60": "2026-11-17", "0.8.61": "2026-11-18", "0.8.62": "2026-11-18",
    "0.8.63": "2026-11-18", "0.8.64": "2026-11-23", "0.8.65": "2026-12-05", "0.8.66": "2026-12-10", "0.8.67": "2026-12-10", "0.8.68": "2026-12-10",
    "0.8.69": "2026-12-13", "0.8.70": "2026-12-13", "0.8.71": "2026-12-14", "0.8.72": "2026-12-14", "0.8.73": "2026-12-14", "0.8.74": "2026-12-14",
    "0.8.75": "2026-12-14", "0.8.76": "2026-12-14", "0.8.77": "2026-12-14",
}


# ---------------- reading the files ----------------
def vkey(v):
    try: return tuple(int(x) for x in str(v).split("."))
    except ValueError: return (0,)


_CACHE = {}


def load(root=ROOT):
    """All versions, newest first: [{version, title, file}]. Read once per folder (the files only change with a new deployment)."""
    if root in _CACHE: return _CACHE[root]
    out = {}
    for name in os.listdir(root):
        m = FILE.match(name)
        if not m: continue
        v = ".".join(m.groups())
        with open(os.path.join(root, name), encoding="utf-8") as f:
            first = f.readline().strip()
        title = re.sub(r"^#\s*", "", first)
        title = re.sub(r"^v?\d+\.\d+\.\d+\s*[:\-–]\s*", "", title).strip() or ("Version " + v)
        if v not in out or name.startswith("CHANGES"): out[v] = {"version": v, "title": title, "file": name}
    items = sorted(out.values(), key=lambda x: vkey(x["version"]), reverse=True)
    _CACHE[root] = items
    return items


def inline(s):
    """One line of markdown -> safe HTML: `code`, **bold**, [text](https://link). Everything else is escaped."""
    parts = s.split("`")
    if len(parts) % 2 == 0: parts = parts[:-2] + ["`".join(parts[-2:])]   # an unpaired ` stays as it is
    out = []
    for i, p in enumerate(parts):
        if i % 2:
            out.append("<code>" + html.escape(p) + "</code>"); continue
        e = html.escape(p, quote=False)
        e = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", e)
        e = re.sub(r"\[([^\]]+)\]\((https?://[^)\s\"]+)\)", r'<a href="\2" target="_blank" rel="noopener noreferrer">\1</a>', e)
        out.append(e)
    return "".join(out)


ITEM = re.compile(r"^( *)([-*+]|\d+[.)]) +(.*)$")
HEAD = re.compile(r"^(#{1,6}) +(.*)$")


def md_html(text):
    """The markdown used in the CHANGES files -> HTML: paragraphs, headings, nested lists (with wrapped and extra lines), ``` blocks."""
    out, stack, buf = [], [], []       # stack: [indent, "ul"|"ol"] of open lists (each with an open <li>); buf: lines of the current text
    state = {"para": False, "blank": False}

    def flush():
        if not buf: return
        txt = inline(" ".join(x.strip() for x in buf))
        out.append(f"<p>{txt}</p>" if state["para"] else txt)
        buf.clear()

    def close(to=-1):
        while stack and stack[-1][0] > to:
            out.append(f"</li></{stack.pop()[1]}>")

    lines = text.replace("\r\n", "\n").split("\n")
    i = 0
    while i < len(lines):
        line = lines[i].rstrip(); i += 1
        if line.strip().startswith("```"):
            flush(); code = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i]); i += 1
            i += 1
            out.append("<pre><code>" + html.escape("\n".join(code)) + "</code></pre>")
            state["blank"] = False; continue
        if not line.strip():
            flush(); state["blank"] = True; continue
        h = HEAD.match(line)
        if h:
            flush(); close()
            out.append(f"<h{min(6, len(h.group(1)) + 2)}>{inline(h.group(2))}</h{min(6, len(h.group(1)) + 2)}>")
            state["blank"] = False; continue
        m = ITEM.match(line)
        if m:
            flush()
            ind, tag = len(m.group(1)), ("ul" if m.group(2) in "-*+" else "ol")
            if stack and ind > stack[-1][0]:
                out.append(f"<{tag}><li>"); stack.append([ind, tag])
            else:
                close(ind)
                if stack and stack[-1][0] == ind and stack[-1][1] == tag:
                    out.append("</li><li>")
                else:
                    if stack and stack[-1][0] == ind: out.append(f"</li></{stack.pop()[1]}>")
                    out.append(f"<{tag}><li>"); stack.append([ind, tag])
            buf.append(m.group(3)); state.update(para=False, blank=False); continue
        ind = len(line) - len(line.lstrip(" "))
        if stack and not state["blank"]:
            buf.append(line); continue                                  # a wrapped line of the same item or paragraph
        if stack and ind > 0:
            close(ind - 1)                                              # a new paragraph inside the item it is indented under
            state["para"] = True
            buf.append(line); state["blank"] = False; continue
        if state["blank"] or not buf:
            flush(); close(); state["para"] = True
        buf.append(line); state["blank"] = False
    flush(); close()
    return "".join(out)


def parse(path):
    """One CHANGES file -> {intro, sections: [{heading, html, technical}]}. The first line (the title) is left out."""
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")
    if lines and lines[0].startswith("# "): lines = lines[1:]
    intro, sections, cur = [], [], None
    for ln in lines:
        if ln.startswith("## "):
            cur = {"heading": ln[3:].strip(), "lines": []}; sections.append(cur); continue
        (cur["lines"] if cur else intro).append(ln)
    return {"intro": md_html("\n".join(intro)),
            "sections": [{"heading": s["heading"], "heading_html": inline(s["heading"]), "html": md_html("\n".join(s["lines"])),
                          "technical": bool(TECH.match(s["heading"]))} for s in sections]}


# ---------------- routes ----------------
def register(app, c, root=None):
    """root: the folder holding the CHANGES files (tests set app.config["UPDATES_DIR"] instead)."""
    db, one, rows, err = c.db, c.one, c.rows, c.err
    ADM = c.auth("admin", perm="office")
    folder = root or app.config.get("UPDATES_DIR") or ROOT
    told = {}                                                           # version -> True once this process knows the admins were told

    def items(): return load(folder)

    def current(): return (items() or [None])[0]

    def first_seen():
        return {r["version"]: r["first_seen_at"] for r in rows("SELECT version, first_seen_at FROM office_updates")}

    def date_of(v, seen):
        return DATES.get(v) or (seen.get(v) or "")[:10] or None

    def seen_by(uid):
        r = one("SELECT seen_version FROM office_update_reads WHERE user_id=?", (uid,))
        return r["seen_version"] if r else None

    def new_count(uid):
        cur = current()
        if not cur: return 0
        seen = seen_by(uid)
        if seen is None: return 1                                       # first time: only the version running now is new
        return sum(1 for x in items() if vkey(x["version"]) > vkey(seen))

    def announce():
        """Once per version: note when it first ran here and tell every admin with the Office area. Safe to call on every summary."""
        cur = current()
        if not cur or told.get(cur["version"]): return
        v, stamp = cur["version"], c.utc_stamp()
        r = one("SELECT notified_at FROM office_updates WHERE version=?", (v,))
        if r and r["notified_at"]:
            told[v] = True; return
        for x in items():                                               # every version that arrived with this deployment gets today's date
            if x["version"] not in DATES:
                db().execute("INSERT INTO office_updates(version, first_seen_at) VALUES(?,?) ON CONFLICT(version) DO NOTHING", (x["version"], stamp))
        admins = c.notify_admins_with("office")
        if admins:
            c.notify(admins, NOTIFY_KIND, f"Portal updated: v{v}", cur["title"] + ". See what changed in Office → Updates.", f"office:u{v}",
                     f"portal-update:{v}")
        db().execute("UPDATE office_updates SET notified_at=? WHERE version=? AND notified_at IS NULL", (stamp, v))
        db().commit()
        told[v] = True

    def summary(uid):
        """For /api/office/summary (admins): tells the admins about a new version, then returns how many versions are new to this admin."""
        try:
            announce()
        except Exception:                                               # the Office must open even if this goes wrong
            db().rollback()
        return new_count(uid)

    c.office_updates_summary = summary

    @app.get("/api/office/updates")
    @ADM
    def up_list():
        uid, its = g.user["id"], items()
        cur = current()
        before = seen_by(uid)
        seen = first_seen()
        out = []
        for x in its:
            new = (vkey(x["version"]) > vkey(before)) if before else (cur is not None and x["version"] == cur["version"])
            out.append({"version": x["version"], "title": x["title"], "date": date_of(x["version"], seen), "new": new})
        if cur and (before is None or vkey(cur["version"]) > vkey(before)):
            db().execute("INSERT INTO office_update_reads(user_id, seen_version, seen_at) VALUES(?,?,?) "
                         "ON CONFLICT(user_id) DO UPDATE SET seen_version=excluded.seen_version, seen_at=excluded.seen_at",
                         (uid, cur["version"], c.utc_stamp()))
            db().commit()
        return jsonify(current=cur["version"] if cur else None, seen_before=before, new=sum(1 for x in out if x["new"]), items=out)

    @app.get("/api/office/updates/<version>")
    @ADM
    def up_one(version):
        x = next((i for i in items() if i["version"] == version), None)
        if not x: return err("No such version", 404)
        p = parse(os.path.join(folder, x["file"]))
        return jsonify(version=x["version"], title=x["title"], date=date_of(x["version"], first_seen()), **p)
