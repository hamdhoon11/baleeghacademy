/* v0.8.85: Final tests (finaltest.py).
   - views.final_test: the tab. Admins set tests up and give access; invigilators open their room; students read the rules and enter.
   - CT.final_test: the same list inside Classroom, for one batch (teachers: to look only).
   - FT: the two live rooms, the student's test area and the invigilator's room. They sit in #ftroom, on top of the page and OUTSIDE #root, so a redraw of the
     portal never touches the camera or a half-answered test.
   The camera goes straight from the student's browser to the invigilator's (WebRTC). The portal passes only the connection notes; nothing is recorded.
   When a network blocks that, the invigilator's page asks for a still picture every few seconds. The server decides times, access and when the link is given. */
const ftWhen = s => new Date(s * 1000 + MV_MS).toISOString().slice(0, 16).replace("T", " ");
const ftHm = s => ftWhen(s).slice(11);
const ftDays = s => { const d = new Date(s * 1000 + MV_MS); return `${dayName(DAYS7[(d.getUTCDay() + 6) % 7])} ${ftWhen(s)}`; };
const ftLeft = ms => { const s = Math.max(0, Math.ceil(ms / 1000)), h = Math.floor(s / 3600), p = n => String(n).padStart(2, "0"); return (h ? h + ":" : "") + p(Math.floor(s / 60) % 60) + ":" + p(s % 60); };
const FT_PH = {early: ["Coming up", ""], waiting: ["Open: starts soon", "warn"], running: ["Running now", "ok"], handin: ["Time is up", "warn"], over: ["Over", ""]};
const FT_ST = {allowed: ["Has access", "ok"], in: ["In the test", "ok"], finished: ["Finished", ""], removed: ["Removed", "bad"]};
const ftTag = m => tag(t(m[0]), m[1]);
const ftRules = r => `<ol class="ft-rules">${String(r || "").split("\n").map(x => x.trim()).filter(Boolean).map(x => `<li dir="auto">${esc(x)}</li>`).join("")}</ol>`;
const ftMeta = x => `<b dir="auto">${esc(x.title)}</b> ${ftTag(FT_PH[x.phase])}<br><span class="hint">${esc(x.course_name)} · ${esc(x.batch_code)} · <bdi dir="ltr">${esc(ftDays(x.starts_at))}–${esc(ftHm(x.ends_at))}</bdi> · ${x.duration_min} ${esc(t("minutes"))}</span><br><span class="hint">${esc(t("Invigilator"))}: ${esc(x.invigilators.join(", ") || t("not chosen yet"))}</span>`;
const FT_EV = {entered: "entered the test area", entered_again: "came back into the test area", other_device: "opened the test again (a reload, or another device or tab)", left_before: "left before the start", left_page: "left the test page",
  back: "came back to the test page", cam_on: "turned the camera on", cam_off: "camera went off", hand: "raised a hand", gap: "had no connection for {n} seconds", finished: "finished the test", time_up: "was still inside when the time ended",
  removed: "was removed: {n}", allowed: "was let in", time_added: "got {n} more minutes", ended: "The test was ended", reopened: "The test was opened again"};
const ftEvent = e => { const s = t(e.kind === "time_added" && !e.student_id ? "{n} minutes added for everyone" : FT_EV[e.kind] || e.kind).replace("{n}", e.detail || ""); return `${e.student_id ? `<b dir="auto">${esc(e.student || t("A removed student"))}</b> ` : ""}${esc(s)}${e.by_name ? ` <span class="hint">(${esc(e.by_name)})</span>` : ""}`; };
const FT_WARN = ["left_page", "cam_off", "removed", "gap"];

// ---------- the lists ----------
views.final_test = async () => {
  if (S.user.role === "admin" && S.ft) return ftDetail(S.ft);
  const r = await api("/final-tests"), role = S.user.role;
  const h = `<h1>${t("final_test")}</h1>`;
  if (role === "student") return h + ftStudentList(r);
  if (role === "invigilator") return h + (r.tests.map(x => `<div class="panel cl"><div>${ftMeta(x)}</div>${x.phase === "over" ? "" : `<button class="btn" data-do="ftWatch" data-id="${x.id}">${t("Open the test room")}</button>`}</div>`).join("")
    || `<div class="panel"><p>${t("No tests yet. When an admin chooses you as the invigilator of a test, it appears here.")}</p></div>`) + `<div class="panel"><h2>${t("Test rules")}</h2>${ftRules(r.rules)}</div>`;
  return h + `<p class="hint">${t("Set up a final test, give students access and watch it live. Nothing is recorded.")}</p>` + await ftNew() + ftAdminList(r.tests);
};
CT.final_test = async b => {
  const r = await api("/final-tests?batch_id=" + b.id);
  if (S.user.role === "admin") return await ftNew(b.id) + ftAdminList(r.tests) + `<div class="panel"><h2>${t("Test rules")}</h2>${ftRules(r.rules)}</div>`;
  const full = await Promise.all(r.tests.slice(0, 5).map(x => api("/final-tests/" + x.id)));
  return (full.map(x => `<div class="panel">${ftMeta(x)}<details class="ft-d"><summary>${t("Students")} (${x.students.filter(s => s.access).length} / ${x.students.length})</summary>${x.students.map(s => `<div class="cl"><span dir="auto">${esc(s.full_name)}</span>${s.access ? ftTag(FT_ST[s.status]) : tag(t("No access yet"), "warn")}</div>`).join("")}</details></div>`).join("")
    || `<div class="panel"><p>${t("No final test yet. The academy's admin sets it up.")}</p></div>`) + `<div class="panel"><h2>${t("Test rules")}</h2>${ftRules(r.rules)}</div>`;
};
const ftAdminList = tests => tests.map(x => { const c = x.counts, n = Object.values(c).reduce((a, b) => a + b, 0);
  return `<div class="panel cl"><div>${ftMeta(x)}<br>${n ? tag(t("ft_n_access").replace("{n}", n), "ok") : tag(t("Nobody has access yet"), "warn")} ${x.has_link ? "" : tag(t("No test link yet"), "bad")}</div><div class="rowflex"><button class="btn sm" data-do="ftOpen" data-id="${x.id}">${t("Manage")}</button>${x.phase === "over" ? "" : `<button class="btn sm alt" data-do="ftWatch" data-id="${x.id}">${t("Open the test room")}</button>`}</div></div>`; }).join("")
  || `<div class="panel"><p>${t("No final tests yet.")}</p></div>`;

function ftStudentList(r) {
  const next = r.tests.filter(x => x.access && x.phase === "early" && !["finished", "removed"].includes(x.status)).map(x => x.opens_at - r.now).sort((a, b) => a - b)[0];
  if (next != null && next < 7200) mount(() => { clearTimeout(S.ftTimer); S.ftTimer = setTimeout(() => { if (S.view === "final_test" && !$("#ftroom") && S.token) render(); }, next * 1000 + 1500); });
  const act = x => {
    if (!x.access) return `<p class="msg warn m0">🔒 ${esc(t(x.phase === "over" ? "This test is over." : "Locked. An admin has to give you access to this test."))}</p>`;
    if (x.status === "finished") return `<p class="msg ok m0">${t("You have finished this test.")}</p>`;
    if (x.status === "removed") return `<p class="msg err m0">${t("The invigilator has removed you from this test. Contact the academy.")}</p>`;
    if (x.phase === "over" || (x.phase === "handin" && x.status !== "in")) return `<p class="msg warn m0">${t("This test is over.")}</p>`;
    if (x.phase === "early") return `<p class="msg ok m0">${esc(t("You have access. The test area opens at {t}.").replace("{t}", ftWhen(x.opens_at)))}</p>`;
    return `<button class="btn big" data-do="ftEnter" data-id="${x.id}" data-title="${esc(x.title)}" data-cam="${x.camera}" data-mic="${x.mic ? 1 : 0}">${t(x.status === "in" ? "Go back into the test" : "Enter the test area")}</button>`;
  };
  const cam = x => x.camera === "off" ? "" : `<p class="hint">📷 ${esc(t(x.camera === "required" ? (x.mic ? "You need a camera and microphone. The invigilator sees and hears you during the test. Nothing is recorded." : "You need a camera. The invigilator sees you during the test. Nothing is recorded.") : "The invigilator can see you if you turn your camera on. Nothing is recorded."))}</p>`;
  S.ftRules = Object.fromEntries(r.tests.map(x => [x.id, x.rules]));
  return (r.tests.map(x => `<div class="panel${x.access && x.phase !== "over" ? " next" : ""}">${ftMeta(x)}${x.access ? cam(x) : ""}${act(x)}</div>`).join("") || `<div class="panel"><p>${t("You have no final test yet.")}</p></div>`)
    + `<div class="panel"><h2>${t("Test rules")}</h2>${ftRules(r.rules)}</div>`;
}

// ---------- admin: set up ----------
const ftBox = (id, label, on) => `<label class="inl"><input type="checkbox" id="${id}"${on ? " checked" : ""}> ${esc(t(label))}</label>`;
function ftFields(o, x, bid) {
  const b0 = x ? null : (o.batches.find(b => b.id === bid) || {});
  const num = (k, label, d, lo, hi) => `<label>${esc(t(label))}<input id="ft_${k}" type="number" inputmode="numeric" min="${lo}" max="${hi}" value="${x ? x[k] : d}" required></label>`;
  return (x ? "" : sel("ft_batch", "batch", [["", "—"], ...o.batches.filter(b => b.status !== "closed" || b.id === bid).map(b => [b.id, `${b.course_name} · ${b.code}`])], bid))
    + `<label class="full">${t("Title")}<input id="ft_title" maxlength="160" required value="${esc(x ? x.title : "")}" placeholder="${esc(t("Final test, Arabic Level 1"))}"></label>`
    + `<label class="full">${t("Link to the test")}<input id="ft_url" type="url" maxlength="1500" dir="ltr" value="${esc((x && x.test_url) || "")}" placeholder="https://docs.google.com/forms/…"><span class="hint">${esc(t("ft_link_hint"))}</span></label>`
    + `<label>${t("Date")}<input id="ft_date" type="date" required value="${esc(x ? x.date : b0.test_date || "")}"></label><label>${t("Start time (Maldives)")}<input id="ft_time" type="time" required value="${esc(x ? x.time : b0.test_time || "")}"></label>`
    + num("duration_min", "Length (minutes)", 60, 5, 360) + num("early_min", "Area opens (minutes before)", 15, 0, 120) + num("late_min", "Latest entry (minutes after the start, 0 = no limit)", 15, 0, 360) + num("handin_min", "Minutes to press Submit after the time is up", 2, 0, 30)
    + sel("ft_camera", "Camera", [["required", t("Required")], ["optional", t("Optional")], ["off", t("Off")]], x ? x.camera : "required")
    + sel("ft_embed", "Where the test opens", [["1", t("Inside the test area (best)")], ["0", t("In a new tab")]], x && !x.embed ? "0" : "1")
    + `<div class="full">${ftBox("ft_mic", "Microphone on, so the invigilator can listen to a student", x ? x.mic : false)}</div>`
    + `<fieldset class="full days"><legend>${t("Invigilators")}</legend>${o.invigilators.map(i => `<label><input type="checkbox" name="ft_inv" value="${i.id}"${x && x.invigilator_ids.includes(i.id) ? " checked" : ""}> <span dir="auto">${esc(i.full_name)}</span></label>`).join("") || `<span class="hint">${esc(t("No invigilator yet. Add one in People: Add person, role Invigilator."))}</span>`}</fieldset>`
    + `<label class="full">${t("Rules for this test")}<textarea id="ft_rules" rows="9" maxlength="4000" dir="auto">${esc(x ? x.rules : o.rules)}</textarea><span class="hint">${esc(t("One rule on each line. The standard rules can be changed in Settings, Final test."))}</span></label>`;
}
const ftBody = () => ({title: val("ft_title"), test_url: val("ft_url"), date: val("ft_date"), time: val("ft_time"), duration_min: val("ft_duration_min"), early_min: val("ft_early_min"), late_min: val("ft_late_min"), handin_min: val("ft_handin_min"),
  camera: val("ft_camera"), embed: val("ft_embed") === "1", mic: $("#ft_mic").checked, rules: val("ft_rules"), invigilator_ids: [...document.querySelectorAll("input[name=ft_inv]:checked")].map(i => +i.value)});
async function ftNew(bid) {
  const o = await api("/final-tests/options");
  mount(() => {
    const f = $("#ftf"); if (!f) return;
    const b = $("#ft_batch"); b.required = true;
    b.onchange = () => { const x = o.batches.find(y => y.id === +b.value); if (x && x.test_date && !val("ft_date")) { $("#ft_date").value = x.test_date; $("#ft_time").value = x.test_time || ""; } };
    f.onsubmit = async e => { e.preventDefault(); const s = f.querySelector("button.btn.alt"); busy(s, true);
      try { const r = await api("/final-tests", "POST", {batch_id: +val("ft_batch"), ...ftBody()}); flash(t("The test is set up. Now give the students access."), true); go({view: "final_test", ft: r.id}); }
      catch (x) { busy(s, false); showErr(f, x.message); } };
  });
  return addPanel("final_test", "Set up a final test", form("ftf", ftFields(o, null, bid), "Set up the test"));
}
async function ftDetail(id) {
  const [x, o] = await Promise.all([api("/final-tests/" + id), api("/final-tests/options")]);
  const edit = S.ftEdit === id, no = x.students.filter(s => !s.access);
  mount(() => { const f = $("#ftf"); if (f) f.onsubmit = async e => { e.preventDefault(); const s = f.querySelector("button.btn.alt"); busy(s, true);
    try { await api("/final-tests/" + id, "PATCH", ftBody()); S.ftEdit = null; flash(t("saved"), true); render(); } catch (z) { busy(s, false); showErr(f, z.message); } }; });
  const head = `<div class="panel" data-detail>${ftMeta(x)}<table class="kv nostack"><tbody>
    <tr><th scope="row">${t("Link to the test")}</th><td>${x.test_url ? `<a href="${esc(safeUrl(x.test_url))}" target="_blank" rel="noopener" dir="ltr">${esc(x.test_url)}</a>` : tag(t("No test link yet"), "bad")}</td></tr>
    <tr><th scope="row">${t("Test area opens")}</th><td><bdi dir="ltr">${esc(ftWhen(x.opens_at))}</bdi></td></tr>
    <tr><th scope="row">${t("Camera")}</th><td>${t({required: "Required", optional: "Optional", off: "Off"}[x.camera])}${x.mic ? " · " + esc(t("microphone on")) : ""}</td></tr></tbody></table>
    <div class="rowflex mt1">${x.phase === "over" ? "" : `<button class="btn" data-do="ftWatch" data-id="${id}">${t("Open the test room")}</button>`}<button class="btn alt" data-do="ftEdit" data-id="${id}">${t(edit ? "Close editing" : "Change the setup")}</button>${x.ended ? `<button class="btn alt" data-do="ftReopen" data-id="${id}">${t("Open the test again")}</button>` : ""}<button class="btn danger" data-do="ftDel" data-id="${id}" data-title="${esc(x.title)}">${t("delete")}</button></div></div>`;
  const people = `<div class="panel"><h2>${t("Who may enter")} (${x.students.length - no.length} / ${x.students.length})</h2><p class="hint">${esc(t("Only students with access can open the test area. They are told as soon as you give it."))}</p>${no.length ? `<p><button class="btn" data-do="ftAll" data-id="${id}" data-ids="${no.map(s => s.id).join(",")}">${esc(t("Give access to all {n} without it").replace("{n}", no.length))}</button></p>` : ""}`
    + (x.students.map(s => `<div class="cl"><div><b dir="auto">${esc(s.full_name)}</b> <bdi class="hint" dir="ltr">${esc(s.login_id || "")}</bdi>${s.access ? " " + ftTag(FT_ST[s.status]) : ""}${s.entered_at ? `<br><span class="hint">${esc(t("Entered"))} <bdi dir="ltr">${esc(fmtTime(s.entered_at).slice(11))}</bdi>${s.finished_at ? ` · ${esc(t("Finished"))} <bdi dir="ltr">${esc(fmtTime(s.finished_at).slice(11))}</bdi>` : ""} · ${esc(t("Left the page: {n}").replace("{n}", s.away_count))}${s.extra_min ? ` · +${s.extra_min} ${esc(t("minutes"))}` : ""}</span>` : ""}</div>${s.entered_at || s.status === "in" ? "" : `<button class="btn sm${s.access ? " danger" : ""}" data-do="ftOne" data-id="${id}" data-s="${s.id}" data-on="${s.access ? 0 : 1}">${t(s.access ? "Take access away" : "Give access")}</button>`}</div>`).join("") || `<p>${t("This batch has no students yet.")}</p>`) + `</div>`;
  const log = x.events.length ? `<div class="panel"><h2>${t("What happened in the test")}</h2><ul class="ft-log">${x.events.map(e => `<li class="${FT_WARN.includes(e.kind) ? "w" : ""}"><bdi dir="ltr">${esc(fmtTime(e.at).slice(11))}</bdi> ${ftEvent(e)}</li>`).join("")}</ul></div>` : "";
  return crumbFor(x.title, {ft: null}) + `<h1 dir="auto">${esc(x.title)}</h1>${head}${edit ? `<div class="panel"><h2>${t("Change the setup")}</h2>${form("ftf", ftFields(o, x), "save")}</div>` : ""}${people}${log}<div class="panel"><h2>${t("Test rules")}</h2>${ftRules(x.rules)}</div>`;
}
DO.ftOpen = d => { S.ftEdit = null; go({view: "final_test", ft: +d.id}); return false; };
DO.ftEdit = d => { S.ftEdit = S.ftEdit === +d.id ? null : +d.id; };
DO.ftAll = async d => { await api(`/final-tests/${d.id}/access`, "POST", {student_ids: d.ids.split(",").map(Number), on: true}); flash(t("Access given."), true); };
DO.ftOne = async d => { await api(`/final-tests/${d.id}/access`, "POST", {student_ids: [+d.s], on: d.on === "1"}); };
DO.ftReopen = async d => { await api(`/final-tests/${d.id}/reopen`, "POST"); flash(t("The test is open again."), true); };
DO.ftDel = async d => { if (!await ui.confirm(t("Delete this test, its access list, messages and log? This cannot be undone."), {danger: true, details: [d.title]})) return false; await api("/final-tests/" + d.id, "DELETE"); flash(t("deleted"), true); closeDetail({ft: null}); };
DO.ftWatch = async d => { await FT.watch(+d.id); return false; };
DO.ftEnter = async d => { await FT.check(+d.id, d.title, d.cam, d.mic === "1"); return false; };

// ---------- the live rooms ----------
const FT = (() => {
  let R = null;   // the open room: {id, el, stop: [], ...}
  const rid = () => [...crypto.getRandomValues(new Uint8Array(12))].map(b => b.toString(16).padStart(2, "0")).join("");
  const q = s => R && R.el.querySelector(s);
  const now = () => Date.now() + (R ? R.skew : 0);
  const setClock = r => { R.skew = r.now * 1000 - Date.now(); };
  const RTC = () => typeof RTCPeerConnection === "function";

  function open(cls, label, html) {
    close();
    const el = document.createElement("div");
    el.id = "ftroom"; el.className = cls; el.setAttribute("role", "region"); el.setAttribute("aria-label", label); el.innerHTML = html;
    document.body.appendChild(el); document.body.classList.add("ft-on"); $("#root").inert = true;
    R = {el, stop: [], skew: 0, live: true};
    el.addEventListener("click", async e => {   // buttons inside the rooms: data-ft="name"
      const b = e.target.closest("[data-ft]"); if (!b || !R || !R.on[b.dataset.ft]) return;
      busy(b, true);
      try { await R.on[b.dataset.ft](b.dataset, b); } catch (x) { if (R) say(x.message, "err"); }
      if (b.isConnected) busy(b, false);
    });
    R.on = {};
    return R;
  }
  function close() {
    if (!R) return;
    const r = R; R = null; r.live = false;
    r.stop.forEach(f => { try { f(); } catch (_) {} });
    r.el.remove(); document.body.classList.remove("ft-on"); $("#root").inert = false;
  }
  const leave = () => { close(); if (S.token) render(); };
  const every = (ms, fn) => { const i = setInterval(fn, ms); R.stop.push(() => clearInterval(i)); };
  const listen = (o, ev, fn) => { o.addEventListener(ev, fn); R.stop.push(() => o.removeEventListener(ev, fn)); };
  function say(m, cls = "warn", ms = 8000) {
    const s = q(".ft-say"); if (!s) return;
    s.className = "ft-say msg " + cls; s.textContent = m; s.hidden = false;
    clearTimeout(R.sayT); if (ms) R.sayT = setTimeout(() => { s.hidden = true; }, ms);
  }
  // runs fn again and again, `gap()` ms after the last one ended; stops when the room closes or the person is signed out
  function loop(fn, gap) {
    const r = R; let tm;
    const step = async () => { clearTimeout(tm); if (!r.live || r.busy) return; if (!S.token) return close();
      r.busy = true; try { await fn(); } catch (x) { if (r.live && r.failed) r.failed(x); } finally { r.busy = false; }
      if (r.live) { if (!S.token) return close(); tm = setTimeout(step, r.again ? 50 : gap()); r.again = false; } };
    r.stop.push(() => clearTimeout(tm));
    r.poke = () => { if (r.busy) r.again = true; else step(); };
    step();
  }
  // all ICE candidates in one note (the notes travel by polling, so sending them one by one would be slow)
  const gathered = pc => new Promise(res => { if (pc.iceGatheringState === "complete") return res(); const done = () => { clearTimeout(x); res(); }, x = setTimeout(done, 2500); pc.addEventListener("icegatheringstatechange", () => { if (pc.iceGatheringState === "complete") done(); }); });
  const msgLine = (m, me) => `<li class="${me ? "me" : ""}"><small>${esc(m.who)} · <bdi dir="ltr">${esc(fmtTime(m.at).slice(11))}</bdi></small><span dir="auto">${esc(m.body)}</span></li>`;
  const chatHtml = (extra = "") => `<aside class="ft-chat" hidden aria-label="${esc(t("Messages"))}"><div class="ft-ch"><h2>${t("Messages")}</h2><button class="btn sm" data-ft="chat">${t("Close")}</button></div><ul class="ft-msgs" aria-live="polite"></ul><form class="ft-cf">${extra}<label class="sr-only" for="ft_msg">${t("Message")}</label><input id="ft_msg" maxlength="1000" autocomplete="off" placeholder="${esc(t("Write a message"))}"><button class="btn">${t("Send")}</button></form></aside>`;
  function toggleChat() { const c = q(".ft-chat"); c.hidden = !c.hidden; if (!c.hidden) { R.unread = 0; badge(); const l = q(".ft-msgs"); l.scrollTop = l.scrollHeight; $("#ft_msg").focus(); } }
  const badge = () => { const b = q(".ft-un"); if (b) { b.hidden = !R.unread; b.textContent = R.unread || ""; } };
  function addMsgs(list, view) {
    const l = q(".ft-msgs"); if (!list.length || !l) return;
    list.forEach(m => { const v = view(m); l.insertAdjacentHTML("beforeend", msgLine({...m, who: v.who}, v.me)); R.after = Math.max(R.after || 0, m.id); if (!v.me && R.primed && q(".ft-chat").hidden) R.unread = (R.unread || 0) + 1; });
    l.scrollTop = l.scrollHeight; badge();
  }

  // ===== student: rules and camera check =====
  async function check(id, title, cam, mic) {
    open("ft-check", title, `<div class="ft-card"><h1 dir="auto">${esc(title)}</h1><div class="ft-say" role="alert" hidden></div><h2>${t("1. Read the rules")}</h2><div class="ft-rbox" tabindex="0">${ftRules((S.ftRules || {})[id])}</div>
      ${cam === "off" ? "" : `<h2>${t("2. Turn on your camera")}</h2><div class="ft-prev"><video playsinline autoplay muted hidden></video><p class="hint">${esc(t(mic ? "The browser asks to use your camera and microphone. Press Allow. Only the invigilator sees and hears you. Nothing is recorded." : "The browser asks to use your camera. Press Allow. Only the invigilator sees you. Nothing is recorded."))}</p></div><button class="btn" data-ft="cam">${t("Turn on camera")}</button>`}
      <label class="chk ft-ok"><input type="checkbox" id="ft_ok"> <span>${t("I have read the rules and I accept them.")}</span></label>
      <div class="rowflex"><button class="btn alt big" data-ft="go" disabled>${t("Enter the test area")}</button><button class="btn" data-ft="x">${t("Cancel")}</button></div></div>`);
    const r = R; Object.assign(r, {id, title, cam, mic});
    const ready = () => { const b = q("[data-ft=go]"); if (b) b.disabled = !$("#ft_ok").checked || (cam === "required" && !r.stream); };
    $("#ft_ok").onchange = ready;
    r.stop.push(() => { if (r.stream && !r.keep) r.stream.getTracks().forEach(x => x.stop()); });
    r.on = {x: leave,
      cam: async (d, b) => { const s = await camera(mic); if (!r.live) return s.getTracks().forEach(x => x.stop()); r.stream = s; const v = q("video"); v.hidden = false; v.srcObject = s; b.remove(); say(t("Your camera is on. Check that your face is in the picture."), "ok", 0); ready(); },
      go: async () => { const client = rid(); const e = await api(`/final-tests/${id}/enter`, "POST", {client, accept_rules: $("#ft_ok").checked}); r.keep = true; room({id, title, cam, mic, client, ice: e.ice, stream: r.stream}); }};
  }
  async function camera(mic) {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) throw new Error(t("This browser cannot use the camera. Open the portal in Chrome or Safari."));
    const video = {width: {ideal: 480}, height: {ideal: 360}, frameRate: {ideal: 12, max: 15}, facingMode: "user"};
    try { return await navigator.mediaDevices.getUserMedia({video, audio: mic ? {echoCancellation: true, noiseSuppression: true} : false}); }
    catch (x) {
      if (mic && x.name === "NotFoundError") try { return await navigator.mediaDevices.getUserMedia({video}); } catch (_) {}   // no microphone: the camera alone
      throw new Error(t(x.name === "NotAllowedError" ? "The camera is blocked. Allow the camera for this site in the browser's settings, then press the button again." : x.name === "NotFoundError" ? "No camera was found on this device." : "The camera could not be started. Close other apps that use it and try again."));
    }
  }

  // ===== student: the test area =====
  function room(o) {
    open("ft-stu", o.title, `<header class="ft-top"><div class="ft-ti"><b dir="auto">${esc(o.title)}</b><small class="ft-net">${t("Connecting…")}</small></div><div class="ft-clock" role="timer"><small></small><b>--:--</b></div></header>
      <div class="ft-say msg" role="alert" hidden></div>
      <div class="ft-main"><div class="ft-wait"><p></p></div></div>${chatHtml()}
      ${o.cam === "off" ? "" : `<div class="ft-self"><video playsinline autoplay muted aria-label="${esc(t("Your camera"))}"></video><span>${t("Camera is off")}</span></div>`}<audio class="ft-voice" autoplay></audio>
      <footer class="ft-bot"><button class="btn sm" data-ft="hand" aria-pressed="false">✋ ${t("Raise hand")}</button><button class="btn sm" data-ft="chat">💬 ${t("Messages")} <span class="bdg ft-un" hidden></span></button>${o.cam === "off" ? "" : `<button class="btn sm" data-ft="cam" hidden>📷 ${t("Turn on camera")}</button>`}<button class="btn sm alt" data-ft="finish">${t("Finish")}</button></footer>`);
    const r = Object.assign(R, o, {peers: new Map(), snapUntil: 0, snapAt: 0, hand: false, blurAt: 0, warned: {}});
    const base = `/final-tests/${o.id}`;
    const setCam = s => { r.stream = s || null; const v = q(".ft-self video"); if (!v) return; v.srcObject = r.stream; q(".ft-self").classList.toggle("off", !camOn()); };
    const camOn = () => !!(r.stream && r.stream.getVideoTracks().some(x => x.readyState === "live" && !x.muted));
    const micOn = () => !!(r.stream && r.stream.getAudioTracks().some(x => x.readyState === "live"));
    setCam(o.stream);
    const watchTracks = () => r.stream && r.stream.getTracks().forEach(x => ["ended", "mute", "unmute"].forEach(k => x.addEventListener(k, () => { if (r.live) r.poke(); })));
    watchTracks();
    r.stop.push(() => { r.peers.forEach(p => p.pc.close()); if (r.stream) r.stream.getTracks().forEach(x => x.stop()); if (r.lock) r.lock.release().catch(() => {}); });
    // keep the phone's screen on; the browser drops this when the page is hidden, so ask again on return
    const wake = () => { if (navigator.wakeLock && !document.hidden) navigator.wakeLock.request("screen").then(l => { if (r.live) r.lock = l; else l.release(); }).catch(() => {}); };
    wake();
    // away = another tab or app. Typing inside the test (the frame) keeps the page's focus, so it does not count
    const away = () => { if (!r.embed || !["running", "handin"].includes(r.phase)) return false; if (document.hidden) return true; if (document.hasFocus()) { r.blurAt = 0; return false; } r.blurAt = r.blurAt || Date.now(); return Date.now() - r.blurAt > 3000; };
    listen(document, "visibilitychange", () => { if (!document.hidden) wake(); r.poke(); });
    listen(window, "beforeunload", e => { e.preventDefault(); e.returnValue = ""; });

    async function offer(peer, n) {   // an invigilator's page asked for the camera
      const old = r.peers.get(peer); if (old) old.pc.close();
      if (!RTC() || !camOn()) return;
      const pc = new RTCPeerConnection({iceServers: r.ice}); r.peers.set(peer, {pc, n});
      const v = pc.addTransceiver(r.stream.getVideoTracks()[0], {direction: "sendonly", streams: [r.stream]}), a = r.stream.getAudioTracks()[0];
      pc.addTransceiver(a || "audio", {direction: a ? "sendrecv" : "recvonly", streams: a ? [r.stream] : []});
      pc.ontrack = e => { const el = q(".ft-voice"); if (e.track.kind !== "audio" || !el) return; el.srcObject = new MediaStream([...(el.srcObject ? el.srcObject.getTracks().filter(x => x.readyState === "live") : []), e.track]); el.play().catch(() => {}); };
      await pc.setLocalDescription(await pc.createOffer()); await gathered(pc);
      if (!r.live || r.peers.get(peer).pc !== pc) return;
      try { const p = v.sender.getParameters(); if (p.encodings && p.encodings[0]) { p.encodings[0].maxBitrate = 180000; await v.sender.setParameters(p); } } catch (_) {}
      await api(base + "/signal", "POST", {client: r.client, to: peer, kind: "offer", data: JSON.stringify({n, sdp: pc.localDescription.sdp})});
    }
    async function signal(s) {
      let d = {}; try { d = JSON.parse(s.data || "{}"); } catch (_) {}
      if (s.kind === "want") return offer(s.from, d.n);
      if (s.kind === "snap") { r.snapUntil = Date.now() + 70000; return; }
      const p = r.peers.get(s.from);
      if (s.kind === "answer" && p && p.n === d.n && p.pc.signalingState === "have-local-offer") await p.pc.setRemoteDescription({type: "answer", sdp: d.sdp});
    }
    async function snap() {
      const v = q(".ft-self video"); if (!v || !camOn() || !v.videoWidth || Date.now() > r.snapUntil || Date.now() - r.snapAt < 5000) return;
      r.snapAt = Date.now();
      const c = document.createElement("canvas"); c.width = 320; c.height = Math.round(320 * v.videoHeight / v.videoWidth); c.getContext("2d").drawImage(v, 0, 0, c.width, c.height);
      await api(base + "/frame", "POST", {client: r.client, image: c.toDataURL("image/jpeg", .5).split(",")[1]});
    }
    function end(title, text, cls) {
      close();
      open("ft-check", title, `<div class="ft-card center"><h1>${esc(title)}</h1><p class="msg ${cls}">${esc(text)}</p><button class="btn big" data-ft="x">${t("Close")}</button></div>`); R.on = {x: leave};
    }
    function draw(j) {
      r.phase = j.phase;
      q(".ft-net").textContent = t(o.cam === "off" ? "Connected" : camOn() ? "Connected · camera on" : "Connected · camera is off");
      if (o.cam !== "off") { const on = camOn(); q("[data-ft=cam]").hidden = on; q(".ft-self").classList.toggle("off", !on); if (!on && r.hadCam) say(t(o.cam === "required" ? "Your camera is off. Turn it on now. The invigilator has been told." : "Your camera is off."), "err", 0); if (on && !r.hadCam) q(".ft-say").hidden = true; r.hadCam = on; }
      const w = q(".ft-wait p"), main = q(".ft-main");
      if (j.phase === "waiting") w.textContent = t("You are in. The test opens here at {t}. Stay on this page.").replace("{t}", ftHm(j.starts_at));
      else if (j.url && !r.shown) {   // shown once and then left alone: loading it again would lose the answers
        r.shown = j.url; r.embed = j.embed;
        if (j.embed) { main.innerHTML = ""; const f = document.createElement("iframe"); f.title = r.title; f.referrerPolicy = "no-referrer"; f.setAttribute("sandbox", "allow-scripts allow-same-origin allow-forms allow-popups allow-popups-to-escape-sandbox allow-modals allow-downloads"); f.src = j.url; main.appendChild(f); }
        else main.innerHTML = `<div class="ft-wait"><p>${esc(t("The test opens in a new tab. Keep this page open, and come back here to press Finish."))}</p><a class="btn big" target="_blank" rel="noopener noreferrer" href="${esc(safeUrl(j.url))}">${t("Open the test")}</a></div>`;
      } else if (!r.shown) w.textContent = t(!j.has_link ? "The test has started, but the link is not here yet. Please wait: it appears by itself." : "Turn on your camera to see the test.");
    }
    r.failed = x => { q(".ft-net").textContent = t("No connection. Trying again…"); };
    loop(async () => {
      const aw = away(), hs = r.handSet;
      const j = await api(base + "/beat", "POST", {client: r.client, cam: camOn(), mic: micOn(), away: aw, ...(r.handSet == null ? {} : {hand: r.handSet}), after: r.after || 0});
      if (!r.live) return;
      if (hs === r.handSet) r.handSet = null;
      if (j.status !== "in") {
        if (j.status === "elsewhere") return end(t("Opened somewhere else"), t("The test is now open on another device or tab. Only one can be used."), "warn");
        if (j.status === "removed") return end(t("You have been removed"), t("The invigilator has removed you from this test. Contact the academy."), "err");
        return end(t("The test is over"), t("The time is up and the test area has closed."), "ok");
      }
      setClock(j); r.t = j; draw(j);
      if (r.handSet == null) { r.hand = j.hand; q("[data-ft=hand]").setAttribute("aria-pressed", r.hand); }
      if (r.wasAway && !aw) say(t("You left the test page. The invigilator has been told. Stay on this page."), "err", 12000); r.wasAway = aw;
      addMsgs(j.messages, m => ({me: !m.from_staff, who: t(m.from_staff ? (m.student_id ? "Invigilator" : "Invigilator, to everyone") : "You")}));
      const last = j.messages.filter(m => m.from_staff).pop(); if (last && r.primed) say(`${t("Invigilator")}: ${last.body}`, "warn", 20000);
      r.primed = true;
      for (const s of j.signals) await signal(s).catch(e => console.warn("camera link", e));
      if (j.signals.some(s => s.kind === "want")) r.quick = 6;
      await snap().catch(() => {});
    }, () => (r.quick > 0 ? (r.quick--, 1200) : 4000));
    every(1000, () => { if (r.embed && away() !== !!r.wasAway) r.poke(); });
    every(500, () => {
      if (!r.t) return; const k = r.t, n = now(), c = q(".ft-clock"), lab = c.querySelector("small"), b = c.querySelector("b");
      const at = n < k.starts_at * 1000 ? ["Starts in", k.starts_at] : n < k.ends_at * 1000 ? ["Time remaining", k.ends_at] : ["Press Submit now. Closes in", k.closes_at], left = at[1] * 1000 - n;
      lab.textContent = t(at[0]); b.textContent = ftLeft(left); c.classList.toggle("low", at[1] !== k.starts_at && left < 300000);
      if (left <= 0 && r.edge !== at[1]) { r.edge = at[1]; r.poke(); }   // start, end or close reached: ask the server at once
      if (at[1] === k.ends_at && r.phase === "running") for (const m of [10, 5, 1]) if (left <= m * 60000 && !(r.warned[k.ends_at + ":" + m]) && left > (m - 1) * 60000) { r.warned[k.ends_at + ":" + m] = 1; say(t(m === 1 ? "1 minute left. Press Submit in the test now." : "{n} minutes left.").replace("{n}", m), "warn", 10000); }
      if (at[1] === k.closes_at && !r.upSaid) { r.upSaid = true; say(t("The time is up. Press Submit in the test now, then press Finish."), "err", 0); } else if (at[1] === k.ends_at) r.upSaid = false;
    });
    q(".ft-cf").onsubmit = async e => { e.preventDefault(); const v = val("ft_msg"); if (!v) return; try { await api(base + "/messages", "POST", {client: r.client, body: v}); if (r.live) { $("#ft_msg").value = ""; r.poke(); } } catch (x) { if (r.live) say(x.message, "err"); } };
    r.on = {chat: toggleChat,
      hand: (d, b) => { r.hand = r.handSet = !r.hand; b.setAttribute("aria-pressed", r.hand); r.poke(); },
      cam: async () => { const s = await camera(r.mic); if (!r.live) return s.getTracks().forEach(x => x.stop()); if (r.stream) r.stream.getTracks().forEach(x => x.stop()); setCam(s); watchTracks(); r.poke(); },
      finish: async () => {
        const early = r.phase === "waiting";
        if (!await ui.confirm(t(early ? "Leave the test area? You can come back before the test starts." : "Did you press Submit in the test? After you finish here you cannot go back in."), {okText: t(early ? "Leave" : "Yes, finish"), title: t("Finish")}) || !r.live) return;
        const x = await api(base + "/finish", "POST", {client: r.client}); if (!r.live) return;
        if (x.status === "allowed") return leave();
        end(t("You have finished"), t("Thank you. Your camera is off and you can close this page."), "ok");
      }};
  }

  // ===== the invigilator's room =====
  async function watch(id) {
    const peer = `v:${S.user.id}:${rid()}`, base = `/final-tests/${id}`;
    const j0 = await api(`${base}/monitor?peer=${encodeURIComponent(peer)}`);
    open("ft-inv", j0.test.title, `<header class="ft-top"><div class="ft-ti"><b dir="auto">${esc(j0.test.title)}</b><small>${esc(j0.test.course_name)} · ${esc(j0.test.batch_code)} · <span class="ft-net"></span></small></div><div class="ft-clock" role="timer"><small></small><b>--:--</b></div>
        <div class="ft-tools"><button class="btn sm" data-ft="talk" aria-pressed="false">🎙 ${t("Talk to everyone")}</button><button class="btn sm" data-ft="chat">💬 ${t("Messages")} <span class="bdg ft-un" hidden></span></button><button class="btn sm" data-ft="time">⏱ ${t("Add time")}</button><button class="btn sm danger" data-ft="end">${t("End the test")}</button><button class="btn sm alt" data-ft="x">${t("Leave the room")}</button></div></header>
      <div class="ft-say msg" role="alert" hidden></div><div class="ft-body"><div class="ft-left"><div class="ft-nobody msg warn" hidden></div><div class="ft-grid"></div><section class="ft-rest"></section></div><section class="ft-side"><h2>${t("What is happening")}</h2><ul class="ft-log" aria-live="polite"></ul></section></div>
      ${chatHtml(`<label class="sr-only" for="ft_to">${t("To")}</label><select id="ft_to"><option value="">${t("To everyone")}</option></select>`)}`);
    const r = Object.assign(R, {id, tiles: new Map(), talk: null, mic: null, lastEvent: 0});
    r.stop.push(() => { r.tiles.forEach(drop); if (r.mic) r.mic.getTracks().forEach(x => x.stop()); });
    const sig = (sid, kind, data) => api(base + "/signal", "POST", {peer, to: "s:" + sid, kind, data: data && JSON.stringify(data)});
    const voice = k => { const tr = r.mic && (r.talk === "all" || r.talk === k.id) ? r.mic.getAudioTracks()[0] : null; if (k.snd) k.snd.replaceTrack(tr).catch(() => {}); };
    function drop(k) { if (k.pc) { k.pc.onconnectionstatechange = null; k.pc.close(); } k.pc = null; k.snd = null; k.state = ""; if (k.url) { URL.revokeObjectURL(k.url); k.url = null; } }
    // one student's camera: ask -> the student's page sends an offer -> answer -> live. Not live after 8 s: also ask for still pictures; ask again later.
    async function link(k, s) {
      const T0 = Date.now();
      if (!(s.online && s.cam)) { if (k.pc || k.state) { drop(k); k.tries = 0; } return; }
      if (k.client !== s.client_id) { drop(k); k.client = s.client_id; k.tries = 0; k.snapAt = 0; k.first = T0; }
      if (k.state !== "live" && T0 - k.first > 8000 && T0 - (k.snapAt || 0) > 40000) { k.snapAt = T0; sig(s.id, "snap").catch(() => {}); }
      if (k.state === "live" || !RTC()) return;
      if (!k.state || T0 - k.askAt > (k.tries < 3 ? 15000 : 60000)) { drop(k); k.state = "ask"; k.askAt = T0; k.tries++; k.n = rid(); await sig(s.id, "want", {n: k.n}).catch(() => { k.state = ""; }); }
    }
    async function onOffer(x) {
      const k = r.tiles.get(+x.from.slice(2)); let d; try { d = JSON.parse(x.data); } catch (_) { return; }
      if (!k || d.n !== k.n) return;
      if (k.pc) k.pc.close();
      const pc = k.pc = new RTCPeerConnection({iceServers: r.ice}), ms = new MediaStream();
      pc.ontrack = e => { ms.addTrack(e.track); const v = k.el.querySelector("video"); if (v.srcObject !== ms) v.srcObject = ms; v.play().catch(() => {}); };
      pc.onconnectionstatechange = () => {
        if (!r.live || k.pc !== pc) return; const c = pc.connectionState;
        if (c === "connected") { k.state = "live"; k.tries = 0; clearTimeout(k.lost); }
        else if (c === "failed") { drop(k); k.first = 0; } else if (c === "disconnected") k.lost = setTimeout(() => { if (k.pc === pc && pc.connectionState !== "connected") { drop(k); k.first = 0; } }, 6000);
        paint(k);
      };
      await pc.setRemoteDescription({type: "offer", sdp: d.sdp});
      const a = pc.getTransceivers().find(z => z.receiver.track.kind === "audio"); if (a) { a.direction = r.t.mic ? "sendrecv" : "sendonly"; k.snd = a.sender; voice(k); }
      await pc.setLocalDescription(await pc.createAnswer()); await gathered(pc);
      if (r.live && k.pc === pc) await sig(k.id, "answer", {n: d.n, sdp: pc.localDescription.sdp});
    }
    function tile(s) {
      const el = document.createElement("article"); el.className = "ft-tile"; el.dataset.s = s.id;
      el.innerHTML = `<div class="ft-pic"><video playsinline autoplay muted></video><img alt="" hidden><p class="ft-no"></p><span class="ft-badge"></span></div><div class="ft-nm"><b dir="auto">${esc(s.full_name)}</b><span class="ft-fl"></span></div>
        <div class="ft-act"><button class="btn sm" data-ft="big" data-s="${s.id}">${t("Enlarge")}</button><button class="btn sm" data-ft="hear" data-s="${s.id}" aria-pressed="false">${t("Listen")}</button><button class="btn sm" data-ft="say1" data-s="${s.id}" aria-pressed="false">${t("Talk")}</button><button class="btn sm" data-ft="to" data-s="${s.id}">${t("Message")}</button><button class="btn sm" data-ft="time1" data-s="${s.id}">${t("+ Time")}</button><button class="btn sm danger" data-ft="rm" data-s="${s.id}">${t("Remove")}</button></div>`;
      q(".ft-grid").appendChild(el);
      const k = {id: s.id, el, state: "", tries: 0, first: Date.now()}; r.tiles.set(s.id, k); return k;
    }
    function paint(k) {
      const s = k.s, live = k.state === "live" && s.online, still = !live && !!k.url && s.online && s.cam, e = x => k.el.querySelector(x);
      e("video").hidden = !live; e("img").hidden = !still;
      e(".ft-no").textContent = live || still ? "" : t(!s.online ? "No connection" : r.t.camera === "off" ? "Camera not used" : !s.cam ? "Camera is off" : "Connecting to the camera…");
      e(".ft-badge").textContent = live ? "● " + t("Live") : still ? t("Still picture") : ""; e(".ft-badge").classList.toggle("on", live);
      e(".ft-fl").innerHTML = (s.hand ? `<button class="tag warn ft-hand" data-ft="handdown" data-s="${s.id}">✋ ${t("Hand up")}</button> ` : "") + (s.away ? tag(t("Left the page"), "bad") + " " : "") + (s.away_count ? `<span class="tag" title="${esc(t("Times the student left the test page"))}">↗ ${s.away_count}</span> ` : "") + (s.extra_min ? tag("+" + s.extra_min) : "");
      k.el.classList.toggle("alert", !!(s.away || !s.online || (r.t.camera === "required" && !s.cam))); k.el.classList.toggle("hand", s.hand);
      e("[data-ft=hear]").hidden = !live || !s.mic; e("[data-ft=say1]").hidden = !live;
    }
    async function still(k) {
      if (k.state === "live" || !k.s.frame_at || k.frameAt === k.s.frame_at) return;
      const f = k.s.frame_at, x = await send(`${API}/api${base}/students/${k.id}/frame`, {headers: {Authorization: "Bearer " + S.token}}); if (!x.ok || !r.live) return;
      const u = URL.createObjectURL(await x.blob()), old = k.url; k.url = u; k.frameAt = f; k.el.querySelector("img").src = u; if (old) URL.revokeObjectURL(old); paint(k);
    }
    async function show(j) {
      setClock(j); r.t = j.test; r.ice = j.ice;
      const inside = j.students.filter(s => s.status === "in"), ids = new Set(inside.map(s => s.id));
      r.tiles.forEach((k, sid) => { if (!ids.has(sid)) { drop(k); k.el.remove(); r.tiles.delete(sid); } });
      for (const s of inside) { const k = r.tiles.get(s.id) || tile(s); k.s = s; paint(k); }
      const nb = q(".ft-nobody"); nb.hidden = !!inside.length; nb.textContent = t(!j.students.length ? "No student has access to this test yet. An admin gives it." : "Nobody is in the test area now. Students appear here when they enter.");
      q(".ft-net").textContent = t("{a} inside · {b} finished · {c} with access").replace("{a}", inside.length).replace("{b}", j.students.filter(s => s.status === "finished").length).replace("{c}", j.students.length);
      const late = r.t.late_min && j.now > r.t.starts_at + r.t.late_min * 60, over = r.t.phase === "over";
      const html = j.students.filter(s => s.status !== "in").map(s => `<div class="cl"><span dir="auto">${esc(s.full_name)}</span><span>${s.status === "allowed" ? tag(t(s.entered_at ? "Outside" : "Not here yet"), "warn") : ftTag(FT_ST[s.status])} ${over || (s.status === "allowed" && (!late || s.late_ok || s.entered_at)) ? "" : `<button class="btn sm" data-ft="let" data-s="${s.id}">${t(s.status === "allowed" ? "Let in late" : "Let back in")}</button>`}</span></div>`).join("");
      if (r.rest !== html) { r.rest = html; q(".ft-rest").innerHTML = html ? `<h2>${t("Not in the test area")}</h2>${html}` : ""; }
      const to = $("#ft_to"), opts = j.students.map(s => s.id + s.full_name).join(); if (r.opts !== opts) { r.opts = opts; const v = to.value; to.innerHTML = `<option value="">${t("To everyone")}</option>` + j.students.map(s => `<option value="${s.id}">${esc(s.full_name)}</option>`).join(""); to.value = v; }
      j.events.forEach(e => { r.lastEvent = Math.max(r.lastEvent, e.id); q(".ft-log").insertAdjacentHTML("afterbegin", `<li class="${FT_WARN.includes(e.kind) ? "w" : ""}"><bdi dir="ltr">${esc(fmtTime(e.at).slice(11))}</bdi> ${ftEvent(e)}</li>`); });
      const w = r.primed && j.events.filter(e => FT_WARN.includes(e.kind) || e.kind === "hand").pop(); if (w) { const x = document.createElement("i"); x.innerHTML = ftEvent(w); say(x.textContent, w.kind === "hand" ? "warn" : "err", 10000); }
      const nm = j.messages.filter(m => !m.from_staff).pop(); if (nm && r.primed && q(".ft-chat").hidden) say(`${nm.student || ""}: ${nm.body}`, "warn", 12000);
      addMsgs(j.messages, m => ({me: !!m.from_staff, who: m.from_staff ? `${m.author || t("Invigilator")} → ${m.student || t("everyone")}` : m.student || ""}));
      r.primed = true;
      q("[data-ft=end]").hidden = !["running"].includes(r.t.phase); q("[data-ft=time]").hidden = ["handin", "over"].includes(r.t.phase);
      if (r.t.camera !== "off") { await Promise.all(j.signals.filter(x => x.kind === "offer").map(x => onOffer(x).catch(e => console.warn("camera link", e)))); await Promise.all([...r.tiles.values()].map(k => link(k, k.s))); }
      await Promise.all([...r.tiles.values()].map(k => still(k).catch(() => {})));
    }
    r.failed = () => { q(".ft-net").textContent = t("No connection. Trying again…"); };
    let first = j0;
    loop(async () => { const j = first || await api(`${base}/monitor?peer=${encodeURIComponent(peer)}&after=${r.after || 0}&after_event=${r.lastEvent}`); first = null; if (r.live) await show(j); },
      () => [...r.tiles.values()].some(k => k.state === "ask" && Date.now() - k.askAt < 12000) ? 1200 : 3000);
    every(500, () => { if (!r.t) return; const k = r.t, n = now(), c = q(".ft-clock"), at = n < k.starts_at * 1000 ? ["Starts in", k.starts_at] : n < k.ends_at * 1000 ? ["Time remaining", k.ends_at] : n < k.closes_at * 1000 ? ["Handing in. Closes in", k.closes_at] : ["The test is over", 0];
      c.querySelector("small").textContent = t(at[0]); c.querySelector("b").textContent = at[1] ? ftLeft(at[1] * 1000 - n) : "00:00"; c.classList.toggle("low", at[1] === k.ends_at && k.ends_at * 1000 - n < 300000); });
    listen(window, "beforeunload", e => { if (r.t && ["running", "handin"].includes(r.t.phase)) { e.preventDefault(); e.returnValue = ""; } });
    const nameOf = d => (r.tiles.get(+d.s) || {s: {}}).s.full_name || "";
    async function talk(who) {
      if (r.talk === who) r.talk = null;
      else { if (!r.mic) { try { r.mic = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true}}); } catch (_) { throw new Error(t("The microphone is blocked. Allow it for this site in the browser's settings.")); } if (!r.live) return r.mic.getTracks().forEach(x => x.stop()); } r.talk = who; }
      r.tiles.forEach(voice);
      q("[data-ft=talk]").setAttribute("aria-pressed", r.talk === "all"); r.tiles.forEach(k => k.el.querySelector("[data-ft=say1]").setAttribute("aria-pressed", r.talk === k.id));
      if (r.talk) say(t(r.talk === "all" ? "Your microphone is on. Students with a live picture hear you. Press again to stop." : "Your microphone is on for this student only. Press again to stop."), "ok", 6000);
      else { r.mic.getTracks().forEach(x => x.stop()); r.mic = null; }
    }
    const addTime = async (title, url, body) => { const v = await ui.form(title, [{id: "m", label: t("Minutes to add"), type: "number", required: true, min: 1, max: 120, value: 5}], {okText: t("Add time")}); if (!v || !r.live) return; await api(url, "POST", {...body, minutes: +v.m}); r.poke(); };
    q(".ft-cf").onsubmit = async e => { e.preventDefault(); const v = val("ft_msg"); if (!v) return; try { await api(base + "/messages", "POST", {body: v, student_id: +$("#ft_to").value || null}); if (r.live) { $("#ft_msg").value = ""; r.poke(); } } catch (x) { if (r.live) say(x.message, "err"); } };
    r.on = {chat: toggleChat, talk: () => talk("all"), say1: d => talk(+d.s),
      x: async () => { if (r.t && r.t.phase === "running" && !await ui.confirm(t("Leave while the test is running? Students stay in the test, but you no longer see them."), {okText: t("Leave the room")})) return; leave(); },
      end: async () => { if (!await ui.confirm(t("End the test for everyone now? Students get {n} minutes to press Submit.").replace("{n}", r.t.handin_min), {danger: true, okText: t("End the test")}) || !r.live) return; await api(base + "/end", "POST"); r.poke(); },
      time: () => addTime(t("Add time for everyone"), base + "/add-time", {}), time1: d => addTime(`${t("Add time")}: ${nameOf(d)}`, `${base}/students/${d.s}/action`, {action: "add_time"}),
      to: d => { if (q(".ft-chat").hidden) toggleChat(); $("#ft_to").value = d.s; $("#ft_msg").focus(); },
      handdown: async d => { await api(`${base}/students/${d.s}/action`, "POST", {action: "hand_down"}); r.poke(); },
      big: (d, b) => { const k = r.tiles.get(+d.s), on = !k.el.classList.contains("big"); r.tiles.forEach(z => { z.el.classList.remove("big"); z.el.querySelector("[data-ft=big]").textContent = t("Enlarge"); }); k.el.classList.toggle("big", on); b.textContent = t(on ? "Make smaller" : "Enlarge"); },
      hear: (d, b) => { const v = r.tiles.get(+d.s).el.querySelector("video"), on = v.muted; r.tiles.forEach(z => { z.el.querySelector("video").muted = true; z.el.querySelector("[data-ft=hear]").setAttribute("aria-pressed", "false"); }); v.muted = !on; b.setAttribute("aria-pressed", on); },
      rm: async d => { const why = await ui.ask(`${t("Remove from the test")}: ${nameOf(d)}`, {label: t("Reason"), required: true, danger: true, okText: t("Remove")}); if (!why || !r.live) return; await api(`${base}/students/${d.s}/action`, "POST", {action: "remove", reason: why}); r.poke(); },
      let: async d => { await api(`${base}/students/${d.s}/action`, "POST", {action: "allow"}); r.poke(); }};
  }
  return {check, watch, close, get room() { return R; }};
})();
window.FT = FT;
