/* v0.8.70: Office. Admin chats (teachers can be added), tasks with superadmin approval, the office documents library, the activity record,
   and the switch for pop-up notifications on this phone or computer (PUSH, also shown in the bell for everyone).
   Parts (sub-tabs): Chats · Tasks · Approvals (superadmin) · Files · Activity (admins).
   Every file sent in a chat or on a task must be given a name; the server files it in Office -> Files with a number (DOC-2026-0001).
   An open chat checks for new messages every 5 seconds while it is on screen and redraws only the message list.
   Loaded after learning.js (tag, viewFile, download, apiForm, DO) and index.html (api, t, esc, $, render, tabs, flash, ui, fmtTime, mvToday). */
const OF = {tab: "chats", thread: null, sig: null, data: null, reply: null, older: null, timer: null, all: false,
            task: null, tv: null, ts: "active", tq: "", fq: "", ffrom: "", fto: "", fdel: false, people: null};
const OF_ACCEPT = ".pdf,.jpg,.jpeg,.png,.docx,.pptx,.xlsx,.mp3,.m4a,.mp4";
const ofTime = s => {
  if (!s) return "";
  const mv = new Date(Date.parse(s.replace(" ", "T") + "Z") + 5 * 3600e3).toISOString(), day = mv.slice(0, 10), hm = mv.slice(11, 16);
  return `<bdi dir="ltr">${day === mvToday() ? hm : day.slice(8, 10) + "/" + day.slice(5, 7) + " " + hm}</bdi>`;
};
const ofLinks = s => esc(s).replace(/https?:\/\/[^\s<]+/g, u => `<a href="${u}" target="_blank" rel="noopener noreferrer">${u}</a>`);
const ofSize = b => !b ? "" : b > 1048576 ? (b / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(b / 1024)) + " KB";
const ofStem = n => String(n || "").replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ").trim();
const OF_ST = {open: ["Open", ""], in_progress: ["In progress", ""], submitted: ["Waiting for approval", "warn"], returned: ["Sent back", "warn"],
               approved: ["Approved", "ok"], done: ["Done", "ok"], cancelled: ["Cancelled", ""], rejected: ["Declined", ""]};
const ofStatus = s => tag(t(OF_ST[s] ? OF_ST[s][0] : s), OF_ST[s] ? OF_ST[s][1] : "");
const ofPrio = p => p === "urgent" ? tag(t("Urgent"), "warn") : p === "high" ? tag(t("High priority"), "warn") : p === "low" ? tag(t("Low priority")) : "";
const ofCss = document.createElement("style");
ofCss.textContent = `.ofgrid{display:grid;grid-template-columns:minmax(15rem,20rem) 1fr;gap:1rem;align-items:start}
.ofl{list-style:none;margin:0;padding:0}.ofl li button{display:block;width:100%;text-align:start;background:none;border:0;border-bottom:1px solid var(--line);padding:.65rem .5rem;cursor:pointer;font:inherit;color:inherit;min-height:44px}
.ofl li button[aria-current=true]{background:var(--mist)}.ofl .un{font-weight:700}.ofl small{display:block;color:#51696e;font-weight:400;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ofl .cnt{float:inline-end;background:var(--coral);color:#fff;border-radius:10px;font-size:.75rem;padding:0 .45rem;font-weight:700}
.ofsys{align-self:center;text-align:center;color:#51696e;font-size:.85rem;max-width:92%}.ofsys a{color:var(--lagoon)}
@media (min-width:881px){.ofback{display:none}}
.ofdoc{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center;border:1px solid var(--line);border-radius:10px;padding:.45rem .6rem;margin:.35rem 0;background:#fff}
.ofdoc b{flex:1 1 12rem}.oftask{display:block;width:100%;text-align:start;background:#fff;border:1px solid var(--line);border-radius:10px;padding:.7rem;margin:.4rem 0;cursor:pointer;font:inherit;color:inherit}
.oftask.od{border-inline-start:4px solid var(--coral)}.oftl{list-style:none;padding:0;margin:0}.oftl li{border-inline-start:3px solid var(--line);padding:.3rem .7rem;margin:.2rem 0}
.ofno{white-space:nowrap}.ofpush{display:flex;gap:.5rem;align-items:center;flex-wrap:wrap}
@media (max-width:880px){.ofgrid{grid-template-columns:1fr}.ofgrid.open .ofside{display:none}.ofgrid:not(.open) .ofmain{display:none}}`;
document.head.appendChild(ofCss);

/* ---------------- pop-up notifications on this device ---------------- */
const PUSH = (() => {
  const b64 = s => { const p = "=".repeat((4 - s.length % 4) % 4), raw = atob((s + p).replace(/-/g, "+").replace(/_/g, "/")); return Uint8Array.from(raw, c => c.charCodeAt(0)); };
  const iOS = () => /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  const standalone = () => matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
  const supported = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window && !API;
  async function sub() { try { const r = await navigator.serviceWorker.ready; return await r.pushManager.getSubscription(); } catch (_) { return null; } }
  async function state() {
    if (!supported()) return iOS() && !standalone() ? "ios" : "no";
    if (Notification.permission === "denied") return "blocked";
    return (await sub()) && Notification.permission === "granted" ? "on" : "off";
  }
  async function turnOn() {
    const k = await api("/push/key");
    if (!k.enabled) throw new Error(t("Pop-up notifications are turned off for the portal (Settings → Notifications)."));
    const p = await Notification.requestPermission();
    if (p !== "granted") throw new Error(t("Notifications were not allowed. Allow them for this site in the browser's settings, then try again."));
    const r = await navigator.serviceWorker.ready;
    let s = await r.pushManager.getSubscription();
    if (s && s.options && s.options.applicationServerKey) {
      const have = btoa(String.fromCharCode(...new Uint8Array(s.options.applicationServerKey))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
      if (have !== k.public_key) { await s.unsubscribe(); s = null; }
    }
    if (!s) s = await r.pushManager.subscribe({userVisibleOnly: true, applicationServerKey: b64(k.public_key)});
    await api("/push/subscribe", "POST", {...s.toJSON(), device: navigator.userAgent.slice(0, 160)});
    await api("/push/test", "POST");
  }
  async function turnOff() {
    const s = await sub(); if (!s) return;
    try { await api("/push/unsubscribe", "POST", {endpoint: s.endpoint}); } catch (_) {}
    await s.unsubscribe();
  }
  // a signed-in person whose device is already on: tell the server again (another person may have used this phone before)
  async function refresh() { try { if (Notification.permission === "granted") { const s = await sub(); if (s) await api("/push/subscribe", "POST", {...s.toJSON(), device: navigator.userAgent.slice(0, 160)}); } } catch (_) {} }
  // the next person on this device must not get the last person's pop-ups
  async function forget(token) {
    try { const s = await sub(); if (s && token) fetch(API + "/api/push/unsubscribe", {method: "POST", keepalive: true, headers: {Authorization: "Bearer " + token, "Content-Type": "application/json"}, body: JSON.stringify({endpoint: s.endpoint})}).catch(() => {}); } catch (_) {}
  }
  async function html() {
    const st = await state();
    const txt = {on: "Pop-up notifications are ON on this device.", off: "Get a pop-up on this phone or computer for new messages, tasks and approvals.",
      blocked: "Notifications are blocked for this site. Allow them in the browser's site settings, then reload.",
      ios: "On iPhone: tap Share → Add to Home Screen, open the portal from the new icon, then turn notifications on there.",
      no: "This browser cannot show pop-up notifications."}[st];
    const btn = st === "on" ? `<button type="button" class="btn sm alt" data-do="pushOff">${esc(t("Turn off on this device"))}</button><button type="button" class="btn sm alt" data-do="pushTest">${esc(t("Send a test"))}</button>`
      : st === "off" ? `<button type="button" class="btn sm" data-do="pushOn">${esc(t("Turn on phone notifications"))}</button>` : "";
    const dnd = st === "on" || st === "off" ? `<button type="button" class="btn sm alt" data-do="pushDnd">${esc(t("Let urgent alerts through Do Not Disturb"))}</button>` : "";
    return `<div class="ofpush">${st === "on" ? tag(t("On"), "ok") : ""}<span class="hint">${esc(t(txt))}</span>${btn}${dnd}</div>`;
  }
  return {state, turnOn, turnOff, refresh, forget, html, supported};
})();
DO.pushOn = async () => { try { await PUSH.turnOn(); flash(t("Notifications are on. A test message was sent."), true); } catch (x) { flash(x.message, false); } };
DO.pushOff = async () => { await PUSH.turnOff(); flash(t("Pop-up notifications are off on this device."), true); };
// v0.8.70: no website can override Do Not Disturb by itself; each person lets the portal through once, on each phone. Steps for this device.
const PUSH_DND = () => {
  const ua = navigator.userAgent, ios = /iPhone|iPad|iPod/.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  const samsung = /SamsungBrowser|SM-[A-Z0-9]/.test(ua), android = /Android/.test(ua), mac = /Macintosh/.test(ua) && !ios, win = /Windows/.test(ua);
  const app = (S.info && S.info.academy_name) || t("app"), installed = matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
  const steps = ios ? [
      t("Open Settings → Focus → Do Not Disturb."), t("Under Allow Notifications, tap Apps, then Add."),
      t("Choose {app} (the portal's Home Screen icon) and tap Done.").replace("{app}", app),
      t("Do the same for any other Focus you use (Sleep, Work), if you want urgent alerts there too.")]
    : samsung ? [t("Open Settings → Notifications → Do not disturb."), t("Tap App notifications (or Apps), then Add apps."),
      installed ? t("Choose {app} and turn it on.").replace("{app}", app) : t("Choose the browser you use for the portal (for example Chrome). Better: install the portal first (Install app in the menu), then choose {app}.").replace("{app}", app)]
    : android ? [t("Open Settings → Notifications → Do Not Disturb (on some phones: Settings → Sound → Do Not Disturb)."), t("Tap Apps, then Add apps."),
      installed ? t("Choose {app} and allow all its notifications.").replace("{app}", app) : t("Choose the browser you use for the portal (for example Chrome). Better: install the portal first (Install app in the menu), then choose {app}.").replace("{app}", app)]
    : mac ? [t("Open System Settings → Focus → Do Not Disturb."), t("Under Allowed Notifications, add your browser (or the installed portal app).")]
    : win ? [t("Open Settings → System → Notifications → Do not disturb (or Focus) → Set priority notifications."), t("Under Apps, add your browser (or the installed portal app).")]
    : [t("In your device's Do Not Disturb settings, allow notifications from this browser or the installed portal app.")];
  return `<p class="hint">${esc(t("No website can switch off Do Not Disturb by itself, but you can let the portal through on this device, once. After that, the portal's pop-ups reach you during Do Not Disturb, and urgent alerts also stay on screen until you tap them. You can undo it whenever you like."))}</p>`
    + `<ol>${steps.map(x => `<li>${esc(x)}</li>`).join("")}</ol>`
    + `<p class="hint">${esc(t("Then turn on Do Not Disturb and press the button below. If the test pops up, you are ready."))}</p>`
    + `<p><button type="button" class="btn" id="pushUrgentTest">${esc(t("Send me an urgent test"))}</button></p>`;
};
DO.pushDnd = async () => {
  const p = ui.show(t("Let urgent alerts through Do Not Disturb"), PUSH_DND());
  setTimeout(() => { const b = document.getElementById("pushUrgentTest"); if (b) b.onclick = async () => {
    b.disabled = true; try { await api("/push/test", "POST", {urgent: true}); b.textContent = t("Sent. Check your phone."); } catch (x) { b.textContent = x.message; } }; }, 50);
  await p; return false;
};
DO.pushTest = async () => { await api("/push/test", "POST"); flash(t("A test notification was sent."), true); return false; };
(() => {   // sign-out forgets this device for that person; a new sign-in re-registers it if the browser still allows it
  const so = window.signout;
  if (typeof so === "function") window.signout = function () { PUSH.forget(S && S.token); return so.apply(this, arguments); };
  let last = null;
  setInterval(() => {
    if (!(S && S.token && S.user)) return;
    if (S.user.id !== last) { last = S.user.id; PUSH.refresh(); }
    const p = window.__pendingLink;   // a tapped pop-up for another tab (fees:12, assignments:4): open it once the person is signed in
    if (p && window.openNoteLink && S.shown) { window.__pendingLink = null; window.openNoteLink(p); }
  }, 1500);
  if ("serviceWorker" in navigator) navigator.serviceWorker.addEventListener("message", e => {   // a tapped pop-up while the portal is open
    if (e.data && e.data.type === "open-link" && window.openNoteLink) window.openNoteLink(e.data.link);
  });
  const n = new URLSearchParams(location.search).get("n");   // a tapped pop-up opened the portal: /?n=office:c12#office
  if (n) { window.__pendingLink = n; try { history.replaceState(history.state, "", location.pathname + location.hash); } catch (_) {} }
})();

/* ---------------- chats ---------------- */
async function ofPeople() { if (!OF.people) OF.people = (await api("/office/people")).people; return OF.people; }
const ofWho = m => `<b>${esc(m.author || "")}</b>${m.author_role === "teacher" ? " " + tag(t("teacher")) : m.author_super ? " " + tag(t("Superadmin"), "ok") : ""}`;
function ofDoc(d, small) {
  if (!d) return "";
  if (d.deleted_at) return `<div class="ofdoc"><span class="hint">📎 ${esc(d.doc_no)} ${esc(d.title)} · ${esc(t("deleted"))}</span></div>`;
  return `<div class="ofdoc"><b>📎 <bdi>${esc(d.doc_no)}</bdi> · <span dir="auto">${esc(d.title)}</span></b><span class="hint">${esc(d.file_name || "")}${d.size_bytes ? " · " + ofSize(d.size_bytes) : ""}</span>`
    + `<button type="button" class="btn sm" data-do="ofDocView" data-id="${d.id}" data-name="${esc(d.doc_no + " " + d.title)}">${esc(t("View"))}</button>`
    + `<button type="button" class="btn sm alt" data-do="ofDocGet" data-id="${d.id}" data-name="${esc(d.doc_no + " " + d.title)}">${esc(t("download"))}</button></div>`;
}
function ofMsg(m) {
  if (m.kind === "system") return `<li class="ofsys" id="ofm${m.id}">${esc(m.body || "")}${m.task_id ? ` · <a href="#office" data-do="ofOpenTask" data-id="${m.task_id}">${esc(m.task_no || t("Open task"))}</a>` : ""} · ${ofTime(m.created_at)}</li>`;
  if (m.deleted_at) return `<li class="srm sr-del" id="ofm${m.id}"><span class="hint">${esc(t("Message removed"))} · ${ofTime(m.created_at)}</span></li>`;
  const quote = m.reply_to ? `<div class="srq">${m.reply_body == null ? `<span class="hint">${esc(t("Message removed"))}</span>` : `<b>${esc(m.reply_author || "")}</b> ${esc(m.reply_body)}`}</div>` : "";
  const act = [OF.data && OF.data.thread.can_post ? `<button type="button" data-do="ofReply" data-id="${m.id}">${esc(t("Reply"))}</button>` : "",
    m.can_edit ? `<button type="button" data-do="ofEdit" data-id="${m.id}">${esc(t("edit"))}</button>` : "",
    m.can_delete ? `<button type="button" class="dg" data-do="ofDel" data-id="${m.id}" data-own="${m.mine ? 1 : 0}">${esc(t("delete"))}</button>` : ""].join("");
  return `<li class="srm${m.mine ? " sr-me" : ""}" id="ofm${m.id}"><div class="srh">${ofWho(m)}${m.urgent ? " " + tag(t("URGENT"), "warn") : ""} <span class="hint">${ofTime(m.created_at)}${m.edited_at ? " · " + esc(t("edited")) : ""}</span></div>${quote}`
    + `${m.body ? `<div class="srb" dir="auto">${ofLinks(m.body)}</div>` : ""}${ofDoc(m.doc)}<div class="sra">${act}</div></li>`;
}
const ofMsgList = j => (OF.older || []).concat(j.messages).map(ofMsg).join("") || `<li class="hint">${esc(t("No messages yet. Say hello."))}</li>`;
function ofPaint(j, toBottom) {
  OF.data = j; OF.sig = j.signature;
  const box = $("#of_msgs"); if (!box) return;
  const stay = toBottom || box.scrollHeight - box.scrollTop - box.clientHeight < 80, y = box.scrollTop;
  box.innerHTML = ofMsgList(j); box.scrollTop = stay ? box.scrollHeight : y;
}
async function ofPoll(force) {
  if (S.view !== "office" || OF.tab !== "chats" || !OF.thread || !S.token || (!force && document.visibilityState === "hidden")) return;
  try { const j = await api(`/office/threads/${OF.thread}/messages`); if (force || j.signature !== OF.sig) { ofPaint(j, force); staleBadges(); } } catch (_) {}
}
if (!OF.timer) OF.timer = setInterval(() => ofPoll(false), 5000);
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") ofPoll(false); });

const ofReplyBar = () => { const m = OF.reply && OF.data && (OF.older || []).concat(OF.data.messages).find(x => x.id === OF.reply);
  return m ? `<div class="srq rowflex"><span>${esc(t("Replying to"))} <b>${esc(m.author)}</b>: ${esc((m.body || (m.doc && m.doc.title) || "").slice(0, 100))}</span><button type="button" class="btn sm alt" data-do="ofNoReply">${esc(t("cancel"))}</button></div>` : ""; };

async function ofChatPane() {
  if (!OF.thread) return `<div class="panel"><p class="hint">${esc(t("Choose a conversation, or start a new one."))}</p></div>`;
  let j; try { j = await api(`/office/threads/${OF.thread}/messages`); } catch (x) { OF.thread = null; return `<div class="panel"><p class="msg err">${esc(x.message)}</p></div>`; }
  OF.data = j; OF.sig = j.signature; const th = j.thread;
  mount(() => {
    const box = $("#of_msgs"); if (box) box.scrollTop = box.scrollHeight;
    const f = $("#of_f"), ta = $("#of_text"), fi = $("#of_file"), nm = $("#of_docname"), nw = $("#of_docwrap");
    if (!f) return;
    ta.addEventListener("keydown", e => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); f.requestSubmit(); } });
    fi.onchange = () => { const file = fi.files[0]; nw.hidden = !file; if (file && !nm.value) nm.value = ofStem(file.name); if (file) nm.focus(); };
    f.onsubmit = async e => {
      e.preventDefault(); if (f.getAttribute("aria-busy") === "true") return;
      const b = f.querySelector("button[type=submit]"), file = fi.files[0];
      if (file && !nm.value.trim()) { showErr(f, t("Give the document a name, so it can be found later in Office → Files")); nm.focus(); return; }
      const ug = $("#of_urgent"), urgent = !!(ug && ug.checked);
      if (urgent && !await ui.confirm(t("Send this as an URGENT alert? Everyone in this conversation gets a pop-up that stays on screen, even if they muted it."), {okText: t("Send urgent alert"), danger: true})) return;
      busy(b, true); f.setAttribute("aria-busy", "true");
      try {
        if (file) { const fd = new FormData(); if (urgent) fd.append("urgent", "1"); fd.append("body", ta.value); fd.append("file", file); fd.append("doc_title", nm.value.trim()); if (OF.reply) fd.append("reply_to", OF.reply);
          const r = await apiForm(`/office/threads/${OF.thread}/messages`, fd); flash(t("Saved in Office → Files as") + " " + r.doc_no, true); }
        else await api(`/office/threads/${OF.thread}/messages`, "POST", {body: ta.value, reply_to: OF.reply || undefined, urgent});
        if (ug) ug.checked = false;
        ta.value = ""; fi.value = ""; nm.value = ""; nw.hidden = true; OF.reply = null; $("#of_rbar").innerHTML = "";
        document.querySelectorAll("#main [data-err]").forEach(x => x.remove());
        await ofPoll(true); ta.focus();
      } catch (x) { showErr(f, x.message); }
      finally { busy(b, false); f.removeAttribute("aria-busy"); }
    };
  });
  const members = th.kind === "admins" ? t("All admins") : th.members.map(m => esc(m.full_name) + (m.role === "teacher" ? " (" + esc(t("teacher")) + ")" : "")).join(", ");
  const tools = [`<button type="button" class="btn sm alt ofback" data-do="ofBack">${esc(t("back"))}</button>`,
    th.member ? `<button type="button" class="btn sm alt" data-do="ofMute" data-on="${th.muted ? 0 : 1}">${esc(t(th.muted ? "Unmute" : "Mute"))}</button>` : "",
    th.can_manage ? `<button type="button" class="btn sm alt" data-do="ofAddPeople">${esc(t("Add people"))}</button><button type="button" class="btn sm alt" data-do="ofRename">${esc(t("Rename"))}</button><button type="button" class="btn sm alt" data-do="ofArchive" data-on="${th.archived ? 0 : 1}">${esc(t(th.archived ? "Reopen group" : "Close group"))}</button>` : "",
    th.kind === "group" && th.member ? `<button type="button" class="btn sm alt" data-do="ofLeave">${esc(t("Leave"))}</button>` : "",
    S.user.role === "admin" && th.can_post ? `<button type="button" class="btn sm" data-do="ofNewTask" data-thread="${th.id}">${esc(t("New task here"))}</button>` : ""].join("");
  const composer = th.can_post ? `<form id="of_f" class="srf"><div id="of_rbar">${ofReplyBar()}</div>
    <label for="of_text" class="sr-only">${esc(t("Message"))}</label><textarea id="of_text" rows="2" maxlength="4000" dir="auto" placeholder="${esc(t("Write a message… (Ctrl+Enter sends)"))}"></textarea>
    <div class="rowflex"><label class="inl">${esc(t("Attach a document"))} <input id="of_file" type="file" accept="${OF_ACCEPT}"></label>${OF.canUrgent ? `<label class="inl"><input type="checkbox" id="of_urgent"> ${esc(t("Urgent alert"))}</label>` : ""}<button type="submit" class="btn">${esc(t("Send"))}</button></div>
    <div id="of_docwrap" hidden><label>${esc(t("Document name (required)"))}<input id="of_docname" maxlength="120" dir="auto" placeholder="${esc(t("For example: Exam timetable December 2026"))}"></label>
    <p class="hint m0">${esc(t("The document is saved in Office → Files with a number, so it can be found, viewed and downloaded later."))}</p></div></form>`
    : `<p class="hint">${esc(t(th.archived ? "This group is closed." : th.member ? "You cannot write here." : "You are reading this as the superadmin. Only members can write."))}</p>`;
  return `<div class="panel"><div class="rowflex"><h2 class="m0" style="flex:1" dir="auto">${esc(th.name)} ${th.archived ? tag(t("Closed")) : ""}${th.muted ? " " + tag(t("Muted")) : ""}</h2></div>
    <p class="hint m0">${members}</p><div class="rowflex">${tools}</div>
    <p class="m0"><button type="button" class="btn sm alt" id="of_more" data-do="ofOlder"${j.more ? "" : " hidden"}>${esc(t("Older messages"))}</button></p>
    <ul class="srl" id="of_msgs" aria-live="polite" aria-relevant="additions" aria-label="${esc(t("Messages"))}">${ofMsgList(j)}</ul>${composer}</div>`;
}
async function ofChats() {
  const j = await api("/office/threads" + (OF.all ? "?all=1&archived=1" : ""));
  const list = j.threads.map(x => `<li><button type="button" data-do="ofOpen" data-id="${x.id}" aria-current="${x.id === OF.thread}" class="${x.unread ? "un" : ""}">`
    + `${x.unread ? `<span class="cnt">${x.unread}</span>` : ""}<span dir="auto">${esc(x.kind === "admins" ? t("Admins") : x.name)}</span>${x.kind === "group" ? " " + tag(t("Group")) : ""}${x.muted ? " 🔕" : ""}${x.archived ? " " + tag(t("Closed")) : ""}${!x.member ? " " + tag(t("not a member")) : ""}`
    + `<small dir="auto">${esc(x.preview || "")}</small><small>${ofTime(x.last_at)}</small></button></li>`).join("") || `<li class="hint">${esc(t("No conversations yet."))}</li>`;
  const side = `<div class="panel ofside"><div class="rowflex"><button type="button" class="btn" data-do="ofNewChat">${esc(t(j.can_create ? "New chat" : "Message an admin"))}</button></div>
    ${j.is_super ? `<label class="inl"><input type="checkbox" id="of_all" ${OF.all ? "checked" : ""}> ${esc(t("Show every conversation (superadmin)"))}</label>` : ""}
    <ul class="ofl">${list}</ul></div>`;
  mount(() => { const a = $("#of_all"); if (a) a.onchange = () => { OF.all = a.checked; render(); }; });
  return `<div class="ofgrid${OF.thread ? " open" : ""}">${side}<div class="ofmain">${await ofChatPane()}</div></div>`;
}
DO.ofOpen = d => { OF.thread = +d.id; OF.older = null; OF.reply = null; render(); return false; };
DO.ofBack = () => { OF.thread = null; OF.older = null; render(); return false; };
DO.ofReply = d => { OF.reply = +d.id; const r = $("#of_rbar"); if (r) r.innerHTML = ofReplyBar(); const ta = $("#of_text"); if (ta) ta.focus(); return false; };
DO.ofNoReply = () => { OF.reply = null; const r = $("#of_rbar"); if (r) r.innerHTML = ""; return false; };
DO.ofOlder = async () => {
  const all = (OF.older || []).concat(OF.data.messages), first = all[0]; if (!first) return false;
  const j = await api(`/office/threads/${OF.thread}/messages?before=${first.id}&peek=1`), box = $("#of_msgs"), h = box.scrollHeight;
  OF.older = j.messages.concat(OF.older || []); box.innerHTML = ofMsgList(OF.data); box.scrollTop = box.scrollHeight - h; $("#of_more").hidden = !j.more; return false;
};
DO.ofEdit = async d => {
  const m = (OF.older || []).concat(OF.data.messages).find(x => x.id === +d.id); if (!m) return false;
  const v = await ui.ask(t("Edit message"), {label: t("Message"), multiline: true, value: m.body || "", required: !m.doc, maxlength: 4000});
  if (v == null) return false; await api(`/office/messages/${d.id}`, "PATCH", {body: v}); await ofPoll(true); return false;
};
DO.ofDel = async d => {
  if (!await ui.confirm(t(d.own === "1" ? "Delete this message? A document sent with it stays in Office → Files." : "Remove this person's message? The removal is recorded in the activity log."), {danger: true, okText: t("delete")})) return false;
  await api(`/office/messages/${d.id}`, "DELETE"); OF.older = OF.older && OF.older.map(m => m.id === +d.id ? {...m, deleted_at: "x", body: null, doc: null} : m); await ofPoll(true); return false;
};
DO.ofMute = async d => { await api(`/office/threads/${OF.thread}/mute`, "POST", {muted: d.on === "1"}); flash(t(d.on === "1" ? "Muted: no pop-ups from this conversation." : "Unmuted."), true); };
DO.ofLeave = async () => { if (!await ui.confirm(t("Leave this group? You will no longer see it."), {okText: t("Leave")})) return false; await api(`/office/threads/${OF.thread}/members/${S.user.id}`, "DELETE"); OF.thread = null; };
DO.ofRename = async () => { const v = await ui.ask(t("Rename group"), {label: t("Group name"), required: true, value: OF.data.thread.name, maxlength: 80}); if (v == null) return false; await api(`/office/threads/${OF.thread}`, "PATCH", {title: v}); };
DO.ofArchive = async d => { if (d.on === "1" && !await ui.confirm(t("Close this group? Nobody can write in it until it is reopened. Messages and documents stay."), {okText: t("Close group")})) return false; await api(`/office/threads/${OF.thread}`, "PATCH", {archived: d.on === "1"}); };
const ofPersonBoxes = (ps, skip = []) => ps.filter(p => p.id !== S.user.id && !skip.includes(p.id)).map(p => ({id: "p" + p.id, type: "checkbox", label: p.full_name + " · " + t(p.role === "admin" ? (p.is_super ? "Superadmin" : "admin") : "teacher")}));
const ofChosen = v => Object.keys(v).filter(k => /^p\d+$/.test(k) && v[k]).map(k => +k.slice(1));
DO.ofAddPeople = async () => {
  const ps = await ofPeople(), have = OF.data.thread.members.map(m => m.id), boxes = ofPersonBoxes(ps, have);
  if (!boxes.length) { flash(t("Everyone who can use the Office is already in this group."), true); return false; }
  const v = await ui.form(t("Add people"), boxes, {okText: t("Add"), validate: x => ofChosen(x).length ? null : t("Tick at least one person")});
  if (!v) return false; await api(`/office/threads/${OF.thread}/members`, "POST", {user_ids: ofChosen(v)}); flash(t("Added."), true); await ofPoll(true); return false;
};
DO.ofNewChat = async () => {
  const ps = await ofPeople();
  if (S.user.role !== "admin") {
    const v = await ui.form(t("Message an admin"), [{id: "who", label: t("Admin"), type: "select", required: true, options: [["", "—"], ...ps.map(p => [String(p.id), p.full_name])]}], {okText: t("Open chat")});
    if (!v || !v.who) return false;
    const r = await api("/office/threads", "POST", {kind: "direct", member_ids: [+v.who]}); OF.thread = r.id; OF.tab = "chats"; return;
  }
  const kind = await ui.form(t("New chat"), [{id: "kind", label: t("Kind"), type: "select", options: [["group", t("Group chat (several people, with a name)")], ["direct", t("Direct chat with one person")]]}], {okText: t("Next")});
  if (!kind) return false;
  if (kind.kind === "direct") {
    const v = await ui.form(t("Direct chat"), [{id: "who", label: t("Person"), type: "select", required: true, options: [["", "—"], ...ps.filter(p => p.id !== S.user.id).map(p => [String(p.id), p.full_name + " · " + t(p.role)])]}], {okText: t("Open chat")});
    if (!v || !v.who) return false;
    const r = await api("/office/threads", "POST", {kind: "direct", member_ids: [+v.who]}); OF.thread = r.id; return;
  }
  const v = await ui.form(t("New group chat"), [{id: "title", label: t("Group name"), required: true, maxlength: 80}, ...ofPersonBoxes(ps)],
    {okText: t("Create"), hint: t("Tick the admins and teachers to add. You can add more people later."), validate: x => ofChosen(x).length ? null : t("Tick at least one person")});
  if (!v) return false;
  const r = await api("/office/threads", "POST", {kind: "group", title: v.title, member_ids: ofChosen(v)}); OF.thread = r.id; flash(t("Group created."), true);
};

/* ---------------- documents ---------------- */
DO.ofDocView = async d => { await viewFile(`/office/docs/${d.id}/file`, d.name); return false; };
DO.ofDocGet = async d => { await download(`/office/docs/${d.id}/file?download=1`, d.name); return false; };
DO.ofDocRename = async d => { const v = await ui.ask(t("Rename document"), {label: t("Document name"), required: true, value: d.title, maxlength: 120}); if (v == null) return false; await api(`/office/docs/${d.id}`, "PATCH", {title: v}); flash(t("saved"), true); };
DO.ofDocDel = async d => { if (!await ui.confirm(t("Delete this document? The file is removed for everyone. Its number, name and history stay in the record."), {danger: true, details: [d.name]})) return false; await api(`/office/docs/${d.id}`, "DELETE"); };
DO.ofDocInfo = async d => {
  const j = await api(`/office/docs/${d.id}`), x = j.doc;
  const rows = j.history.map(h => `<li>${ofTime(h.at)} · <b>${esc(h.full_name || "")}</b> · ${esc(h.detail || "")}</li>`).join("");
  await ui.show(x.doc_no + " · " + x.title, `<p><b>${esc(t("File"))}:</b> <bdi>${esc(x.file_name)}</bdi> · ${ofSize(x.size_bytes)}<br><b>${esc(t("Sent by"))}:</b> ${esc(x.uploader || "")} · ${ofTime(x.created_at)}<br><b>${esc(t("Where"))}:</b> ${esc(x.where)}<br><b>${esc(t("Opened"))}:</b> ${x.opens}</p>`
    + (rows ? `<h3>${esc(t("History"))}</h3><ul class="plain">${rows}</ul>` : ""));
  return false;
};
DO.ofDocUpload = async () => {
  const v = await ui.form(t("Add a document to Files"), [{id: "file", label: t("File"), type: "file", accept: OF_ACCEPT, required: true}, {id: "title", label: t("Document name (required)"), required: true, maxlength: 120}], {okText: t("Save")});
  if (!v) return false;
  const fd = new FormData(); fd.append("file", v.file); fd.append("title", v.title);
  const r = await apiForm("/office/docs", fd); flash(t("Saved as") + " " + r.doc_no, true);
};
async function ofFiles() {
  const q = new URLSearchParams(); if (OF.fq) q.set("q", OF.fq); if (OF.ffrom) q.set("from", OF.ffrom); if (OF.fto) q.set("to", OF.fto); if (OF.fdel) q.set("deleted", "1");
  const j = await api("/office/docs" + (q.toString() ? "?" + q : ""));
  mount(() => { const f = $("#off_f"); if (f) f.onsubmit = e => { e.preventDefault(); OF.fq = val("off_q"); OF.ffrom = val("off_from"); OF.fto = val("off_to"); const dl = $("#off_del"); OF.fdel = !!(dl && dl.checked); render(); }; });
  const row = x => `<tr><td data-label="${esc(t("No."))}"><bdi class="ofno">${esc(x.doc_no)}</bdi></td><td data-label="${esc(t("Name"))}"><b dir="auto">${esc(x.title)}</b>${x.deleted_at ? " " + tag(t("deleted")) : ""}<br><span class="hint"><bdi>${esc(x.file_name)}</bdi> · ${ofSize(x.size_bytes)}</span></td>`
    + `<td data-label="${esc(t("Where"))}" dir="auto">${esc(x.where)}</td><td data-label="${esc(t("Sent by"))}">${esc(x.uploader || "")}<br><span class="hint">${ofTime(x.created_at)}</span></td><td data-label="${esc(t("Opened"))}">${x.opens}</td>`
    + `<td><div class="rowflex">${x.deleted_at ? "" : `<button type="button" class="btn sm" data-do="ofDocView" data-id="${x.id}" data-name="${esc(x.doc_no + " " + x.title)}">${esc(t("View"))}</button><button type="button" class="btn sm alt" data-do="ofDocGet" data-id="${x.id}" data-name="${esc(x.doc_no + " " + x.title)}">${esc(t("download"))}</button>`}`
    + `<button type="button" class="btn sm alt" data-do="ofDocInfo" data-id="${x.id}">${esc(t("Details"))}</button>${x.can_rename ? `<button type="button" class="btn sm alt" data-do="ofDocRename" data-id="${x.id}" data-title="${esc(x.title)}">${esc(t("Rename"))}</button>` : ""}`
    + `${x.can_delete ? `<button type="button" class="btn sm danger" data-do="ofDocDel" data-id="${x.id}" data-name="${esc(x.doc_no + " " + x.title)}">${esc(t("delete"))}</button>` : ""}</div></td></tr>`;
  return `<div class="panel"><p class="hint">${esc(t(S.user.role === "admin" ? "Every document sent in an Office chat or on a task is kept here with its number and name. Every admin can see this list; each view and download is recorded." : "Documents from your Office chats and tasks."))}</p>
    <form id="off_f" class="rowflex"><label>${esc(t("search"))}<input id="off_q" value="${esc(OF.fq)}" placeholder="${esc(t("Number, name or file name"))}"></label><label>${esc(t("From"))}<input id="off_from" type="date" value="${esc(OF.ffrom)}"></label><label>${esc(t("To"))}<input id="off_to" type="date" value="${esc(OF.fto)}"></label>
    ${j.is_super ? `<label class="inl"><input type="checkbox" id="off_del" ${OF.fdel ? "checked" : ""}> ${esc(t("Show deleted"))}</label>` : ""}<button class="btn alt">${esc(t("search"))}</button>${j.can_upload ? `<button type="button" class="btn" data-do="ofDocUpload">${esc(t("Add a document"))}</button>` : ""}</form></div>
    <div class="panel"><div class="scrollx"><table class="tbl"><caption class="sr-only">${esc(t("Office documents"))}</caption><thead><tr><th scope="col">${esc(t("No."))}</th><th scope="col">${esc(t("Name"))}</th><th scope="col">${esc(t("Where"))}</th><th scope="col">${esc(t("Sent by"))}</th><th scope="col">${esc(t("Opened"))}</th><th scope="col"><span class="sr-only">${esc(t("Actions"))}</span></th></tr></thead>
    <tbody>${j.docs.map(row).join("") || `<tr><td colspan="6">${esc(t("No documents yet."))}</td></tr>`}</tbody></table></div><p class="hint">${j.docs.length} ${esc(t("documents"))}</p></div>`;
}

/* ---------------- tasks ---------------- */
function ofTaskCard(x) {
  return `<button type="button" class="oftask${x.overdue ? " od" : ""}" data-do="ofOpenTask" data-id="${x.id}"><b><bdi>${esc(x.task_no)}</bdi> · <span dir="auto">${esc(x.title)}</span></b> ${ofStatus(x.status)} ${ofPrio(x.priority)}${x.urgent ? " " + tag(t("URGENT"), "warn") : ""}${x.kind === "request" ? " " + tag(t("Approval request")) : ""}
    <br><span class="hint">${x.kind === "request" ? esc(t("From")) + " " + esc(x.creator) : esc(t("For")) + " " + esc(x.assignee || "") + " · " + esc(t("from")) + " " + esc(x.creator)}${x.due_date ? " · " + esc(t("due")) + " " + esc(x.due_date) : ""}${x.overdue ? " · " + esc(t("overdue")) : ""}${x.docs ? " · 📎 " + x.docs : ""}${x.comments ? " · 💬 " + x.comments : ""}</span></button>`;
}
async function ofTaskDetail() {
  let j; try { j = await api(`/office/tasks/${OF.task}`); } catch (x) { OF.task = null; return `<div class="panel"><p class="msg err">${esc(x.message)}</p></div>`; }
  const k = j.task;
  mount(() => {
    const f = $("#oft_f"), fi = $("#oft_file"), nm = $("#oft_docname"), nw = $("#oft_docwrap");
    if (!f) return;
    fi.onchange = () => { const file = fi.files[0]; nw.hidden = !file; if (file && !nm.value) nm.value = ofStem(file.name); };
    f.onsubmit = async e => {
      e.preventDefault(); const b = f.querySelector("button[type=submit]"), file = fi.files[0], text = $("#oft_text").value;
      if (file && !nm.value.trim()) { showErr(f, t("Give the document a name, so it can be found later in Office → Files")); return; }
      busy(b, true);
      try {
        if (file) { const fd = new FormData(); fd.append("body", text); fd.append("file", file); fd.append("doc_title", nm.value.trim()); const r = await apiForm(`/office/tasks/${k.id}/comments`, fd); flash(t("Saved in Office → Files as") + " " + r.doc_no, true); }
        else { await api(`/office/tasks/${k.id}/comments`, "POST", {body: text}); flash(t("saved"), true); }
        render();
      } catch (x) { showErr(f, x.message); } finally { busy(b, false); }
    };
  });
  const btns = [k.can_start ? `<button type="button" class="btn" data-do="ofStep" data-to="in_progress">${esc(t("Start"))}</button>` : "",
    k.can_submit ? `<button type="button" class="btn" data-do="ofStep" data-to="submitted">${esc(t("Finished: send for approval"))}</button>` : "",
    k.can_done ? `<button type="button" class="btn" data-do="ofStep" data-to="done">${esc(t("Mark done"))}</button>` : "",
    k.can_decide ? `<button type="button" class="btn" data-do="ofDecide" data-id="${k.id}" data-d="approve">${esc(t("Approve"))}</button>${k.kind === "task" ? `<button type="button" class="btn alt" data-do="ofDecide" data-id="${k.id}" data-d="return">${esc(t("Send back"))}</button>` : ""}<button type="button" class="btn danger" data-do="ofDecide" data-id="${k.id}" data-d="reject">${esc(t("Decline"))}</button>` : "",
    k.can_edit ? `<button type="button" class="btn alt" data-do="ofTaskEdit">${esc(t("edit"))}</button>` : "",
    k.can_cancel ? `<button type="button" class="btn alt" data-do="ofStep" data-to="cancelled">${esc(t("Cancel task"))}</button>` : "",
    k.can_reopen ? `<button type="button" class="btn alt" data-do="ofStep" data-to="open">${esc(t("Reopen"))}</button>` : ""].join("");
  const ev = j.events.map(e => e.kind === "status" ? `<li><span class="hint">${ofTime(e.at)}</span> <b>${esc(e.who || "")}</b> · <span dir="auto">${esc(e.note || "")}</span></li>` : `<li><span class="hint">${ofTime(e.at)}</span> <b>${esc(e.who || "")}</b> · ${esc(t({created: "created it", comment: "commented", document: "added a document", status: "updated", assigned: "reassigned", edited: "changed it", submitted: "sent it for approval", approved: "approved", returned: "sent it back", rejected: "declined", cancelled: "cancelled"}[e.kind] || e.kind))}`
    + `${e.note ? `<div dir="auto" class="pre">${ofLinks(e.note)}</div>` : ""}${ofDoc(e.doc)}</li>`).join("");
  return `<div class="panel"><p class="m0"><button type="button" class="btn sm alt" data-do="ofTaskBack">${esc(t("back"))}</button></p>
    <h2 dir="auto"><bdi>${esc(k.task_no)}</bdi> · ${esc(k.title)}</h2><p>${ofStatus(k.status)} ${ofPrio(k.priority)} ${k.kind === "request" ? tag(t("Approval request")) : ""} ${k.overdue ? tag(t("overdue"), "warn") : ""}</p>
    <p class="hint">${k.kind === "request" ? esc(t("Asked by")) + " " + esc(k.creator) + " · " + esc(t("for the superadmin to approve")) : esc(t("For")) + " <b>" + esc(k.assignee || "") + "</b> · " + esc(t("given by")) + " " + esc(k.creator)}
    ${k.due_date ? " · " + esc(t("due")) + " " + esc(k.due_date) : ""} · ${k.needs_approval ? esc(t("needs the superadmin's approval")) : esc(t("no approval needed"))}${k.decider ? " · " + esc(t("decided by")) + " " + esc(k.decider) : ""}</p>
    ${k.description ? `<div class="pre" dir="auto">${ofLinks(k.description)}</div>` : ""}${k.decision_note ? `<p class="msg ${k.status === "approved" ? "ok" : "err"}">${esc(k.decision_note)}</p>` : ""}
    <div class="rowflex">${btns}</div></div>
    <div class="panel"><h3>${esc(t("History"))}</h3><ul class="oftl">${ev}</ul>
    <form id="oft_f" class="srf"><label>${esc(t("Comment"))}<textarea id="oft_text" rows="2" maxlength="4000" dir="auto"></textarea></label>
    <div class="rowflex"><label class="inl">${esc(t("Attach a document"))} <input id="oft_file" type="file" accept="${OF_ACCEPT}"></label><button type="submit" class="btn">${esc(t("Add"))}</button></div>
    <div id="oft_docwrap" hidden><label>${esc(t("Document name (required)"))}<input id="oft_docname" maxlength="120" dir="auto"></label><p class="hint m0">${esc(t("The document is saved in Office → Files with a number, so it can be found, viewed and downloaded later."))}</p></div></form></div>`;
}
async function ofTasks(approvals) {
  if (OF.task) return ofTaskDetail();
  const admin = S.user.role === "admin", v = approvals ? "approvals" : (OF.tv || (admin ? "all" : "mine"));
  const q = new URLSearchParams({view: v}); if (!approvals && OF.ts) q.set("status", OF.ts); if (OF.tq) q.set("q", OF.tq);
  const j = await api("/office/tasks?" + q);
  mount(() => {
    const f = $("#oft_filter"); if (!f) return;
    f.onsubmit = e => { e.preventDefault(); OF.tq = val("oft_q"); render(); };
    const sv = $("#oft_view"); if (sv) { sv.value = v; sv.onchange = () => { OF.tv = sv.value; render(); }; }
    const ss = $("#oft_status"); if (ss) { ss.value = OF.ts; ss.onchange = () => { OF.ts = ss.value; render(); }; }
  });
  const filters = approvals ? "" : `<form id="oft_filter" class="rowflex">${admin ? field("oft_view", "Show", "", [["all", t("All tasks")], ["mine", t("Given to me")], ["created", t("Given by me")], ["approvals", t("Waiting for approval")]]) : ""}
    ${field("oft_status", "Status", "", [["active", t("Not finished")], ["", t("All")], ["closed", t("Finished")], ["submitted", t("Waiting for approval")], ["returned", t("Sent back")], ["approved", t("Approved")], ["done", t("Done")], ["cancelled", t("Cancelled")], ["rejected", t("Declined")]])}
    <label>${esc(t("search"))}<input id="oft_q" value="${esc(OF.tq)}"></label><button class="btn alt">${esc(t("search"))}</button></form>`;
  const top = admin && !approvals ? `<div class="rowflex"><button type="button" class="btn" data-do="ofNewTask">${esc(t("New task"))}</button><button type="button" class="btn alt" data-do="ofNewRequest">${esc(t("Ask the superadmin to approve something"))}</button></div>` : "";
  const intro = approvals ? `<p class="hint">${esc(t("Tasks finished and requests sent to you. Approve, send back with a note, or decline."))}</p>` : "";
  const list = j.tasks.map(x => approvals ? `<div>${ofTaskCard(x)}<div class="rowflex"><button type="button" class="btn sm" data-do="ofDecide" data-id="${x.id}" data-d="approve">${esc(t("Approve"))}</button>${x.kind === "task" ? `<button type="button" class="btn sm alt" data-do="ofDecide" data-id="${x.id}" data-d="return">${esc(t("Send back"))}</button>` : ""}<button type="button" class="btn sm danger" data-do="ofDecide" data-id="${x.id}" data-d="reject">${esc(t("Decline"))}</button></div></div>` : ofTaskCard(x)).join("");
  return `<div class="panel">${top}${intro}${filters}</div><div class="panel">${list || `<p class="hint">${esc(t(approvals ? "Nothing is waiting for your approval." : "No tasks here."))}</p>`}</div>`;
}
const ofTaskFields = async (k = {}) => {
  const ps = await ofPeople();
  return [{id: "title", label: t("Title"), required: true, maxlength: 160, value: k.title || ""}, {id: "description", label: t("Details"), type: "textarea", rows: 4, value: k.description || ""},
    ...(k.kind === "request" ? [] : [{id: "assigned_to", label: t("Who will do it"), type: "select", required: true, value: k.assigned_to ? String(k.assigned_to) : "", options: [["", "—"], ...ps.map(p => [String(p.id), p.full_name + " · " + t(p.role)])]}]),
    {id: "priority", label: t("Priority"), type: "select", value: k.priority || "normal", options: [["normal", t("Normal")], ["high", t("High")], ["urgent", t("Urgent")], ["low", t("Low")]]},
    {id: "due_date", label: t("Due date"), type: "date", value: k.due_date || ""},
    ...(k.kind === "request" ? [] : [{id: "needs_approval", label: t("Needs the superadmin's approval when finished"), type: "checkbox", value: k.needs_approval !== false}]),
    ...(OF.canUrgent && !k.id ? [{id: "urgent", label: t("Send as an urgent alert (stays on screen, vibrates)"), type: "checkbox", value: false}] : [])];
};
DO.ofNewTask = async d => {
  const v = await ui.form(t("New task"), await ofTaskFields(), {okText: t("Create")});
  if (!v) return false;
  const r = await api("/office/tasks", "POST", {...v, kind: "task", thread_id: d && d.thread ? +d.thread : undefined}); flash(t("Task created:") + " " + r.task_no, true);
  if (!(d && d.thread)) { OF.tab = "tasks"; OF.task = r.id; }
};
DO.ofNewRequest = async () => {
  const v = await ui.form(t("Ask the superadmin to approve"), await ofTaskFields({kind: "request"}), {okText: t("Send"), hint: t("For example a purchase, a payment, a schedule change. The superadmin is notified at once.")});
  if (!v) return false; const r = await api("/office/tasks", "POST", {...v, kind: "request"}); flash(t("Sent for approval:") + " " + r.task_no, true); OF.tab = "tasks"; OF.task = r.id;
};
DO.ofOpenTask = d => { OF.tab = "tasks"; OF.task = +d.id; render(); return false; };
DO.ofTaskBack = () => { OF.task = null; render(); return false; };
DO.ofTaskEdit = async () => {
  const k = (await api(`/office/tasks/${OF.task}`)).task;
  const v = await ui.form(t("edit") + " " + k.task_no, await ofTaskFields(k), {okText: t("Save")}); if (!v) return false; delete v.urgent;
  await api(`/office/tasks/${OF.task}`, "PATCH", v); flash(t("saved"), true);
};
DO.ofStep = async d => {
  const to = d.to; let note = "";
  if (to === "cancelled") { note = await ui.ask(t("Cancel task"), {label: t("Why is it cancelled?"), required: true, multiline: true}); if (note == null) return false; }
  else if (to === "submitted") { note = await ui.ask(t("Send for approval"), {label: t("Note for the superadmin (optional)"), multiline: true}); if (note == null) return false; }
  await api(`/office/tasks/${OF.task}/status`, "POST", {status: to, note}); flash(t("saved"), true);
};
DO.ofDecide = async d => {
  const dec = d.d; let note = "";
  if (dec === "approve") { note = await ui.ask(t("Approve"), {label: t("Note (optional)"), multiline: true, okText: t("Approve")}); if (note == null) return false; }
  else { note = await ui.ask(t(dec === "return" ? "Send back" : "Decline"), {label: t("Say why (the person sees this)"), required: true, multiline: true, okText: t(dec === "return" ? "Send back" : "Decline"), danger: dec === "reject"}); if (note == null) return false; }
  await api(`/office/tasks/${d.id}/decide`, "POST", {decision: dec, note}); flash(t(dec === "approve" ? "Approved." : dec === "return" ? "Sent back." : "Declined."), true); staleBadges();
};

/* ---------------- urgent alert senders (superadmin) ---------------- */
async function ofUrgent() {
  const j = await api("/office/urgent-senders");
  const row = p => `<div class="cl"><div><b>${esc(p.full_name)}</b> · ${esc(t(p.is_super ? "Superadmin" : p.role))} ${p.allowed ? tag(t("Can send urgent alerts"), "ok") : ""}</div>`
    + (p.is_super ? `<span class="hint">${esc(t("always"))}</span>` : `<button type="button" class="btn sm${p.allowed ? " alt" : ""}" data-do="ofUrgentSet" data-id="${p.id}" data-on="${p.allowed ? 0 : 1}" data-name="${esc(p.full_name)}">${esc(t(p.allowed ? "Stop" : "Allow"))}</button>`) + `</div>`;
  return `<div class="panel"><h2>${esc(t("Who can send urgent alerts"))}</h2><p class="hint">${esc(t("An urgent alert is a pop-up that stays on screen until it is tapped, vibrates, and reaches everyone in the conversation even if they muted it. It goes through Do Not Disturb on phones where the person let the portal through. Allow only the people who really need it."))}</p>${j.people.map(row).join("") || `<p>${esc(t("empty"))}</p>`}</div>`;
}
DO.ofUrgentSet = async d => {
  if (d.on === "1" && !await ui.confirm(t("Let this person send urgent alerts?"), {okText: t("Allow"), details: [d.name || ""]})) return false;
  await api("/office/urgent-senders", "POST", {user_id: +d.id, allowed: d.on === "1"}); flash(t("saved"), true);
};

/* ---------------- activity ---------------- */
async function ofActivity() {
  const j = await api("/office/activity?limit=300");
  const words = a => t(({office_task_create: "gave a task", office_request_create: "asked for approval", office_task_start: "started a task", office_task_submit: "sent a task for approval",
    office_task_done: "finished a task", office_task_cancel: "cancelled a task", office_task_reopen: "reopened a task", office_task_approved: "approved", office_task_returned: "sent back",
    office_task_rejected: "declined", office_task_edit: "changed a task", office_task_comment: "commented on a task", office_doc_add: "added a document", office_doc_open: "opened a document",
    office_doc_rename: "renamed a document", office_doc_delete: "deleted a document", office_group_create: "made a group", office_group_rename: "renamed a group", office_group_archive: "closed a group",
    office_group_unarchive: "reopened a group", office_member_add: "added people", office_member_remove: "removed someone", office_chat_start: "started a direct chat", office_message_remove: "removed a message", office_urgent_message: "sent an urgent alert", office_urgent_task: "gave an urgent task",
    office_urgent_allow: "allowed urgent alerts for", office_urgent_disallow: "stopped urgent alerts for"})[a] || a);
  const rows = j.items.map(x => `<tr><td data-label="${esc(t("When"))}">${ofTime(x.at)}</td><td data-label="${esc(t("Who"))}">${esc(x.who || "")}</td><td data-label="${esc(t("What"))}">${esc(words(x.action))}</td>`
    + `<td data-label="${esc(t("Details"))}" dir="auto">${esc(x.detail || "")}${x.old_value || x.new_value ? ` <span class="hint">${esc(x.old_value || "")} → ${esc(x.new_value || "")}</span>` : ""}</td></tr>`).join("");
  return `<div class="panel"><p class="hint">${esc(t("Everything done in the Office: tasks, approvals, documents (including who opened them) and conversations. The full record is also in the Activity log."))}</p>
    <div class="scrollx"><table class="tbl"><caption class="sr-only">${esc(t("Office activity"))}</caption><thead><tr><th scope="col">${esc(t("When"))}</th><th scope="col">${esc(t("Who"))}</th><th scope="col">${esc(t("What"))}</th><th scope="col">${esc(t("Details"))}</th></tr></thead>
    <tbody>${rows || `<tr><td colspan="4">${esc(t("Nothing yet."))}</td></tr>`}</tbody></table></div></div>`;
}

/* ---------------- the screen ---------------- */
views.office = async () => {
  const link = S.ofl || window.__pendingLink && String(window.__pendingLink).replace(/^office:/, "");
  if (window.__pendingLink && /^office:/.test(window.__pendingLink)) window.__pendingLink = null;
  if (link) { S.ofl = null; if (link[0] === "c") { OF.tab = "chats"; OF.thread = +link.slice(1); } else if (link[0] === "t") { OF.tab = "tasks"; OF.task = +link.slice(1); } }
  const sm = await api("/office/summary"), admin = S.user.role === "admin";
  OF.canUrgent = !!sm.can_urgent;
  const items = [["chats", t("Chats") + (sm.unread_messages ? ` (${sm.unread_messages})` : "")], ["tasks", t("Tasks") + (sm.my_open_tasks ? ` (${sm.my_open_tasks})` : "")],
    ...(sm.is_super ? [["approvals", t("Approvals") + (sm.approvals_waiting ? ` (${sm.approvals_waiting})` : "")]] : []), ["files", t("Files")], ...(admin ? [["activity", t("Activity")]] : []), ...(sm.is_super ? [["urgent", t("Urgent alerts")]] : [])];
  if (!items.some(i => i[0] === OF.tab)) OF.tab = "chats";
  const top = `<h1>${esc(t("office"))}</h1><p class="hint">${esc(t(admin ? "Talk with the admins and teachers, give tasks, get them approved, and keep every document in one place." : "Messages from the office, tasks given to you, and their documents."))}</p>`
    + `<div class="panel">${await PUSH.html()}</div>`
    + tabs({id: "of", items, current: OF.tab, label: t("office"), onSelect: k => { OF.tab = k; OF.task = null; OF.older = null; }});
  const body = OF.tab === "tasks" ? await ofTasks(false) : OF.tab === "approvals" ? await ofTasks(true) : OF.tab === "files" ? await ofFiles() : OF.tab === "activity" ? await ofActivity() : OF.tab === "urgent" ? await ofUrgent() : await ofChats();
  return top + body;
};
