/* v0.8.58: Teachers' room (staff only). Three parts (v0.8.73: a fourth, Test papers: see the section below):
     Chat          one group chat for teachers and admins: reply, attach a file, edit or delete your own; head teachers and admins pin and remove.
     Teachers' guide   shared files and links to teach from, in folders. Head teachers and admins make folders; a locked folder takes their files only.
     Head teachers (admins only)   tick the teachers who moderate the room.
   v0.8.74: the chat looks and works like WhatsApp, the same as the Office chats (it uses office.js's chat styles and helpers: ofAv, ofIcon,
   ofSheet, wGestures, wFit, wGrow):
     - On a computer the chat sits in the Chat tab. On a phone the tab shows the room as one row (last message, time, unread count); tapping it
       opens the chat full screen (S.src, a detail key: the phone's Back closes it).
     - Bubbles (mine on the right), coloured names with "admin" / "head teacher", grouped messages, a line per day, an "Unread messages" line.
       What was read is remembered on this device (no read receipts in the Teachers' room).
     - Pinned messages: a bar under the header (tap: jump to it; several: tap again for the next). ⋮ lists them all, the members, the guide and
       the test papers.
     - Long-press / right-click / ⌄: Reply, Copy, Open file, Download, Pin or Unpin (head teachers and admins), Edit, Delete. Swipe right to reply.
     - The box grows with the text; 📎 attaches a file (shown above the box with ✕); Enter sends on a computer. A text message shows at once.
   The chat checks for new messages every 5 seconds while it is on screen and redraws only the message list, so a half-typed message is never lost.
   Loaded after learning.js (uses tag, mvToday, viewFile, apiForm, DO) and index.html (api, t, esc, $, render, tabs, flash, ui). */
const SR = {paper: null, tab: "chat", sig: null, reply: null, folder: "", q: "", older: null, timer: null, data: null, pin: 0, newCount: 0};
const SR_ACCEPT = ".pdf,.jpg,.jpeg,.png,.docx,.pptx,.xlsx,.mp3,.m4a,.mp4";

// times come from the server in UTC ('YYYY-MM-DD HH:MM:SS'); people read Maldives time
const srTime = s => {
  if (!s) return "";
  const mv = new Date(Date.parse(s.replace(" ", "T") + "Z") + 5 * 3600e3).toISOString(), day = mv.slice(0, 10), hm = mv.slice(11, 16);
  return `<bdi dir="ltr">${day === mvToday() ? hm : day.slice(8, 10) + "/" + day.slice(5, 7) + " " + hm}</bdi>`;
};
const srLinks = s => esc(s).replace(/https?:\/\/[^\s<]+/g, u => `<a href="${u}" target="_blank" rel="noopener noreferrer">${u}</a>`);
const srPhone = () => matchMedia("(max-width:880px)").matches;
// what this person has read, kept on this device
const srSeenKey = () => "sr_seen_" + (S.user && S.user.id);
const srSeen = () => { try { return +localStorage.getItem(srSeenKey()) || 0; } catch (_) { return 0; } };
const srSetSeen = id => { try { if (id > srSeen()) localStorage.setItem(srSeenKey(), String(id)); } catch (_) {} };
const srAll = () => (SR.older || []).concat(SR.data ? SR.data.messages : []);
const srFind = id => srAll().find(m => m.id === +id);
const srLast = () => { const ms = (SR.data ? SR.data.messages : []).filter(m => !m.pending); return ms.length ? ms[ms.length - 1].id : 0; };

function srFileCard(m) {
  if (!m.has_file) return "";
  const [lbl, col] = ofExt(m.file_name), nm = esc(m.file_name);
  return `<div class="wdoc"><button type="button" class="wdocmain" data-do="srMsgFile" data-id="${m.id}" data-name="${nm}" aria-label="${esc(t("open"))}: ${nm}">`
    + `<span class="wext" style="background:${col}">${lbl}</span><span class="wdt"><b dir="auto">${nm}</b><small>${esc(t("Tap to open"))}</small></span></button>`
    + `<button type="button" class="wic" data-do="srMsgGet" data-id="${m.id}" data-name="${nm}" aria-label="${esc(t("download"))}: ${nm}">${ofIcon("dl")}</button></div>`;
}
function srBubble(m, prev) {
  const mine = m.mine;
  const cont = prev && prev.user_id === m.user_id && ofDay(prev.created_at) === ofDay(m.created_at)
    && Date.parse(m.created_at.replace(" ", "T") + "Z") - Date.parse(prev.created_at.replace(" ", "T") + "Z") < 5 * 60e3;
  const role = m.author_role === "admin" ? t("sr_admin") : m.author_head ? t("sr_head") : "";
  const name = !mine && !cont ? `<div class="wname" style="color:${ofCol(m.user_id)}">${esc(m.author || "")}${role ? ` <small>· ${esc(role)}</small>` : ""}</div>` : "";
  const meta = `<span class="wmeta">${m.pinned_at && !m.deleted_at ? `<span aria-label="${esc(t("sr_pinned"))}">📌</span> ` : ""}${m.edited_at && !m.deleted_at ? esc(t("sr_edited")) + " " : ""}${ofHM(m.created_at)}`
    + `${mine && m.pending ? `<span class="wtk" aria-label="${esc(t("Sending"))}">🕓</span>` : ""}</span>`;
  const quote = m.reply_to && !m.deleted_at ? `<button type="button" class="wq" data-do="srJump" data-id="${m.reply_to}"><b>${esc(m.reply_author || "")}</b><span dir="auto">${m.reply_body == null ? esc(t("sr_removed")) : esc(m.reply_body)}</span></button>` : "";
  const body = m.deleted_at ? `<div class="wtx del">🚫 ${esc(t("This message was deleted"))}</div>` : `${quote}${srFileCard(m)}${m.body ? `<div class="wtx" dir="auto">${srLinks(m.body)}</div>` : ""}`;
  const more = m.deleted_at || m.pending ? "" : `<button type="button" class="wmore" data-do="srMenu" data-id="${m.id}" aria-label="${esc(t("Message options"))}">${ofIcon("down")}</button>`;
  return `<li class="wm ${mine ? "out" : "in"}${cont ? " cont" : ""}${m.pinned_at && !m.deleted_at ? " pin" : ""}" id="srm${m.id}" data-mid="${m.id}"><div class="wb">${name}${body}${meta}${more}</div></li>`;
}
function srList() {
  const all = srAll();
  if (!all.length) return `<li class="wsys"><span>${esc(t("sr_empty"))}</span></li>`;
  let out = "", prev = null, day = "";
  for (const m of all) {
    const d = ofDay(m.created_at);
    if (d !== day) { out += `<li class="wday"><span>${esc(ofDayName(d))}</span></li>`; day = d; prev = null; }
    if (SR.unreadFrom && m.id === SR.unreadFrom) out += `<li class="wunread" id="sr_unread"><span>${esc(t("Unread messages"))}</span></li>`;
    out += srBubble(m, prev); prev = m;
  }
  return out;
}
const srPinBar = () => {
  const ps = SR.data ? SR.data.pinned : [];
  if (!ps.length) return "";
  const i = SR.pin % ps.length, p = ps[i];
  return `<button type="button" class="wpin" data-do="srPinNext" data-id="${p.id}"><span class="wpini">📌</span><span class="wpint"><b>${esc(t("sr_pinned_h"))}${ps.length > 1 ? ` ${i + 1}/${ps.length}` : ""}</b>`
    + `<span dir="auto">${esc(p.author)}: ${esc((p.body || p.file_name || "").slice(0, 120))}</span></span></button>`;
};
const srBox = () => $("#sr_scroll");
const srNearBottom = () => { const b = srBox(); return !b || b.scrollHeight - b.scrollTop - b.clientHeight < 120; };
function srDownBtn() {
  const b = $("#sr_down"); if (!b) return;
  b.hidden = srNearBottom(); const c = $("#sr_newcnt"); if (c) { c.textContent = SR.newCount ? String(SR.newCount) : ""; c.hidden = !SR.newCount; }
}
// redraw only the parts that change; keep the reader where they were unless they were at the bottom
function srPaint(j, mode) {
  const prevLast = srLast();
  SR.data = j; SR.sig = j.signature;
  const list = $("#sr_list"), box = srBox(); if (!list || !box) return;
  const follow = mode === "bottom" || (mode !== "keep" && srNearBottom()), y = box.scrollTop;
  list.innerHTML = srList();
  const pb = $("#sr_pinbar"); if (pb) pb.innerHTML = srPinBar();
  const more = $("#sr_more"); if (more) more.hidden = !(SR.older ? SR.olderMore : j.more);
  if (follow) { box.scrollTop = box.scrollHeight; SR.newCount = 0; }
  else { box.scrollTop = y; SR.newCount += prevLast ? j.messages.filter(m => m.id > prevLast && !m.mine).length : 0; }
  if (document.visibilityState === "visible") srSetSeen(srLast());
  srDownBtn();
}
async function srPoll(force) {
  if (S.view !== "staff_room" || SR.tab !== "chat" || !S.token || !$("#sr_list") || (!force && document.visibilityState === "hidden")) return;
  try { const j = await api("/staff/messages"); if (force || j.signature !== SR.sig) srPaint(j, force === "keep" ? "keep" : force ? "bottom" : "auto"); } catch (_) { /* a missed check is fine; the next one tries again */ }
}
function srStartPoll() { if (!SR.timer) SR.timer = setInterval(() => srPoll(false), 5000); }
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") srPoll(false); });
function srToast(msg, ok) {
  const el = $("#of_toast"); if (!el) return flash(msg, ok);   // the same note element (and id) as the Office chat: ofSheet reports errors there
  el.textContent = msg; el.className = "wtoast" + (ok ? " ok" : ""); el.hidden = false;
  clearTimeout(SR.toastT); SR.toastT = setTimeout(() => { el.hidden = true; }, ok ? 2500 : 5000);
}

// ---------- message options and replies ----------
DO.srMenu = d => { srMsgMenu(+d.id); return false; };
function srMsgMenu(id) {
  const m = srFind(id); if (!m || m.deleted_at || m.pending) return;
  const items = [{label: t("sr_reply"), run: () => srSetReply(m.id)}];
  if (m.body) items.push({label: t("Copy"), run: async () => { try { await navigator.clipboard.writeText(m.body); srToast(t("Copied"), true); } catch (_) { srToast(t("Could not copy")); } }});
  if (m.has_file) items.push({label: t("open") + ": " + m.file_name, run: () => viewFile(`/staff/messages/${m.id}/file`, m.file_name)},
                             {label: t("download"), run: () => download(`/staff/messages/${m.id}/file`, m.file_name)});
  if (SR.data.can_moderate) items.push({label: t(m.pinned_at ? "sr_unpin" : "sr_pin"), run: () => srPinSet(m.id, !m.pinned_at)});
  if (m.can_edit) items.push({label: t("edit"), run: () => srEditMsg(m)});
  if (m.can_delete) items.push({label: t("delete"), danger: true, run: () => srDelMsg(m)});
  ofSheet(m.author + " · " + ofHM(m.created_at), items);
}
function srSetReply(id) {
  SR.reply = id; const m = srFind(id), bar = $("#sr_rbar"); if (!bar) return;
  bar.innerHTML = m ? `<div class="wrep"><div><b style="color:${ofCol(m.user_id)}">${esc(m.mine ? t("You") : m.author || "")}</b><span dir="auto">${esc((m.body || (m.file_name && "📎 " + m.file_name) || "").slice(0, 120))}</span></div>`
    + `<button type="button" class="wic" data-do="srNoReply" aria-label="${esc(t("Cancel reply"))}">${ofIcon("x")}</button></div>` : "";
  const ta = $("#sr_text"); if (ta) ta.focus();
}
DO.srReply = d => { srSetReply(+d.id); return false; };
DO.srNoReply = () => { SR.reply = null; const r = $("#sr_rbar"); if (r) r.innerHTML = ""; return false; };
DO.srMsgFile = async d => { await viewFile(`/staff/messages/${d.id}/file`, d.name); return false; };
DO.srMsgGet = async d => { await download(`/staff/messages/${d.id}/file`, d.name); return false; };
DO.srJump = d => {
  const el = document.getElementById("srm" + d.id);
  if (!el) { srToast(t("That message is further up. Scroll up to load older messages.")); return false; }
  el.scrollIntoView({block: "center", behavior: "smooth"}); el.classList.add("hl"); setTimeout(() => el.classList.remove("hl"), 1600); return false;
};
DO.srPinNext = d => { DO.srJump(d); SR.pin++; const pb = $("#sr_pinbar"); if (pb) pb.innerHTML = srPinBar(); return false; };
DO.srDown = () => { const b = srBox(); if (b) b.scrollTo({top: b.scrollHeight, behavior: "smooth"}); SR.newCount = 0; srDownBtn(); return false; };
async function srEditMsg(m) {
  const v = await ui.ask(t("sr_edit_title"), {label: t("sr_message"), multiline: true, value: m.body || "", required: !m.has_file});
  if (v == null) return false;
  await api(`/staff/messages/${m.id}`, "PATCH", {body: v}); await srPoll("keep"); return false;
}
async function srDelMsg(m) {
  if (!await ui.confirm(t(m.mine ? "sr_del_own_q" : "sr_del_other_q"), {danger: true, okText: t("delete")})) return false;
  await api(`/staff/messages/${m.id}`, "DELETE"); SR.older = SR.older && SR.older.map(x => x.id === m.id ? {...x, deleted_at: "x", body: null, has_file: false} : x);
  await srPoll("keep"); return false;
}
async function srPinSet(id, on) { await api(`/staff/messages/${id}/pin`, "POST", {pinned: on}); srToast(t(on ? "sr_pinned_ok" : "saved"), true); SR.pin = 0; await srPoll("keep"); return false; }
DO.srPin = async d => srPinSet(+d.id, d.on === "1");
async function srOlder() {
  if (SR.loadingOlder || !SR.data) return; const more = $("#sr_more"); if (!more || more.hidden) return;
  const first = srAll().find(m => !m.pending); if (!first) return;
  SR.loadingOlder = true;
  try {
    const j = await api(`/staff/messages?before=${first.id}`), box = srBox(), h = box.scrollHeight;
    SR.older = j.messages.concat(SR.older || []); SR.olderMore = j.more;
    $("#sr_list").innerHTML = srList(); box.scrollTop = box.scrollHeight - h + box.scrollTop; more.hidden = !j.more;
  } catch (_) {} finally { SR.loadingOlder = false; }
}
DO.srOlder = async () => { await srOlder(); return false; };

// ---------- ⋮ menu ----------
DO.srChatMenu = () => {
  const ps = SR.data.pinned || [];
  ofSheet(t("staff_room"), [
    {label: t("Members"), run: srMembers},
    ...(ps.length ? [{label: t("sr_pinned_h") + ` (${ps.length})`, run: srPinnedList}] : []),
    {label: t("sr_guide"), run: () => { SR.tab = "guide"; go({src: null}); return false; }},
    {label: t("Test papers"), run: () => { SR.tab = "papers"; go({src: null}); return false; }}]);
  return false;
};
async function srMembers() {
  const ms = (SR.room && SR.room.members) || [];
  const rows = ms.map(p => `<li class="winfo">${ofAv(p.full_name, p.id, "", "sm")}<span><b>${esc(p.full_name)}</b>${p.id === S.user.id ? " (" + esc(t("You")) + ")" : ""}<br><small>${esc(t(p.role === "admin" ? "sr_admin" : p.is_head ? "sr_head" : "teacher"))}</small></span></li>`).join("");
  await ui.show(t("staff_room"), `<p class="hint">${ms.length} ${esc(t("members"))}</p><ul class="plain">${rows}</ul>`);
  return false;
}
async function srPinnedList() {
  const rows = (SR.data.pinned || []).map(p => `<li><a href="#srm${p.id}" data-do="srJump" data-id="${p.id}"><b>${esc(p.author)}</b></a> <span class="hint">${srTime(p.pinned_at)}</span><div dir="auto">${srLinks((p.body || p.file_name || "").slice(0, 400))}</div></li>`).join("");
  await ui.show(t("sr_pinned_h"), `<ul class="plain">${rows}</ul>`);
  return false;
}

// ---------- the chat ----------
function srWire(j) {
  const box = srBox(); if (!box) return;
  wFit(document.querySelector(".wchat.open"), box);
  const un = $("#sr_unread");
  if (un) un.scrollIntoView({block: "start"}); else box.scrollTop = box.scrollHeight;
  srSetSeen(srLast());
  box.addEventListener("scroll", () => { srDownBtn(); if (box.scrollTop < 80) srOlder(); if (srNearBottom()) { SR.newCount = 0; srDownBtn(); } }, {passive: true});
  wGestures(box, srMsgMenu, srSetReply, () => true);
  const f = $("#sr_f"); if (!f) return;
  const ta = $("#sr_text"), fi = $("#sr_file"), att = $("#sr_att"), send = f.querySelector(".wsend");
  const ready = () => send.classList.toggle("on", !!(ta.value.trim() || fi.files[0]));
  ta.addEventListener("input", () => { wGrow(ta); ready(); });
  const fine = matchMedia("(pointer:fine)").matches;
  ta.addEventListener("keydown", e => {
    if (e.key === "Enter" && !e.isComposing && ((fine && !e.shiftKey) || e.ctrlKey || e.metaKey)) { e.preventDefault(); f.requestSubmit(); }
    if (e.key === "Escape" && SR.reply) DO.srNoReply();
  });
  $("#sr_attach").onclick = () => fi.click();
  const clearAtt = () => { fi.value = ""; att.hidden = true; ready(); };
  $("#sr_attx").onclick = clearAtt;
  fi.onchange = () => {
    const file = fi.files[0]; if (!file) return clearAtt();
    const [lbl, col] = ofExt(file.name), e = $("#sr_attext");
    e.textContent = lbl; e.style.background = col; $("#sr_attname").textContent = file.name; $("#sr_attsize").textContent = ofSize(file.size);
    att.hidden = false; ready(); ta.focus();
  };
  f.onsubmit = async e => {
    e.preventDefault(); if (f.getAttribute("aria-busy") === "true") return;
    const file = fi.files[0], text = ta.value.trim(); if (!text && !file) return;
    f.setAttribute("aria-busy", "true"); const reply = SR.reply; let temp = null;
    if (!file) {   // show it at once, with a clock
      const r = reply && srFind(reply);
      temp = {id: 1e12 + Date.now(), user_id: S.user.id, mine: true, pending: true, body: text, author: S.user.full_name, created_at: new Date().toISOString().slice(0, 19).replace("T", " "),
              reply_to: reply, reply_author: r ? r.author : null, reply_body: r ? (r.body || "") : null};
      SR.data.messages.push(temp); $("#sr_list").innerHTML = srList(); srBox().scrollTop = srBox().scrollHeight;
      ta.value = ""; wGrow(ta); ready();
    } else { send.disabled = true; send.classList.add("busy"); }
    DO.srNoReply(); SR.unreadFrom = null;
    try {
      if (file) { const fd = new FormData(); fd.append("body", text); fd.append("file", file); if (reply) fd.append("reply_to", reply); await apiForm("/staff/messages", fd); ta.value = ""; wGrow(ta); clearAtt(); }
      else await api("/staff/messages", "POST", {body: text, reply_to: reply || undefined});
      await srPoll(true);
    } catch (x) {
      if (temp) { SR.data.messages = SR.data.messages.filter(m => m !== temp); $("#sr_list").innerHTML = srList(); if (!ta.value) { ta.value = text; wGrow(ta); ready(); } }
      srToast(x.message);
    } finally { f.removeAttribute("aria-busy"); send.disabled = false; send.classList.remove("busy"); if (fine) ta.focus(); }
  };
  ready();
}
async function srChat(room) {
  const j = await api("/staff/messages"); SR.data = j; SR.sig = j.signature; SR.room = room;
  srStartPoll();
  const phone = srPhone(), open = !phone || !!S.src, seen = srSeen();
  if (!open) {   // a phone, not opened yet: the room as one row, like a chat list
    const last = j.messages[j.messages.length - 1], unread = j.messages.filter(m => m.id > seen && !m.mine && !m.deleted_at).length;
    const prev = last ? (last.deleted_at ? t("This message was deleted") : (last.mine ? t("You") : last.author.split(" ")[0]) + ": " + (last.body || (last.file_name ? "📎 " + last.file_name : ""))) : t("sr_empty");
    return `<div class="wapp"><section class="wside"><ul class="wchats"><li><button type="button" class="wrowc${unread ? " un" : ""}" data-do="srOpen">${ofAv("", 0, "group")}`
      + `<span class="wmid"><span class="wtop"><b>${esc(t("staff_room"))}</b><time>${esc(last ? ofListTime(last.created_at) : "")}</time></span>`
      + `<span class="wbot"><span class="wprev" dir="auto">${esc(prev)}</span>${unread ? `<span class="wcnt" aria-label="${unread} ${esc(t("unread"))}">${unread >= 60 ? "60+" : unread}</span>` : ""}</span></span></button></li></ul>`
      + `${j.pinned.length ? `<p class="hint wnone">📌 ${j.pinned.length} ${esc(t("sr_pinned_h").toLowerCase())}</p>` : ""}</section></div>`;
  }
  if (SR.openAt !== (phone ? S.src : "desk")) {   // a new visit: the unread line
    SR.openAt = phone ? S.src : "desk"; SR.older = null; SR.reply = null; SR.newCount = 0; SR.pin = 0;
    const first = j.messages.find(m => m.id > seen && !m.mine && !m.deleted_at);
    SR.unreadFrom = seen && first && first.id !== j.messages[0].id ? first.id : null;
  }
  mount(() => srWire(j));
  const members = (room.members || []).length;
  return `<div class="wapp srapp"><section class="wchat ${phone ? "open" : "inline"}" aria-label="${esc(t("staff_room"))}">
    <header class="whead"><button type="button" class="wic wback" data-do="srBack" aria-label="${esc(t("back"))}">${ofIcon("back")}</button>${ofAv("", 0, "group")}
      <button type="button" class="wtitle" data-do="srMembersBtn"><b>${esc(t("staff_room"))}</b><small>${members} ${esc(t("members"))}</small></button>
      <button type="button" class="wic" data-do="srChatMenu" aria-label="${esc(t("More options"))}">${ofIcon("more")}</button></header>
    <div id="sr_pinbar" class="wpinbar">${srPinBar()}</div>
    <div class="wmsgs" id="sr_scroll"><p class="wolder" id="sr_more"${j.more ? "" : " hidden"}>${esc(t("Loading older messages…"))}</p>
      <ul class="wlist" id="sr_list" aria-live="polite" aria-relevant="additions" aria-label="${esc(t("sr_chat"))}">${srList()}</ul></div>
    <button type="button" class="wdown" id="sr_down" data-do="srDown" hidden aria-label="${esc(t("Newest messages"))}">${ofIcon("down")}<span id="sr_newcnt" hidden></span></button>
    <div class="wcomp"><div id="of_toast" class="wtoast" hidden role="status"></div><div id="sr_rbar"></div>
      <div id="sr_att" class="watt" hidden><div class="wattf"><span class="wext" id="sr_attext">FILE</span><span class="wdt"><b id="sr_attname"></b><small id="sr_attsize"></small></span>
        <button type="button" class="wic" id="sr_attx" aria-label="${esc(t("Remove the document"))}">${ofIcon("x")}</button></div></div>
      <form id="sr_f" class="wrow" autocomplete="off"><div class="wfield"><button type="button" class="wic" id="sr_attach" aria-label="${esc(t("sr_attach"))}">${ofIcon("clip")}</button>
        <label for="sr_text" class="sr-only">${esc(t("sr_message"))}</label><textarea id="sr_text" rows="1" maxlength="4000" dir="auto" placeholder="${esc(t("sr_message"))}" enterkeyhint="send"></textarea>
        <input id="sr_file" type="file" accept="${SR_ACCEPT}" hidden></div>
        <button type="submit" class="wsend" aria-label="${esc(t("sr_send"))}">${ofIcon("send")}</button></form></div></section></div>`;
}
DO.srOpen = () => { go({src: 1}); return false; };
DO.srBack = () => { navBack({src: null}); return false; };
DO.srMembersBtn = () => { srMembers(); return false; };

// ---------- teachers' guide ----------
async function srGuide() {
  const fq = SR.folder ? `folder_id=${encodeURIComponent(SR.folder)}` : "", qq = SR.q ? `q=${encodeURIComponent(SR.q)}` : "";
  const [fs, files] = await Promise.all([api("/staff/folders"), api("/staff/files" + (fq || qq ? "?" + [fq, qq].filter(Boolean).join("&") : ""))]);
  const mod = fs.can_moderate, cur = fs.folders.find(f => String(f.id) === String(SR.folder));
  mount(() => {
    const sf = $("#srg_f"); if (sf) sf.onsubmit = e => { e.preventDefault(); SR.q = val("srg_q"); render(); };
    const fsel = $("#srg_folder"); if (fsel) { fsel.value = SR.folder; fsel.onchange = () => { SR.folder = fsel.value; render(); }; }
  });
  const folderOpts = [["", t("sr_all_files")], ...fs.folders.map(f => [String(f.id), f.name + (f.locked ? " 🔒" : "") + ` (${f.files})`]), ...(fs.unfiled ? [["none", t("sr_unfiled") + ` (${fs.unfiled})`]] : [])];
  const folders = `<div class="panel"><div class="rowflex row">${field("srg_folder", "sr_folder", "", folderOpts)}
    <form id="srg_f" class="rowflex"><label>${t("search")}<input id="srg_q" value="${esc(SR.q)}"></label><button class="btn alt">${t("search")}</button></form></div>
    ${cur ? `<p class="hint">${cur.locked ? tag(t("sr_locked"), "warn") + " " + t("sr_locked_hint") : ""}${cur.description ? " " + esc(cur.description) : ""}</p>` : ""}
    <div class="rowflex"><button type="button" class="btn" data-do="srAddFile">${t("sr_add_file")}</button>${mod ? `<button type="button" class="btn alt" data-do="srNewFolder">${t("sr_new_folder")}</button>` : ""}
    ${mod && cur ? `<button type="button" class="btn alt" data-do="srEditFolder" data-id="${cur.id}">${t("sr_edit_folder")}</button><button type="button" class="btn danger" data-do="srDelFolder" data-id="${cur.id}" data-name="${esc(cur.name)}">${t("sr_del_folder")}</button>` : ""}</div></div>`;
  const row = x => `<div class="cl"><div><b>${esc(x.title)}</b> ${tag(t(x.kind === "link" ? "link" : "file"))}${!SR.folder && x.folder_name ? " " + tag(x.folder_name) : ""}${x.description ? `<br><span dir="auto">${esc(x.description)}</span>` : ""}
    <br><span class="hint">${esc(x.uploader || "")} · ${srTime(x.created_at)}${x.file_name ? ` · <bdi>${esc(x.file_name)}</bdi>` : ""}</span></div>
    <div class="rowflex">${x.kind === "link" ? `<a class="btn sm" href="${esc(safeUrl(x.url))}" target="_blank" rel="noopener noreferrer">${t("open")}</a>` : `<button type="button" class="btn sm" data-do="srOpenFile" data-id="${x.id}" data-name="${esc(x.file_name || "file")}">${t("open")}</button>`}
    ${x.can_edit ? `<button type="button" class="btn sm alt" data-do="srEditFile" data-id="${x.id}">${t("edit")}</button><button type="button" class="btn sm danger" data-do="srDelFile" data-id="${x.id}" data-name="${esc(x.title)}">${t("delete")}</button>` : ""}</div></div>`;
  SR.files = files; SR.folders = fs.folders;
  return `${folders}<div class="panel"><p class="hint">${t("sr_guide_hint")}</p>${files.map(row).join("") || `<p>${t("empty")}</p>`}</div>`;
}
const srFolderChoices = (forAdd) => [["", t("sr_no_folder")], ...(SR.folders || []).filter(f => !forAdd || f.can_add).map(f => [String(f.id), f.name + (f.locked ? " 🔒" : "")])];
DO.srOpenFile = async d => { await viewFile(`/staff/files/${d.id}/file`, d.name); return false; };
DO.srAddFile = async () => {
  const cur = (SR.folders || []).find(f => String(f.id) === String(SR.folder) && f.can_add);
  const v = await ui.form(t("sr_add_file"), [
    {id: "title", label: t("title"), required: true, maxlength: 160}, {id: "description", label: t("description"), type: "textarea", rows: 3},
    {id: "folder_id", label: t("sr_folder"), type: "select", options: srFolderChoices(true), value: cur ? String(cur.id) : ""},
    {id: "file", label: t("file"), type: "file", accept: SR_ACCEPT}, {id: "url", label: t("sr_or_link"), type: "url", placeholder: "https://"}],
    {okText: t("save"), validate: x => (!!x.file === !!x.url) ? t("sr_file_or_link") : null});
  if (!v) return false;
  const fd = new FormData(); ["title", "description", "folder_id", "url"].forEach(k => fd.append(k, v[k] || "")); if (v.file) fd.append("file", v.file);
  await apiForm("/staff/files", fd); flash(t("saved"), true);
};
DO.srEditFile = async d => {
  const x = (SR.files || []).find(f => f.id === +d.id); if (!x) return false;
  const v = await ui.form(t("edit"), [{id: "title", label: t("title"), required: true, value: x.title, maxlength: 160}, {id: "description", label: t("description"), type: "textarea", rows: 3, value: x.description || ""},
    {id: "folder_id", label: t("sr_folder"), type: "select", options: srFolderChoices(false), value: x.folder_id ? String(x.folder_id) : ""}], {okText: t("save")});
  if (!v) return false;
  await api(`/staff/files/${d.id}`, "PATCH", {title: v.title, description: v.description, folder_id: v.folder_id || null}); flash(t("saved"), true);
};
DO.srDelFile = async d => { if (!await ui.confirm(t("sr_del_file_q"), {danger: true, okText: t("delete"), details: [d.name || ""]})) return false; await api(`/staff/files/${d.id}`, "DELETE"); };
const srFolderForm = (f = {}) => ui.form(f.id ? t("sr_edit_folder") : t("sr_new_folder"), [{id: "name", label: t("name"), required: true, maxlength: 80, value: f.name || ""},
  {id: "description", label: t("description"), type: "textarea", rows: 2, value: f.description || ""}, {id: "locked", label: t("sr_lock_label"), type: "checkbox", value: !!f.locked}], {okText: t("save")});
DO.srNewFolder = async () => { const v = await srFolderForm(); if (!v) return false; const r = await api("/staff/folders", "POST", v); SR.folder = String(r.id); flash(t("saved"), true); };
DO.srEditFolder = async d => { const f = (SR.folders || []).find(x => x.id === +d.id); const v = await srFolderForm(f); if (!v) return false; await api(`/staff/folders/${d.id}`, "PATCH", v); flash(t("saved"), true); };
DO.srDelFolder = async d => { if (!await ui.confirm(t("sr_del_folder_q"), {danger: true, okText: t("delete"), details: [d.name || ""]})) return false; await api(`/staff/folders/${d.id}`, "DELETE"); SR.folder = ""; };

// ---------- v0.8.73: test papers (the teacher who uploaded it, head teachers and admins only) ----------
const TP = {status: "", teacher: "", q: ""};
const TP_ACCEPT = ".pdf,.docx,.jpg,.jpeg,.png";
const TP_TAG = {submitted: "warn", changes: "bad", approved: "ok"};
const tpStatus = p => tag(t(p.status_text), TP_TAG[p.status] || "");
const tpBatch = p => p.batch_code ? `${esc(p.course_name || "")} ${esc(p.batch_code)}`.trim() : "";
async function tpBatchChoices() {
  const bl = await api("/batches").catch(() => []);
  return [["", t("No batch")], ...bl.filter(b => b.status !== "closed").map(b => [String(b.id), `${b.course_name || ""} ${b.code || ""}`.trim()])];
}
async function srPapers() {
  if (SR.paper) return tpDetail(SR.paper);
  const qs = new URLSearchParams(Object.entries({status: TP.status, teacher_id: TP.teacher, q: TP.q}).filter(([, v]) => v)).toString();
  const j = await api("/staff/papers" + (qs ? "?" + qs : ""));
  mount(() => {
    const f = $("#tp_f"); if (f) f.onsubmit = e => { e.preventDefault(); TP.q = val("tp_q"); TP.teacher = $("#tp_t") ? val("tp_t") : ""; render(); };
    const st = $("#tp_s"); if (st) st.onchange = () => { TP.status = st.value; render(); };
  });
  const n = j.counts, all = n.submitted + n.changes + n.approved;
  const sopts = [["", `${t("All")} (${all})`], ["submitted", `${t("To review")} (${n.submitted})`], ["changes", `${t("Needs changes")} (${n.changes})`], ["approved", `${t("Approved")} (${n.approved})`]];
  const filt = `<form id="tp_f" class="row"><label>${esc(t("status"))}<select id="tp_s">${sopts.map(([k, l]) => `<option value="${k}" ${TP.status === k ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></label>`
    + (j.sees_all ? `<label>${esc(t("Teacher"))}<select id="tp_t"><option value="">${esc(t("All teachers"))}</option>${j.teachers.map(x => `<option value="${x.id}" ${String(x.id) === TP.teacher ? "selected" : ""}>${esc(x.full_name)}</option>`).join("")}</select></label>` : "")
    + `<label>${esc(t("search"))}<input id="tp_q" value="${esc(TP.q)}" placeholder="${esc(t("Title"))}"></label><button class="btn alt">${esc(t("Show"))}</button></form>`;
  const row = p => `<div class="cl"><div><b>${esc(p.title)}</b> ${tpStatus(p)} ${p.version > 1 ? tag(t("Version {n}").replace("{n}", p.version)) : ""}`
    + `<br><span class="hint">${j.sees_all ? esc(p.teacher_name || t("Removed person")) + " · " : ""}${tpBatch(p) ? tpBatch(p) + " · " : ""}${p.test_date ? esc(t("Test on {d}").replace("{d}", p.test_date)) + " · " : ""}${srTime(p.updated_at || p.created_at)}${p.comments ? " · " + esc(t("{n} comments").replace("{n}", p.comments)) : ""}</span></div>`
    + `<button type="button" class="btn sm${p.status === "submitted" && j.can_review && !p.mine ? "" : " alt"}" data-do="tpOpen" data-id="${p.id}">${esc(t(p.status === "submitted" && j.can_review && !p.mine ? "Review" : "open"))}</button></div>`;
  const who = j.can_review ? t("tp_hint_review") : j.sees_all ? t("tp_hint_watch") : t("tp_hint_teacher");
  return `<div class="panel"><p class="hint">${esc(who)}${j.no_head ? " " + esc(t("tp_no_head")) : ""}</p><p><button type="button" class="btn" data-do="tpAdd">${esc(t("Upload a test paper"))}</button></p>${filt}</div>`
    + `<div class="panel">${j.papers.map(row).join("") || `<p>${esc(t(all ? "No papers match these filters." : "No test papers yet."))}</p>`}</div>`;
}
async function tpDetail(id) {
  let p;
  try { p = await api("/staff/papers/" + id); } catch (x) { SR.paper = null; return `<div class="panel"><p class="msg err">${esc(x.message)}</p><p><button type="button" class="btn alt" data-do="tpBack">${esc(t("back"))}</button></p></div>`; }
  SR.cur = p;
  mount(() => {
    const f = $("#tp_c"); if (!f) return;
    f.onsubmit = e => e.preventDefault();
    f.querySelectorAll("button[data-dec]").forEach(b => b.onclick = async () => {
      const dec = b.dataset.dec, body = val("tp_ct");
      if (dec === "changes" && !body) { showErr(f, t("Write what needs to change")); $("#tp_ct").focus(); return; }
      if (!dec && !body) { showErr(f, t("Write a comment")); $("#tp_ct").focus(); return; }
      busy(b, true);
      try { await api(`/staff/papers/${id}/comments`, "POST", {body, decision: dec || ""}); flash(t(dec === "approved" ? "Approved" : dec === "changes" ? "Changes asked" : "Comment sent"), true); render(); }
      catch (x) { showErr(f, x.message); } finally { busy(b, false); }
    });
  });
  const dec = {approved: ["Approved", "ok"], changes: ["Needs changes", "bad"]};
  const cm = x => `<li class="srm${x.mine ? " sr-me" : ""}"><div class="srh"><b>${esc(x.author || t("Removed person"))}</b>${x.author_role === "admin" ? " " + tag(t("sr_admin")) : x.author_head ? " " + tag(t("sr_head"), "ok") : ""} <span class="hint">${srTime(x.created_at)} · ${esc(t("Version {n}").replace("{n}", x.version || 1))}</span>${x.decision ? " " + tag(t(dec[x.decision][0]), dec[x.decision][1]) : ""}</div>${x.body ? `<div class="srb" dir="auto">${srLinks(x.body)}</div>` : ""}</li>`;
  const ver = (v, k) => `<div class="cl"><div><b>${esc(t("Version {n}").replace("{n}", v.version))}</b>${k === 0 ? " " + tag(t("Latest"), "ok") : ""}<br><span class="hint"><bdi>${esc(v.file_name || "")}</bdi> · ${esc(v.uploaded_by_name || "")} · ${srTime(v.created_at)}</span>${v.note ? `<br><span dir="auto">${esc(v.note)}</span>` : ""}</div>`
    + `<button type="button" class="btn sm${k === 0 ? "" : " alt"}" data-do="tpFile" data-id="${v.id}" data-name="${esc(v.file_name || "paper")}">${esc(t("open"))}</button></div>`;
  const facts = [p.mine ? "" : `${esc(t("Teacher"))}: <b>${esc(p.teacher_name || t("Removed person"))}</b>`, tpBatch(p) ? `${esc(t("Batch"))}: ${tpBatch(p)}` : "", p.test_date ? esc(t("Test on {d}").replace("{d}", p.test_date)) : "",
    p.reviewed_by_name ? esc(t("Last reviewed by {n}").replace("{n}", p.reviewed_by_name)) + " · " + srTime(p.reviewed_at) : ""].filter(Boolean).join(" · ");
  const acts = [p.can_upload ? `<button type="button" class="btn${p.status === "changes" ? "" : " alt"}" data-do="tpVersion">${esc(t("Upload corrected version"))}</button>` : "",
    p.can_edit ? `<button type="button" class="btn alt" data-do="tpEdit">${esc(t("edit"))}</button>` : "",
    p.can_delete ? `<button type="button" class="btn danger" data-do="tpDel">${esc(t("delete"))}</button>` : ""].join("");
  const box = `<form id="tp_c" class="srf"><label for="tp_ct">${esc(t(p.can_decide ? "Your review" : "Comment"))}</label><textarea id="tp_ct" rows="3" maxlength="4000" dir="auto" placeholder="${esc(t(p.can_decide ? "tp_review_ph" : p.mine ? "tp_reply_ph" : "Write a comment"))}"></textarea>`
    + `<div class="rowflex">${p.can_decide ? `<button type="button" class="btn" data-dec="approved">${esc(t("Approve"))}</button><button type="button" class="btn danger" data-dec="changes">${esc(t("Needs changes"))}</button>` : ""}<button type="button" class="btn alt" data-dec="">${esc(t(p.can_decide ? "Comment only" : "Send comment"))}</button></div>`
    + (p.mine && !p.can_decide && p.status !== "approved" ? `<p class="hint m0">${esc(t("tp_own_hint"))}</p>` : "") + `</form>`;
  return `<p><button type="button" class="btn sm alt" data-do="tpBack">← ${esc(t("All test papers"))}</button></p>`
    + `<div class="panel"><h2>${esc(p.title)} ${tpStatus(p)}</h2><p class="hint">${facts}</p>${p.notes ? `<p dir="auto">${esc(p.notes)}</p>` : ""}${acts ? `<div class="rowflex">${acts}</div>` : ""}</div>`
    + `<div class="panel"><h3>${esc(t("Versions"))}</h3>${p.versions.map(ver).join("")}</div>`
    + `<div class="panel"><h3>${esc(t("Review and comments"))}</h3>${p.comments.length ? `<ul class="srl tpl">${p.comments.map(cm).join("")}</ul>` : `<p class="hint">${esc(t("No comments yet."))}</p>`}${box}</div>`;
}
DO.tpOpen = d => { SR.paper = +d.id; };
DO.tpBack = () => { SR.paper = null; };
DO.tpFile = async d => { await viewFile(`/staff/papers/${SR.paper}/files/${d.id}`, d.name); return false; };
DO.tpAdd = async () => {
  const v = await ui.form(t("Upload a test paper"), [
    {id: "title", label: t("Title"), required: true, maxlength: 160, placeholder: t("tp_title_ph")},
    {id: "batch_id", label: t("Batch (optional)"), type: "select", options: await tpBatchChoices()},
    {id: "test_date", label: t("Test date (optional)"), type: "date"},
    {id: "notes", label: t("Notes for the head teacher (optional)"), type: "textarea", rows: 3},
    {id: "file", label: t("The paper (PDF, Word or photo)"), type: "file", accept: TP_ACCEPT, required: true}], {okText: t("Upload")});
  if (!v) return false;
  const fd = new FormData(); ["title", "batch_id", "test_date", "notes"].forEach(k => fd.append(k, v[k] || "")); fd.append("file", v.file);
  const r = await apiForm("/staff/papers", fd); flash(t("Sent for review"), true); SR.paper = r.id;
};
DO.tpVersion = async () => {
  const v = await ui.form(t("Upload corrected version"), [{id: "file", label: t("The corrected paper"), type: "file", accept: TP_ACCEPT, required: true},
    {id: "note", label: t("What did you change? (optional)"), type: "textarea", rows: 3}], {okText: t("Upload")});
  if (!v) return false;
  const fd = new FormData(); fd.append("file", v.file); fd.append("note", v.note || "");
  await apiForm(`/staff/papers/${SR.paper}/versions`, fd); flash(t("Sent for review"), true);
};
DO.tpEdit = async () => {
  const p = SR.cur; if (!p) return false;
  const v = await ui.form(t("edit"), [{id: "title", label: t("Title"), required: true, maxlength: 160, value: p.title},
    {id: "batch_id", label: t("Batch (optional)"), type: "select", options: await tpBatchChoices(), value: p.batch_id ? String(p.batch_id) : ""},
    {id: "test_date", label: t("Test date (optional)"), type: "date", value: p.test_date || ""},
    {id: "notes", label: t("Notes for the head teacher (optional)"), type: "textarea", rows: 3, value: p.notes || ""}], {okText: t("save")});
  if (!v) return false;
  await api(`/staff/papers/${p.id}`, "PATCH", {title: v.title, batch_id: v.batch_id || null, test_date: v.test_date || null, notes: v.notes}); flash(t("saved"), true);
};
DO.tpDel = async () => {
  const p = SR.cur; if (!p) return false;
  if (!await ui.confirm(t("tp_del_q"), {danger: true, okText: t("delete"), details: [p.title]})) return false;
  await api(`/staff/papers/${p.id}`, "DELETE"); SR.paper = null; flash(t("deleted"), true);
};

// ---------- head teachers (admins) ----------
async function srHeads(room) {
  const rows = room.teachers.map(x => `<div class="cl"><div><b>${esc(x.full_name)}</b> ${x.is_head ? tag(t("sr_head"), "ok") : ""}</div>
    <button type="button" class="btn sm${x.is_head ? " alt" : ""}" data-do="srHead" data-id="${x.id}" data-on="${x.is_head ? 0 : 1}" data-name="${esc(x.full_name)}">${t(x.is_head ? "sr_unmake_head" : "sr_make_head")}</button></div>`).join("");
  return `<div class="panel"><h2>${t("sr_heads")}</h2><p class="hint">${t("sr_heads_hint")}</p>${rows || `<p>${t("empty")}</p>`}</div>`;
}
DO.srHead = async d => {
  if (d.on === "1" && !await ui.confirm(t("sr_make_head_q"), {okText: t("sr_make_head"), details: [d.name || "", t("sr_heads_hint")]})) return false;
  await api("/staff/head", "POST", {user_id: +d.id, is_head: d.on === "1"}); flash(t("saved"), true);
};

views.staff_room = async () => {
  const room = await api("/staff/room"), adm = room.me.is_admin;
  if (S.srPaper) { SR.tab = "papers"; SR.paper = S.srPaper; S.srPaper = null; }   // v0.8.73: a notification opens that paper
  const items = [["chat", t("sr_chat")], ["guide", t("sr_guide")], ["papers", t("Test papers")], ...(adm ? [["heads", t("sr_heads")]] : [])];
  if (!items.some(i => i[0] === SR.tab)) SR.tab = "chat";
  if (SR.tab !== "chat") SR.older = null;
  const heads = room.members.filter(m => m.is_head).map(m => esc(m.full_name)).join(", ");
  const top = `<h1>${t("staff_room")}</h1><p class="hint">${t("sr_intro")} ${heads ? t("sr_head_is").replace("{n}", heads) : adm ? t("sr_no_head") : ""}${room.me.is_head ? " " + tag(t("sr_you_head"), "ok") : ""}</p>`
    + tabs({id: "sr", items, current: SR.tab, label: t("staff_room"), onSelect: k => { SR.tab = k; SR.older = null; SR.paper = null; }});
  const body = SR.tab === "guide" ? await srGuide() : SR.tab === "papers" ? await srPapers() : SR.tab === "heads" ? await srHeads(room) : await srChat(room);
  return top + body;
};
