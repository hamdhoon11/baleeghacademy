/* v0.8.87: Meeting room (meetings.py).
   - views.meeting_room: the tab: meetings now, coming up and past; setting one up; who came.
   - MR: the room itself. It sits in #ftroom (like the final test rooms), outside #root, so a redraw of the portal never cuts the call.
   - mrDirect and mrLive: the two ways to connect, with the same few functions, so the room does not care which one is used:
       sync(people, show)     who is in the room, and whose cameras are on the screen
       set(kind, track)       send a track (or null to stop). kinds: mic, cam, screen, sys (the sound of a shared screen)
       track(id, kind)        what arrives from a person; null when nothing does
       talking(), bad(id), busy(), close()
   The list of people and who is presenting always come from the portal. A track from anyone else is never played. Nothing is recorded. */
const MR_AUD = {everyone: "Everyone in the portal", staff: "Staff (admins, teachers, invigilators)", students: "All students", batch: "One batch"};
const mrFor = x => x.audience === "batch" ? `${t("Batch")} ${x.batch_code}` : t(MR_AUD[x.audience]);
const mrInit = n => String(n || "?").trim().split(/\s+/).slice(0, 2).map(w => w[0]).join("").toUpperCase();

// ---------- the tab ----------
views.meeting_room = async () => {
  const r = await api("/meetings"), hi = S.mrHi, on = r.meetings.filter(x => x.phase !== "over"), past = r.meetings.filter(x => x.phase === "over");
  on.sort((a, b) => (b.id === hi) - (a.id === hi) || (b.phase === "open") - (a.phase === "open") || a.starts_at - b.starts_at);
  const next = on.filter(x => x.phase === "early").map(x => x.opens_at - r.now).sort((a, b) => a - b)[0];
  if (next != null && next < 7200) mount(() => { clearTimeout(S.mrTimer); S.mrTimer = setTimeout(() => { if (S.view === "meeting_room" && !$("#ftroom") && S.token && !S.mrEdit && !document.querySelector("details[open] #mrf")) render(); }, Math.max(1, next) * 1000 + 1500); });
  const o = r.can_add ? await api("/meetings/options") : null;
  const edit = S.mrEdit && o ? await api("/meetings/" + S.mrEdit).catch(() => null) : null, who = S.mrWho ? await api("/meetings/" + S.mrWho).catch(() => null) : null;
  if (edit) mount(() => mrWire(o, edit));
  const item = x => `<div class="panel${x.phase === "open" ? " next" : ""}"><b dir="auto">${esc(x.title)}</b> ${x.phase === "open" ? tag(x.inside ? t("On now: {n} inside").replace("{n}", x.inside) : t("Open"), "ok") : x.phase === "over" ? tag(t("Over")) : tag(t("Coming up"))}${x.host ? " " + tag(t("You are a host"), "warn") : ""}<br>
    <span class="hint"><bdi dir="ltr">${esc(ftDays(x.starts_at))}–${esc(ftHm(x.ends_at))}</bdi> · ${esc(mrFor(x))}${x.made_by ? ` · ${esc(x.made_by)}` : ""}</span>${x.note ? `<p class="pre" dir="auto">${esc(x.note)}</p>` : ""}
    ${x.phase === "early" && !x.host ? `<p class="msg ok m0">${esc(t("You can join from {t}.").replace("{t}", ftHm(x.opens_at)))}</p>` : ""}
    <div class="rowflex mt1">${x.phase === "over" || (x.phase === "early" && !x.host) ? "" : `<button class="btn alt big" data-do="mrJoin" data-id="${x.id}">${t("Join the meeting")}</button>`}${x.host && (x.phase === "over" || x.inside) ? `<button class="btn sm" data-do="mrWho" data-id="${x.id}">${t(S.mrWho === x.id ? "Close" : "Who came")}</button>` : ""}${x.manage && x.phase !== "over" ? `<button class="btn sm" data-do="mrEdit" data-id="${x.id}">${t(S.mrEdit === x.id ? "Close" : "Change")}</button>` : ""}${x.manage && !x.inside ? `<button class="btn sm danger" data-do="mrDel" data-id="${x.id}" data-title="${esc(x.title)}">${t("delete")}</button>` : ""}</div>
    ${who && who.id === x.id ? mrCame(who) : ""}${edit && edit.id === x.id ? form("mrfe", mrFields(o, edit), "save") : ""}</div>`;
  return `<h1>${t("meeting_room")}</h1><p class="hint">${t("Meetings and orientations: talk, show your camera, write and present. Nothing is recorded.")}</p>`
    + (S.user.role === "admin" && !r.big ? `<p class="msg warn">${esc(t("Meetings can hold up to {n} people now. For a whole class, connect the video service (LiveKit). The steps are in Office, Updates, v0.8.87.").replace("{n}", r.direct_max))}</p>` : "")
    + (o ? mrNew(o) : "") + (on.map(item).join("") || `<div class="panel"><p>${t("No meetings now. When there is one for you, it appears here and you get a notification.")}</p></div>`)
    + (past.length ? `<h2>${t("Past meetings")}</h2>${past.slice(0, 30).map(item).join("")}` : "");
};
const mrCame = w => { const m = s => Math.max(1, Math.round(s / 60)); return `<h2 class="mt1">${t("Who came")} (${w.came.length})</h2>${w.came.map(p => `<div class="cl"><span><b dir="auto">${esc(p.full_name)}</b> <span class="hint">${esc(t(p.role))}</span></span><span class="hint">${esc(t("came at"))} <bdi dir="ltr">${esc(fmtTime(p.first_at).slice(11))}</bdi> · ${m(p.seconds)} ${esc(t("minutes"))}${p.status === "removed" ? " · " + esc(t("removed")) : ""}</span></div>`).join("") || `<p>${t("Nobody.")}</p>`}`
  + (w.missing.length ? `<h2 class="mt1">${t("Did not come")} (${w.missing.length})</h2><p dir="auto">${w.missing.map(p => esc(p.full_name)).join(", ")}</p>` : ""); };
function mrFields(o, x) {
  const e = x ? "e" : "", ba = o.batches.map(b => [b.id, `${b.course_name} · ${b.code}`]); if (x && x.batch_id && !ba.some(b => b[0] === x.batch_id)) ba.unshift([x.batch_id, x.batch_code]);
  return `<label class="full">${t("Title")}<input id="mr${e}_title" maxlength="160" required value="${esc(x ? x.title : "")}" placeholder="${esc(t("Orientation, Dhivehi Level 1"))}"></label>`
    + sel(`mr${e}_aud`, "Who is it for", o.audiences.concat(x && !o.audiences.includes(x.audience) ? [x.audience] : []).map(a => [a, t(MR_AUD[a])]), x ? x.audience : o.audiences[0]) + `<div id="mr${e}_bw">${sel(`mr${e}_batch`, "batch", [["", "—"], ...ba], x ? x.batch_id : "")}</div>`
    + (x ? "" : sel("mr_when", "When", [["now", t("Now")], ["later", t("At a date and time")]], "later"))
    + `<label data-later>${t("Date")}<input id="mr${e}_date" type="date" value="${esc(x ? x.date : "")}"></label><label data-later>${t("Start time (Maldives)")}<input id="mr${e}_time" type="time" value="${esc(x ? x.time : "")}"></label>`
    + `<label>${t("Length (minutes)")}<input id="mr${e}_dur" type="number" inputmode="numeric" min="5" max="480" value="${x ? x.duration_min : 60}" required></label>`
    + sel(`mr${e}_present`, "Who can present", [["hosts", t("Hosts only")], ["everyone", t("Everyone")]], x ? x.present : "hosts")
    + `<label class="full">${t("What it is about (optional)")}<textarea id="mr${e}_note" rows="2" maxlength="2000" dir="auto">${esc((x && x.note) || "")}</textarea></label>`
    + `<fieldset class="full days"><legend>${t("Other hosts (they can present, mute and remove people)")}</legend>${o.staff.map(p => `<label><input type="checkbox" name="mr${e}_host" value="${p.id}"${x && x.host_ids.includes(p.id) ? " checked" : ""}> <span dir="auto">${esc(p.full_name)}</span></label>`).join("") || `<span class="hint">—</span>`}</fieldset>`;
}
function mrNew(o) { mount(() => mrWire(o, null)); return addPanel("meeting_room", "Set up a meeting", form("mrf", mrFields(o, null), "Set up the meeting")); }
function mrWire(o, x) {
  const f = $(x ? "#mrfe" : "#mrf"), e = x ? "e" : ""; if (!f) return;
  const show = () => { $(`#mr${e}_bw`).hidden = val(`mr${e}_aud`) !== "batch"; const now = !x && val("mr_when") === "now"; f.querySelectorAll("[data-later]").forEach(l => { l.hidden = now; l.querySelector("input").required = !now; }); };
  f.addEventListener("change", show); show();
  f.onsubmit = async ev => { ev.preventDefault(); const s = f.querySelector("button.btn.alt"); busy(s, true);
    const now = !x && val("mr_when") === "now";
    const b = {title: val(`mr${e}_title`), audience: val(`mr${e}_aud`), batch_id: +val(`mr${e}_batch`) || null, duration_min: val(`mr${e}_dur`), present: val(`mr${e}_present`), note: val(`mr${e}_note`), host_ids: [...f.querySelectorAll(`input[name=mr${e}_host]:checked`)].map(i => +i.value), ...(now ? {now: true} : {date: val(`mr${e}_date`), time: val(`mr${e}_time`)})};
    try { const r = await api("/meetings" + (x ? "/" + x.id : ""), x ? "PATCH" : "POST", b); S.mrEdit = null; S.openAdd = null; flash(t(x ? "saved" : "The meeting is set up and everyone it is for has been told."), true); await render(); if (now) await MR.join(r.id); }
    catch (z) { busy(s, false); if (f.isConnected) showErr(f, z.message); else { flash(z.message); render(); } } };
}
DO.mrJoin = async d => { await MR.join(+d.id); return false; };
DO.mrWho = d => { S.mrWho = S.mrWho === +d.id ? null : +d.id; };
DO.mrEdit = d => { S.mrEdit = S.mrEdit === +d.id ? null : +d.id; };
DO.mrDel = async d => { if (!await ui.confirm(t("Delete this meeting with its messages and attendance? If it has not started, everyone it is for is told that it is cancelled."), {danger: true, details: [d.title]})) return false; await api("/meetings/" + d.id, "DELETE"); flash(t("deleted"), true); };

// ---------- connecting 1: straight to each other. Every pair of pages has one connection with four fixed lines, so turning something on or off never needs a new one ----------
const MR_KINDS = ["mic", "cam", "screen", "sys"];
function mrDirect(o) {   // o: {me, ice, send(to, client, kind, data), changed()}
  const out = {}, peers = new Map(), fails = new Map(), MAX = {cam: 220000, screen: 1200000};
  let shut = false;
  // all network addresses in one note: the notes travel by polling, so sending them one by one would be slow
  const gathered = pc => new Promise(res => { if (pc.iceGatheringState === "complete") return res(); const x = setTimeout(res, 2500); pc.addEventListener("icegatheringstatechange", () => { if (pc.iceGatheringState === "complete") { clearTimeout(x); res(); } }); });
  const drop = id => { const p = peers.get(id); if (p) { peers.delete(id); p.pc.close(); } };
  const tune = p => ["cam", "screen"].forEach(k => { try { const s = p.tx[MR_KINDS.indexOf(k)].sender, q = s.getParameters(); if (q.encodings && q.encodings[0]) { q.encodings[0].maxBitrate = MAX[k]; s.setParameters(q).catch(() => {}); } } catch (_) {} });
  function make(id, client, n) {
    drop(id);
    const pc = new RTCPeerConnection({iceServers: o.ice}), p = {id, client, pc, n, tx: [], ok: false, at: Date.now(), downAt: 0}; peers.set(id, p);
    pc.onconnectionstatechange = () => { if (peers.get(id) !== p) return; const s = pc.connectionState;
      if (s === "connected") { p.ok = true; p.downAt = 0; fails.delete(id); tune(p); } else if (s === "disconnected" || s === "failed") { p.downAt = p.downAt || Date.now(); if (s === "failed") p.ok = false; }
      o.changed(); };
    return p;
  }
  const load = p => Promise.all(p.tx.map((x, i) => x.sender.replaceTrack(out[MR_KINDS[i]] || null)));
  const live = p => !shut && peers.get(p.id) === p;
  async function offer(id, client) {
    const p = make(id, client, Math.random().toString(36).slice(2));
    MR_KINDS.forEach(k => p.pc.addTransceiver(k === "cam" || k === "screen" ? "video" : "audio", {direction: "sendrecv"})); p.tx = p.pc.getTransceivers();
    await load(p); await p.pc.setLocalDescription(await p.pc.createOffer()); await gathered(p.pc);
    if (live(p)) await o.send(id, client, "offer", JSON.stringify({n: p.n, sdp: p.pc.localDescription.sdp}));
  }
  return {
    async signal(s) {
      const d = JSON.parse(s.data), p0 = peers.get(s.from);
      if (s.kind === "answer") { if (p0 && p0.n === d.n && p0.client === s.client && p0.pc.signalingState === "have-local-offer") await p0.pc.setRemoteDescription({type: "answer", sdp: d.sdp}); return; }
      if (o.me < s.from) return;   // the page with the lower number always offers
      const p = make(s.from, s.client, d.n);
      await p.pc.setRemoteDescription({type: "offer", sdp: d.sdp});
      p.tx = p.pc.getTransceivers(); p.tx.forEach(x => { x.direction = "sendrecv"; });
      await load(p); await p.pc.setLocalDescription(await p.pc.createAnswer()); await gathered(p.pc);
      if (live(p)) await o.send(s.from, s.client, "answer", JSON.stringify({n: d.n, sdp: p.pc.localDescription.sdp}));
    },
    sync(people) {
      const now = Date.now(), here = new Map(people.filter(x => x.id !== o.me).map(x => [x.id, x]));
      [...peers.keys()].forEach(id => { if (!here.has(id)) { drop(id); fails.delete(id); } });
      here.forEach((x, id) => {
        const p = peers.get(id), same = p && p.client === x.client;
        if (p && !same) fails.delete(id);
        const f = fails.get(id) || 0, stuck = same && (p.downAt ? now - p.downAt > 6000 : !p.ok && now - p.at > (f > 3 ? 30000 : 12000));
        if (same && !stuck) return;
        if (stuck) fails.set(id, f + 1);
        if (o.me < id) offer(id, x.client).catch(() => {}); else if (stuck) p.at = now;   // the other page offers again
      });
    },
    async set(kind, track) { out[kind] = track; const i = MR_KINDS.indexOf(kind); await Promise.all([...peers.values()].map(p => p.tx[i] && p.tx[i].sender.replaceTrack(track || null).then(() => tune(p)).catch(() => {}))); },
    track(id, kind) { const p = peers.get(id), x = p && p.ok && p.tx[MR_KINDS.indexOf(kind)]; return x ? x.receiver.track : null; },
    talking() { const s = new Set(); peers.forEach((p, id) => { try { const l = p.ok && p.tx[0].receiver.getSynchronizationSources()[0]; if (l && l.audioLevel > .02) s.add(id); } catch (_) {} }); return s; },
    bad: id => (fails.get(id) || 0) > 1, wait: id => !(peers.get(id) || {}).ok, busy: () => [...peers.values()].some(p => !p.ok && Date.now() - p.at < 15000),
    close() { shut = true; [...peers.keys()].forEach(drop); },
  };
}

// ---------- connecting 2: through a LiveKit server (big meetings) ----------
let mrLib = null;
const mrLiveLib = () => mrLib = mrLib || new Promise((ok, no) => { if (window.LivekitClient) return ok(window.LivekitClient); const s = document.createElement("script"); s.src = "/vendor/livekit-client.js"; s.onload = () => ok(window.LivekitClient); s.onerror = () => { mrLib = null; s.remove(); no(new Error(t("The meeting could not be opened. Check your connection and try again."))); }; document.head.appendChild(s); });
async function mrLive(o) {   // o: {url, token, changed(), lost()}
  const LK = await mrLiveLib(), room = new LK.Room({adaptiveStream: false, dynacast: true}), E = LK.RoomEvent, out = {}, wants = new WeakMap();
  const SRC = {mic: LK.Track.Source.Microphone, cam: LK.Track.Source.Camera, screen: LK.Track.Source.ScreenShare, sys: LK.Track.Source.ScreenShareAudio};
  const OPT = {mic: {}, cam: {simulcast: true, videoEncoding: {maxBitrate: 350000, maxFramerate: 15}, videoSimulcastLayers: [LK.VideoPresets.h180]}, screen: {simulcast: false, screenShareEncoding: {maxBitrate: 1500000, maxFramerate: 12}}, sys: {dtx: false}};
  let last = [[], new Set(), null], shut = false, up = false, queue = Promise.resolve();
  const person = id => { const x = last[0].find(p => p.id === id); return x && room.remoteParticipants.get(`${id}-${x.client}`); };
  function want() {
    const [people, show, presenter] = last, ok = new Map(people.map(p => [`${p.id}-${p.client}`, p.id]));
    room.remoteParticipants.forEach(p => p.trackPublications.forEach(pub => {
      const id = ok.get(p.identity), w = id != null && (pub.source === SRC.mic || (pub.source === SRC.cam ? show.has(id) : id === presenter));
      if (wants.get(pub) !== w) { wants.set(pub, w); pub.setSubscribed(w); }
    }));
  }
  [E.ParticipantConnected, E.TrackPublished, E.Reconnected].forEach(e => room.on(e, () => { want(); o.changed(); }));
  [E.TrackSubscribed, E.TrackUnsubscribed, E.TrackUnpublished, E.ParticipantDisconnected].forEach(e => room.on(e, () => o.changed()));
  room.on(E.Disconnected, () => { if (up && !shut) o.lost(); });
  try { await room.connect(o.url, o.token, {autoSubscribe: false}); up = true; }
  catch (x) { shut = true; room.disconnect(); throw new Error(t("The video service did not answer. Try again. If it stays like this, tell an admin: the LiveKit settings may be wrong or its free time for this month may be used up.")); }
  return {
    signal() {}, sync(people, show, presenter) { last = [people, show, presenter]; want(); },
    set(kind, track) {   // one after the other: LiveKit must finish taking a track away before the next one goes up
      const run = async () => { if (shut || out[kind] === track) return; const old = out[kind]; out[kind] = null; if (old) await room.localParticipant.unpublishTrack(old, false); if (track) { await room.localParticipant.publishTrack(track, {source: SRC[kind], ...OPT[kind]}); out[kind] = track; } };
      return queue = queue.catch(() => {}).then(run);
    },
    track(id, kind) { const p = person(id), pub = p && p.getTrackPublication(SRC[kind]); return pub && pub.track ? pub.track.mediaStreamTrack : null; },
    talking: () => new Set(last[0].filter(x => (person(x.id) || {}).isSpeaking).map(x => x.id)),
    bad: () => false, wait: id => !person(id), busy: () => false,
    close() { shut = true; room.disconnect(); },
  };
}

// ---------- the room ----------
const MR = (() => {
  let R = null;
  const q = s => R && R.el.querySelector(s);
  const rid = () => [...crypto.getRandomValues(new Uint8Array(12))].map(b => b.toString(16).padStart(2, "0")).join("");
  const phone = () => matchMedia("(max-width:820px)").matches;
  function shell(cls, label, html) {
    shutdown();
    const el = document.createElement("div"); el.id = "ftroom"; el.className = cls; el.setAttribute("role", "region"); el.setAttribute("aria-label", label); el.innerHTML = html;
    document.body.appendChild(el); document.body.classList.add("ft-on"); $("#root").inert = true;
    R = {el, on: {}, stop: [], live: true, after: 0, people: [], tiles: new Map(), sounds: new Map(), out: {}, wantHand: null};
    el.addEventListener("click", async e => { const b = e.target.closest("[data-mr]"); if (!b || !R || !R.on[b.dataset.mr]) return; const r = R; busy(b, true); try { await r.on[b.dataset.mr](b.dataset, b); } catch (x) { if (R === r) say(x.message, "err"); } if (b.isConnected) busy(b, false); });
    return R;
  }
  function shutdown() {
    if (!R) return; const r = R; R = null; r.live = false;
    r.stop.forEach(f => { try { f(); } catch (_) {} });
    if (r.eng) r.eng.close(); Object.values(r.out).forEach(x => x && x.stop());
    r.el.remove(); document.body.classList.remove("ft-on"); $("#root").inert = false;
  }
  const say = (m, cls = "warn", ms = 7000) => { const s = q(".ft-say"); if (!s) return; s.className = "ft-say msg " + cls; s.textContent = m; s.hidden = false; clearTimeout(R.sayT); if (ms) R.sayT = setTimeout(() => { s.hidden = true; }, ms); };
  const back = () => { shutdown(); if (S.token) render(); };
  function card(title, words, cls, again) {
    const r = shell("ft-check", title, `<div class="ft-card center"><h1 dir="auto">${esc(title)}</h1><p class="msg ${cls}">${esc(words)}</p><div class="ft-say msg" hidden></div><div class="rowflex">${again ? `<button class="btn alt big" data-mr="again">${t("Join again")}</button>` : ""}<button class="btn big" data-mr="x">${t("Close")}</button></div></div>`);
    r.on = {x: back, again: () => join(again)};
  }

  async function join(id) {
    if (typeof RTCPeerConnection !== "function") throw new Error(t("This browser cannot join meetings. Open the portal in Chrome, Edge or Safari."));
    const client = rid(), e = await api(`/meetings/${id}/enter`, "POST", {client});
    room(id, client, e);
    const r = R, changed = () => { if (r.live) { draw(); if (r.eng && r.eng.busy()) r.poke(); } };
    try {
      const eng = e.mode === "livekit" ? await mrLive({url: e.url, token: e.token, changed, lost: () => { if (r.live) { gone(r); card(t("The connection was lost"), t("Check your internet and join again."), "err", id); } }})
        : mrDirect({me: e.id, ice: e.ice, changed, send: (to, to_client, kind, data) => api(`/meetings/${id}/signal`, "POST", {client, to, to_client, kind, data})});
      if (!r.live) return eng.close();
      r.eng = eng; r.poke();
      for (const k of MR_KINDS) if (r.out[k]) await eng.set(k, r.out[k]);   // turned on while still connecting
    } catch (x) { if (r.live) { gone(r); card(t("The meeting could not be opened"), x.message, "err", id); } }
  }
  const gone = r => { api(`/meetings/${r.id}/leave`, "POST", {client: r.client}).catch(() => {}); };

  function room(id, client, e) {
    const b = (k, ic, label, extra = "") => `<button class="btn sm ${extra}" data-mr="${k}"><span aria-hidden="true">${ic}</span> <span class="lb">${esc(t(label))}</span></button>`;
    const r = Object.assign(shell("mr", t("meeting_room"), `<header class="ft-top"><div class="ft-ti"><b dir="auto" class="mr-title"></b><small class="mr-info" role="status">${t("Connecting…")}</small></div></header>
      <div class="ft-say msg" role="alert" hidden></div>
      <div class="mr-main"><div class="mr-area"><div class="mr-stage" hidden></div><div class="mr-grid"></div></div>
        <aside class="ft-chat" data-side="chat" hidden aria-label="${esc(t("Messages"))}"><div class="ft-ch"><h2>${t("Messages")}</h2><button class="btn sm" data-mr="side" data-k="chat">${t("Close")}</button></div><ul class="ft-msgs" aria-live="polite"></ul><form class="ft-cf"><label class="sr-only" for="mr_msg">${t("Message")}</label><input id="mr_msg" maxlength="1000" autocomplete="off" dir="auto" placeholder="${esc(t("Write a message"))}"><button class="btn">${t("Send")}</button></form></aside>
        <aside class="ft-chat" data-side="people" hidden aria-label="${esc(t("People"))}"><div class="ft-ch"><h2>${t("People")} <span class="mr-n"></span></h2><button class="btn sm" data-mr="side" data-k="people">${t("Close")}</button></div><div class="mr-host rowflex" hidden><button class="btn sm" data-mr="muteAll">${t("Mute everyone")}</button><button class="btn sm" data-mr="rule"></button></div><ul class="mr-ppl"></ul></aside>
        <div class="mr-menu" hidden></div></div><div class="mr-sounds" hidden></div>
      <footer class="ft-bot">${b("mic", "🎤", "Mic", "mr-dev")}${b("cam", "📷", "Camera", "mr-dev")}${b("present", "🖥️", "Present")}${b("hand", "✋", "Hand")}<button class="btn sm" data-mr="side" data-k="people"><span aria-hidden="true">👥</span> <span class="lb">${t("People")}</span></button><button class="btn sm" data-mr="side" data-k="chat"><span aria-hidden="true">💬</span> <span class="lb">${t("Messages")}</span> <span class="bdg ft-un" hidden></span></button>${e.host ? b("end", "⏹", "End for all", "danger") : ""}${b("leave", "🚪", "Leave", "danger")}</footer>`), {id, client, me: e.id, mode: e.mode, unread: 0});
    const base = "/meetings/" + id, post = (p, d) => api(base + p, "POST", {client, ...d});
    ["mic", "cam", "hand"].forEach(k => q(`[data-mr=${k}]`).setAttribute("aria-pressed", "false"));

    // ---- microphone and camera
    async function media(kind) {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) throw new Error(t("This browser cannot use the camera or microphone. Open the portal in Chrome or Safari."));
      try { return (await navigator.mediaDevices.getUserMedia(kind === "mic" ? {audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true}} : {video: {width: {ideal: 640}, height: {ideal: 480}, frameRate: {ideal: 15, max: 20}, facingMode: "user"}})).getTracks()[0]; }
      catch (x) { const mic = kind === "mic"; throw new Error(t(x.name === "NotAllowedError" ? (mic ? "The microphone is blocked. Allow it for this site in the browser's settings, then press Mic again." : "The camera is blocked. Allow it for this site in the browser's settings, then press Camera again.") : mic ? "No working microphone was found. Close other apps that use it and try again." : "No working camera was found. Close other apps that use it and try again.")); }
    }
    async function put(kind, track) {   // keep it, send it, and notice when the device goes away
      const old = r.out[kind]; r.out[kind] = track || null; if (old && old !== track) { old.onended = null; old.stop(); }
      if (track && (kind === "mic" || kind === "cam")) track.onended = () => { if (r.live && r.out[kind] === track) { put(kind, null); r.poke(); } };
      draw(); if (r.eng) await r.eng.set(kind, track || null);
    }
    const micOn = () => !!(r.out.mic && r.out.mic.enabled);
    r.on.mic = async () => {
      if (r.out.mic) r.out.mic.enabled = !r.out.mic.enabled;   // kept while off, so the first word is not cut when it goes on again
      else { const x = await media("mic"); if (!r.live) return x.stop(); await put("mic", x); }
      draw(); r.poke();
    };
    r.on.cam = async () => { if (r.out.cam) await put("cam", null); else { const x = await media("cam"); if (!r.live) return x.stop(); await put("cam", x); } r.poke(); };

    // ---- presenting
    const menu = (on = false) => { q(".mr-menu").hidden = !on; };
    r.on.present = () => {
      if (r.show) return stopShow();
      if (!r.st || !r.st.host && r.st.present !== "everyone") { say(t("Only hosts can present in this meeting. Raise your hand to ask.")); return; }
      if (!q(".mr-menu").hidden) return menu();
      const can = navigator.mediaDevices && navigator.mediaDevices.getDisplayMedia && !/Android|iPhone|iPad/i.test(navigator.userAgent);
      q(".mr-menu").innerHTML = `<b>${t("What do you want to present?")}</b>${can ? `<button class="btn" data-mr="screen">🖥️ ${t("My screen, a window or a tab")}</button>` : ""}<label class="btn">📄 ${t("Slides or pictures (PDF, JPG, PNG)")}<input type="file" accept=".pdf,image/*" multiple class="sr-only"></label><span class="hint">${esc(t(can ? "PowerPoint: save it as PDF and choose it here, or open it and share your screen." : "PowerPoint: save it as PDF first. Sharing the whole screen works on a computer."))}</span><button class="btn sm" data-mr="menu">${t("Cancel")}</button>`;
      q(".mr-menu input").onchange = async ev => { const f = [...ev.target.files]; menu(); if (f.length) try { await slides(f); } catch (x) { if (r.live) say(x.message, "err"); } };
      menu(true);
    };
    r.on.menu = () => menu();
    async function begin(show, video, sound) {   // the portal must agree first: one person presents at a time
      if (r.show) { r.show.end(); r.show = null; }
      try { await post("/present", {on: true}); } catch (x) { show.end(); video.stop(); if (sound) sound.stop(); throw x; }
      if (!r.live) { show.end(); video.stop(); if (sound) sound.stop(); return; }
      r.show = show; show.at = Date.now(); r.stageKey = null; await put("screen", video); await put("sys", sound || null); r.poke();
    }
    async function stopShow(told) { const s = r.show; if (!s) return; r.show = null; r.stageKey = null; s.end(); await put("screen", null); await put("sys", null); if (!told) await post("/present", {on: false}).catch(() => {}); r.poke(); }
    r.on.screen = async () => {
      menu(); let s;
      try { s = await navigator.mediaDevices.getDisplayMedia({video: {frameRate: {ideal: 10, max: 15}, width: {max: 1920}, height: {max: 1080}}, audio: true}); }
      catch (x) { if (x.name === "NotAllowedError") return; throw new Error(t("The screen could not be shared. Try a window or a tab instead.")); }
      const v = s.getVideoTracks()[0]; v.contentHint = "detail"; v.addEventListener("ended", () => { if (r.live && r.out.screen === v) stopShow(); });
      await begin({kind: "screen", end() {}}, v, s.getAudioTracks()[0]);
    };
    // Slides are drawn on a canvas here and the canvas is sent as the picture: nothing is uploaded, any size of file works, and it works from a phone
    async function slides(files) {
      say(t("Opening…"), "ok", 0);
      const W = 1600, H = 900, pages = [], tasks = [];
      for (const f of files) {
        if (/\.pdf$/i.test(f.name) || f.type === "application/pdf") {
          let doc; try { const task = (await ftLib()).getDocument({data: await f.arrayBuffer(), isEvalSupported: false}); tasks.push(task); doc = await task.promise; } catch (_) { throw new Error(t("{n} could not be opened. Choose a PDF without a password, or pictures.").replace("{n}", f.name)); }
          for (let n = 1; n <= doc.numPages; n++) pages.push(async () => { const p = await doc.getPage(n), v0 = p.getViewport({scale: 1}), v = p.getViewport({scale: Math.min(W / v0.width, H / v0.height)}), c = document.createElement("canvas"); c.width = Math.round(v.width); c.height = Math.round(v.height); await p.render({canvasContext: c.getContext("2d"), viewport: v}).promise; return c; });
        } else pages.push(async () => { try { return await createImageBitmap(f, {imageOrientation: "from-image"}); } catch (_) { throw new Error(t("{n} could not be opened. Choose a PDF without a password, or pictures.").replace("{n}", f.name)); } });
      }
      const cv = document.createElement("canvas"); cv.width = W; cv.height = H; const g = cv.getContext("2d"); let pic = null, turn = 0;
      const paint = () => { g.fillStyle = "#fff"; g.fillRect(0, 0, W, H); if (pic) { const k = Math.min(W / pic.width, H / pic.height), w = pic.width * k, h = pic.height * k; g.drawImage(pic, (W - w) / 2, (H - h) / 2, w, h); } };
      const show = {kind: "slides", canvas: cv, n: 0, total: pages.length, end() { clearInterval(show.tick); tasks.forEach(x => x.destroy()); }, async to(n) { if (n < 0 || n >= pages.length) return; const me = ++turn; const c = await pages[n](); if (me !== turn) return; pic = c; show.n = n; paint(); const s = q(".mr-pg span"); if (s) s.textContent = `${n + 1} / ${pages.length}`; }};
      await show.to(0); if (!r.live) return show.end();
      show.tick = setInterval(paint, 500);   // painted again and again, so someone who joins later gets a picture
      const v = cv.captureStream(5).getVideoTracks()[0]; v.contentHint = "detail"; q(".ft-say").hidden = true;
      await begin(show, v);
    }
    r.on.page = d => r.show && r.show.to && r.show.to(r.show.n + +d.by);
    const keys = e2 => { if (!r.show || !r.show.to || e2.target.closest("input, textarea")) return; const by = {ArrowRight: 1, PageDown: 1, " ": 1, ArrowLeft: -1, PageUp: -1}[e2.key]; if (!by || (e2.key === " " && e2.target.closest("button"))) return; e2.preventDefault(); r.show.to(r.show.n + by).catch(x => say(x.message, "err")); };
    document.addEventListener("keydown", keys); r.stop.push(() => { document.removeEventListener("keydown", keys); if (r.show) r.show.end(); });

    // ---- the rest of the buttons
    r.on.hand = () => { r.wantHand = !(r.st && r.st.hand); r.poke(); };
    r.on.side = d => { r.el.querySelectorAll("[data-side]").forEach(s => { s.hidden = s.dataset.side !== d.k || !s.hidden; }); if (!q("[data-side=chat]").hidden) { r.unread = 0; const l = q(".ft-msgs"); l.scrollTop = l.scrollHeight; if (!phone()) $("#mr_msg").focus(); } draw(); };
    r.on.leave = () => { gone(r); back(); };
    r.on.end = async () => { if (!await ui.confirm(t("End the meeting for everyone?"), {danger: true, okText: t("End for all")})) return; await post("/end"); back(); };
    const control = (action, x = {}) => post("/control", {action, ...x}).then(() => r.poke());
    r.on.muteAll = () => control("mute_all"); r.on.rule = () => control("present_rule", {value: r.st.present === "everyone" ? "hosts" : "everyone"});
    r.on.ctl = async d => { if (d.a === "remove" && !await ui.confirm(t("Remove {n} from the meeting? They cannot come back unless a host lets them in.").replace("{n}", d.n), {danger: true, okText: t("Remove")})) return; await control(d.a, {user_id: +d.u}); };
    r.on.sound = () => { r.sounds.forEach(a => a.play().catch(() => {})); const v = q(".mr-stage video"); if (v) v.play().catch(() => {}); q(".ft-say").hidden = true; r.blocked = false; };
    q(".ft-cf").onsubmit = async e2 => { e2.preventDefault(); const i = $("#mr_msg"), m = i.value.trim(); if (!m) return; i.value = ""; try { await post("/messages", {body: m}); r.poke(); } catch (x) { i.value = m; say(x.message, "err"); } };

    // ---- the heartbeat: tells the portal what is on here and gets the state of the room. One at a time.
    let tm, running = false, again = false, miss = 0;
    async function beat() {
      const hand = r.wantHand; let j;
      try { j = await post("/beat", {mic: micOn(), cam: !!r.out.cam, after: r.after, ...(hand == null ? {} : {hand})}); miss = 0; }
      catch (x) { if (r.live && ++miss >= 2) q(".mr-info").textContent = t("No connection. Trying again…"); return; }
      if (!r.live) return;
      if (j.state !== "ok") return ended(j.state);
      if (r.wantHand === hand) r.wantHand = null;
      if (j.mute && micOn()) { r.out.mic.enabled = false; say(t("A host has turned your microphone off. You can turn it on again.")); }
      if (r.show && j.presenter !== r.me && Date.now() - r.show.at > 4000) { stopShow(true); say(t("Your presentation was stopped: a host stopped it or another person is presenting.")); }
      r.st = j; r.people = j.people; messages(j.messages);
      for (const s of j.signals) try { r.eng ? await r.eng.signal(s) : 0; } catch (_) {}   // a note from a page that has just gone
      if (r.live) draw();
    }
    const step = async () => { clearTimeout(tm); if (!r.live) return; if (!S.token) return shutdown(); if (running) { again = true; return; }
      running = true; try { await beat(); } finally { running = false; } if (!r.live) return;
      tm = setTimeout(step, again ? 60 : r.mode === "direct" ? (r.eng && r.eng.busy() ? 900 : 2500) : 4000); again = false; };
    r.poke = () => { if (r.live) step(); };
    r.stop.push(() => clearTimeout(tm));
    function ended(s) {
      if (s === "removed") card(t("You are no longer in the meeting"), t("A host has removed you from this meeting."), "err");
      else if (s === "moved") card(t("The meeting is open somewhere else"), t("You joined on another device or tab, so this one was closed."), "warn", id);
      else if (s === "out") card(t("You are no longer in the meeting"), t("You left the meeting."), "warn", id);
      else card(t("The meeting has ended"), t("Thank you for coming."), "ok");
    }
    function messages(list) {
      const l = q(".ft-msgs"), shut = q("[data-side=chat]").hidden; if (!list.length) return;
      list.forEach(m => { if (m.id <= r.after) return; r.after = m.id; l.insertAdjacentHTML("beforeend", `<li class="${m.user_id === r.me ? "me" : ""}"><small><bdi>${esc(m.who || "")}</bdi> · <bdi dir="ltr">${esc(fmtTime(m.at).slice(11))}</bdi></small><span dir="auto">${esc(m.body)}</span></li>`); if (shut && m.user_id !== r.me && r.primed) r.unread++; });
      l.scrollTop = l.scrollHeight;
    }

    // stay on while the phone lies on the table; ask before the page is closed
    const wake = () => { if (navigator.wakeLock && !document.hidden) navigator.wakeLock.request("screen").then(l => { if (r.live) r.lock = l; else l.release(); }).catch(() => {}); };
    const vis = () => { if (!document.hidden) { wake(); r.poke(); } }, warn = e2 => { e2.preventDefault(); e2.returnValue = ""; };
    const bye = () => fetch(API + "/api" + base + "/leave", {method: "POST", keepalive: true, headers: {"Content-Type": "application/json", Authorization: "Bearer " + S.token}, body: JSON.stringify({client})}).catch(() => {});
    wake(); document.addEventListener("visibilitychange", vis); window.addEventListener("beforeunload", warn); window.addEventListener("pagehide", bye);
    r.stop.push(() => { document.removeEventListener("visibilitychange", vis); window.removeEventListener("beforeunload", warn); window.removeEventListener("pagehide", bye); if (r.lock) r.lock.release().catch(() => {}); });
    const talk = setInterval(() => { if (!r.eng) return; const n = Date.now(), sp = r.spoke = r.spoke || {}; r.eng.talking().forEach(x => { sp[x] = n; }); r.tiles.forEach((el, uid) => el.classList.toggle("talk", n - (sp[uid] || 0) < 1200)); }, 170);   // stays a moment, so it does not flicker between words
    r.stop.push(() => clearInterval(talk));
    step();
  }

  // ---------- drawing: from the portal's list (r.st) and the tracks that have arrived ----------
  function attach(el, track) {
    if (el._t !== track) { el._t = track; el.srcObject = track ? new MediaStream([track]) : null; }
    if (track && el.paused) el.play().catch(x => { if (x.name === "NotAllowedError" && R && !R.blocked) { R.blocked = true; const s = q(".ft-say"); clearTimeout(R.sayT); s.className = "ft-say msg warn"; s.innerHTML = `<button class="btn alt" data-mr="sound">🔊 ${t("Tap here to hear the meeting")}</button>`; s.hidden = false; } });
  }
  function draw() {
    const r = R, j = r && r.st; if (!r) return;
    const set = (k, on) => q(`[data-mr=${k}]`).setAttribute("aria-pressed", String(!!on));
    const mic = !!(r.out.mic && r.out.mic.enabled); set("mic", mic); set("cam", r.out.cam);
    q("[data-mr=present] .lb").textContent = t(r.show ? "Stop presenting" : "Present");
    if (!j) return;
    set("hand", r.wantHand == null ? j.hand : r.wantHand);
    const others = r.people.filter(p => p.id !== r.me), presenter = r.show ? r.me : j.presenter === r.me ? null : j.presenter, pr = r.people.find(p => p.id === presenter);
    q(".mr-title").textContent = j.title;
    q(".mr-info").textContent = !r.eng ? t("Connecting…") : others.length ? t("{n} people here").replace("{n}", r.people.length) : t("You are the only one here so far.");
    q("[data-mr=present]").hidden = !r.show && !j.host && j.present !== "everyone";
    const un = q(".ft-un"); un.hidden = !r.unread; un.textContent = r.unread || ""; r.primed = true;

    // who gets a tile: you, then hosts, raised hands, open cameras and whoever spoke last
    const sharing = !!pr, max = (phone() ? 6 : sharing ? 8 : 12) - 1, sp = r.spoke || {};
    const score = p => (p.hand ? 4e15 : 0) + (p.host ? 2e15 : 0) + (p.cam ? 1e15 : 0) + (Date.now() - (sp[p.id] || 0) < 20000 ? 3e15 : 0);
    const shown = [...others].sort((a, b) => score(b) - score(a)).slice(0, max), me = r.people.find(p => p.id === r.me), tiles = me ? [me, ...shown] : shown, ids = new Set(tiles.map(p => p.id));
    if (r.eng) r.eng.sync(r.people, ids, presenter);
    r.el.classList.toggle("mr-share", sharing);
    const grid = q(".mr-grid");
    r.tiles.forEach((el, id) => { if (!ids.has(id)) { el.remove(); r.tiles.delete(id); } });
    tiles.forEach(p => {
      let el = r.tiles.get(p.id); const self = p.id === r.me;
      if (!el) { el = document.createElement("div"); el.className = "mr-tile" + (self ? " self" : ""); el.dataset.u = p.id; el.innerHTML = `<span class="mr-av" aria-hidden="true">${esc(mrInit(p.name))}</span><video playsinline autoplay muted hidden></video><span class="mr-net" hidden></span><span class="mr-hd" hidden>✋</span><span class="mr-nm"><span class="mr-mi"></span><b dir="auto"></b></span>`; r.tiles.set(p.id, el); grid.appendChild(el); }
      const cam = self ? r.out.cam : p.cam && r.eng ? r.eng.track(p.id, "cam") : null, v = el.querySelector("video"), net = el.querySelector(".mr-net"), on = self ? mic : p.mic;
      attach(v, cam || null); v.hidden = !cam; el.classList.toggle("hand", p.hand); el.querySelector(".mr-hd").hidden = !p.hand;
      el.querySelector(".mr-mi").textContent = on ? "🎤" : "🔇"; el.querySelector(".mr-nm b").textContent = self ? t("You") : p.name;
      const w = !self && r.eng && r.eng.wait(p.id); net.hidden = !w; if (w) net.textContent = t(r.eng.bad(p.id) ? "Cannot connect" : "Connecting…");
    });

    // the sound of everyone else, also of those without a tile
    const box = q(".mr-sounds"), need = new Map();
    if (r.eng) { others.forEach(p => need.set("m" + p.id, r.eng.track(p.id, "mic"))); if (presenter && presenter !== r.me) need.set("s" + presenter, r.eng.track(presenter, "sys")); }
    r.sounds.forEach((a, k) => { if (!need.get(k)) { a.srcObject = null; a.remove(); r.sounds.delete(k); } });
    need.forEach((tr, k) => { if (!tr) return; let a = r.sounds.get(k); if (!a) { a = document.createElement("audio"); a.autoplay = true; a.dataset.k = k; box.appendChild(a); r.sounds.set(k, a); } attach(a, tr); });

    // what is being presented
    const st = q(".mr-stage"); st.hidden = !sharing;
    if (!sharing) { if (r.stageKey) { r.stageKey = null; st.innerHTML = ""; } }
    else {
      const key = presenter + (r.show ? r.show.kind : "");
      if (r.stageKey !== key) { r.stageKey = key; st.innerHTML = "";
        if (r.show && r.show.canvas) { st.appendChild(r.show.canvas); st.insertAdjacentHTML("beforeend", `<div class="mr-pg"><button class="btn sm" data-mr="page" data-by="-1" aria-label="${esc(t("Previous page"))}">◀</button><span>${r.show.n + 1} / ${r.show.total}</span><button class="btn sm" data-mr="page" data-by="1" aria-label="${esc(t("Next page"))}">▶</button></div>`); }
        else if (r.show) st.innerHTML = `<p class="ft-no">${t("Everyone sees your screen now.")}</p>`;
        else { st.innerHTML = `<video playsinline autoplay muted></video>`; }
        st.insertAdjacentHTML("beforeend", `<span class="mr-cap"><bdi>${esc(presenter === r.me ? t("You are presenting") : t("{n} is presenting").replace("{n}", pr.name))}</bdi></span>`); }
      const v = st.querySelector("video"); if (v && r.eng) attach(v, r.eng.track(presenter, "screen"));
    }

    // the list of people
    q(".mr-n").textContent = `(${r.people.length})`;
    if (!q("[data-side=people]").hidden) {
      q(".mr-host").hidden = !j.host; q("[data-mr=rule]").textContent = t(j.present === "everyone" ? "Let only hosts present" : "Let everyone present");
      const ctl = (a, label, p, cls = "") => `<button class="btn sm ${cls}" data-mr="ctl" data-a="${a}" data-u="${p.id}" data-n="${esc(p.name || p.full_name)}">${esc(t(label))}</button>`;
      const h = [...r.people].sort((a, b) => b.hand - a.hand || b.host - a.host).map(p => `<li><span><span aria-hidden="true">${(p.id === r.me ? mic : p.mic) ? "🎤" : "🔇"}${p.hand ? " ✋" : ""}</span> <b dir="auto">${esc(p.name)}</b>${p.id === r.me ? ` <span class="hint">(${t("You")})</span>` : ""}${p.host ? " " + tag(t("Host"), "ok") : ""}</span>${j.host && p.id !== r.me ? (p.mic ? ctl("mute", "Mute", p) : "") + (p.hand ? ctl("lower", "Lower hand", p) : "") + (p.id === j.presenter ? ctl("stop_present", "Stop presenting", p) : "") + (p.host ? "" : ctl("remove", "Remove", p, "danger")) : ""}</li>`).join("")
        + j.removed.map(p => `<li><span dir="auto">${esc(p.full_name)} ${tag(t("removed"), "bad")}</span>${ctl("allow", "Let back in", p)}</li>`).join("");
      if (r.listKey !== h) { r.listKey = h; q(".mr-ppl").innerHTML = h; }   // only when something changed, so a button does not vanish under a finger
    }
  }
  return {join, close: shutdown};
})();
