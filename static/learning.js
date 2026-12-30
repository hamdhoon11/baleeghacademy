/* Phase 3 screens: home + Join class, attendance, assignments, progress, materials, classroom (teacher/admin), batches editor.
   Loaded after the main script and ui.js in index.html and reuses their helpers: API, S, t, esc, $, val, api, field, form, flash, render, signout, onSubmit, mount, go, ui. */
const mvToday = () => new Date(Date.now() + 5 * 3600e3).toISOString().slice(0, 10);  // Maldives date (UTC+5)
const pct = v => v == null ? "–" : v + "%";
const tag = (txt, cls = "") => `<span class="tag ${cls}">${esc(txt)}</span>`;
const safeUrl = u => /^https?:\/\//i.test(u || "") ? u : "#";
const DAYS7 = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const dayName = d => t("day_" + d);
const hhmm = b => b.start_time ? `<bdi dir="ltr">${esc(b.start_time)}${b.end_time ? "–" + esc(b.end_time) : ""}</bdi>` : "";   // v0.8.58: "16:00–17:30"

async function apiForm(path, fd, method = "POST") {   // uploads get 2 minutes instead of 20 s
  const r = await send(API + "/api" + path, {method, headers: {Authorization: "Bearer " + S.token}, body: fd}, 120000);
  const j = await r.json().catch(() => ({}));
  if (r.status === 401) { signout(); throw new Error(j.error); }
  if (r.status === 413 && !j.error) throw new Error(t("file_too_large_server"));
  if (!r.ok && !j.error && r.status >= 502) throw new Error(t("server_too_slow"));   // v0.8.42: the host cut the request off (its answer is not ours)
  if (!r.ok) throw new Error(j.error || "Something went wrong");
  return j;
}
// v0.8.42: an import file is sent in parts of IMP_PART rows (an enrolment row costs about 30 database queries), so that no request runs longer than the host allows (a long file used to end
// in "Something went wrong" half way). The results are put together; `onPart(done, total)` reports progress. If a part of a real import
// fails, what was saved so far is returned with `stopped`, so the screen can say exactly where it stopped.
const IMP_PART = 10;
async function importInParts(path, file, dry, onPart) {
  const sep = path.includes("?") ? "&" : "?";
  let off = 0, all = null;
  for (;;) {
    const fd = new FormData(); fd.append("file", file);
    let r;
    try { r = await apiForm(`${path}${sep}dry_run=${dry ? 1 : 0}&offset=${off}&limit=${IMP_PART}`, fd); }
    catch (x) {
      if (dry) throw x;
      if (!all) throw new Error(x.message + " " + t("xl_part_maybe"));
      all.stopped = {done: off, message: x.message}; return all;
    }
    if (!all) all = {...r, rows: [], ok: 0, rejected: 0, total: r.file_total};
    all.rows.push(...r.rows); all.ok += r.ok; all.rejected += r.rejected;
    if (r.next_offset == null) return all;
    off = r.next_offset;
    if (onPart) onPart(off, r.file_total);
  }
}
const impProgress = id => (done, total) => { const el = document.getElementById(id); if (el) el.textContent = t("xl_progress").replace("{a}", done).replace("{b}", total); };
const impStopped = r => r && r.stopped ? `<div class="msg err" role="alert">${esc(t("xl_stopped").replace("{a}", r.stopped.done).replace("{b}", r.total))} ${esc(r.stopped.message)}</div>` : "";
const download = (path, name) => fetchFile(path, {name});                        // always save
const viewFile = (path, name) => fetchFile(path, {name, preview: true});         // preview PDF/images, save other types

// one delegated handler for buttons (data-do) and selects/inputs (data-ch) so re-rendering never loses them
// Session 1: the button is disabled (aria-busy) while its request runs; on an error the screen is NOT redrawn and the message appears next to the button.
// A handler returns false when it has drawn what it needs itself (or navigated with go()).
const DO = {}, CH = {}, CT = {};
document.addEventListener("click", async e => {
  const b = e.target.closest("[data-do]");
  if (!b || !DO[b.dataset.do]) return;
  e.preventDefault();
  if (b.getAttribute("aria-busy") === "true") return;
  busy(b, true);
  let again = true;
  try { again = (await DO[b.dataset.do](b.dataset, b)) !== false; }
  catch (x) { busy(b, false); if (x.pending) { flash(x.message, true); render(); return; } if (b.isConnected) showErr(b, x.message); else { flash(x.message); render(); } return; }
  busy(b, false);
  if (again) { staleBadges(); S.refocus = {do: b.dataset.do, id: b.dataset.id}; render(); }
  else if (b.isConnected && (document.activeElement === document.body || !document.activeElement)) b.focus();
});
document.addEventListener("change", e => { const f = CH[e.target.dataset.ch]; if (f) f(e.target); });

// ---------- bulk actions (v0.8.37): tick rows, then one action for all of them ----------
// Each action calls the same route as the single button, one row at a time, so every check, reason and log line stays exactly as before.
const bulkSel = g => { S.bulk = S.bulk || {}; return S.bulk[g] || (S.bulk[g] = []); };
const bulkBox = (g, id, label) => `<input type="checkbox" class="bulk" data-g="${g}" value="${id}" aria-label="${esc(t("bulk_select") + ": " + label)}"${bulkSel(g).includes(+id) ? " checked" : ""}>`;
const bulkAll = (g, ids) => ids.length ? `<label class="inl bulk-all-l"><input type="checkbox" class="bulk-all" data-g="${g}" data-ids="${ids.join(",")}"${ids.every(i => bulkSel(g).includes(+i)) ? " checked" : ""}> ${t("bulk_all")}</label>` : "";
// ids: the rows on screen now. Anything ticked earlier that is no longer shown (another filter or search) is let go, so an action never reaches a hidden row.
const bulkBar = (g, actions, ids) => { const keep = (ids || []).map(Number); S.bulk = S.bulk || {}; S.bulk[g] = bulkSel(g).filter(i => keep.includes(i)); return bulkBarHtml(g, actions); };
const bulkBarHtml = (g, actions) => `<div class="bulkbar" data-bulkbar="${g}"${bulkSel(g).length ? "" : " hidden"} role="group" aria-label="${esc(t("bulk_actions"))}"><span><b data-bulkn>${bulkSel(g).length}</b> ${t("bulk_selected")}</span>`
  + actions.map(([k, label, danger]) => `<button class="btn sm${danger ? " danger" : ""}" data-do="${k}">${esc(t(label))}</button>`).join("") + `<button class="btn sm alt" data-do="bulkClear" data-g="${g}">${t("bulk_clear")}</button></div>`;
function bulkSync(g) {
  const n = bulkSel(g).length, bar = document.querySelector(`[data-bulkbar="${g}"]`);
  if (bar) { bar.hidden = !n; bar.querySelector("[data-bulkn]").textContent = n; }
  document.querySelectorAll(`.bulk-all[data-g="${g}"]`).forEach(a => { a.checked = a.dataset.ids.split(",").every(i => bulkSel(g).includes(+i)); });
  announce(t("bulk_n_selected").replace("{n}", n));
}
document.addEventListener("change", e => {
  const el = e.target, g = el.dataset && el.dataset.g; if (!g || !el.classList) return;
  if (el.classList.contains("bulk")) { const id = +el.value, sel = bulkSel(g).filter(x => x !== id); if (el.checked) sel.push(id); S.bulk[g] = sel; }
  else if (el.classList.contains("bulk-all")) {
    const ids = el.dataset.ids.split(",").map(Number);
    S.bulk[g] = el.checked ? [...new Set([...bulkSel(g), ...ids])] : bulkSel(g).filter(x => !ids.includes(x));
    document.querySelectorAll(`.bulk[data-g="${g}"]`).forEach(b => { b.checked = S.bulk[g].includes(+b.value); });
  } else return;
  bulkSync(g);
});
DO.bulkClear = d => { S.bulk[d.g] = []; };
async function bulkRun(g, fn) {   // runs fn(id) for every ticked row; a failure on one row does not stop the others
  const ids = [...bulkSel(g)]; let done = 0, held = 0; const bad = [];
  for (const id of ids) { try { await fn(id); done++; } catch (x) { if (x.pending) held++; else bad.push(x.message); } }   // v0.8.77: held = sent for approval
  S.bulk[g] = [];
  const why = [...new Set(bad)].slice(0, 3).join(" · ");
  flash(t("bulk_done").replace("{n}", done).replace("{m}", ids.length) + (held ? " " + t("rm_bulk_sent").replace("{n}", held) : "") + (bad.length ? ` ${t("bulk_failed").replace("{n}", bad.length)}: ${why}` : ""), !bad.length);
}

// ---------- shared pieces ----------
// dates and times stay left-to-right even inside Dhivehi (right-to-left) text, otherwise 15:56–16:56 reads backwards
const whenHtml = o => `${esc(o.date === mvToday() ? t("today") : dayName(o.weekday))} <bdi dir="ltr">${esc(o.date)} · ${esc(o.start_time)}–${esc(o.end_time)}</bdi>`;
// v0.8.82: a batch's test (kind "test") is shown in the class lists on its date, with no join button and no cancel button
const testWhen = o => `${esc(o.date === mvToday() ? t("today") : dayName(o.weekday))} <bdi dir="ltr">${esc(o.date)} · ${esc(o.start_time)}</bdi>`;
const testRow = o => `<div class="cl test"><div><b>${testWhen(o)}</b> ${tag(t("Test"), "warn")}<br>${esc(o.course_name)} · ${esc(o.batch_code)}</div></div>`;
const classRow = o => o.kind === "test" ? testRow(o) : `<div class="cl ${o.status === "cancelled" ? "off" : ""}"><div><b>${whenHtml(o)}</b> ${o.status === "cancelled" ? tag(t("class_cancelled"), "bad") : ""}${o.extra ? tag(t("extra")) : ""}${o.live ? tag(t("live_now"), "ok") : ""}<br>${esc(o.course_name)} · ${esc(o.batch_code)}${o.topic ? " · " + esc(o.topic) : ""}</div>${o.can_join ? `<a class="btn alt sm" href="${esc(safeUrl(o.meet_link))}" target="_blank" rel="noopener">${t("join")}</a>` : ""}</div>`;

// v0.8.82: batches whose last class has passed: "Classes ended on …", with the test date (or that the test has passed)
const endedHtml = (h, skip) => (h.classes_ended || []).filter(b => b.batch_id !== skip).map(b => `<p class="hint">${esc(b.course_name)} · ${esc(b.batch_code)}: ${esc(t("classes ended on {d}").replace("{d}", b.last_class_date))}${b.test_date
  ? ` · ${esc(t(b.test_done ? "test was on" : "test on"))} <b><bdi dir="ltr">${esc(b.test_date)}${b.test_time ? " · " + esc(b.test_time) : ""}</bdi></b>` : ""}</p>`).join("");
function nextCard(h) {
  const n = h.next_class;
  const warn = h.batches_without_schedule.length ? `<p class="hint">${esc(t("no_schedule_warn"))} ${esc(h.batches_without_schedule.map(b => b.course_name + " " + b.code).join(", "))}. ${esc(t("set_days_hint"))}</p>` : "";
  const ended = endedHtml(h, n && n.kind === "test" ? n.batch_id : null);   // the test card already says when that batch's classes ended
  if (n && n.kind === "test") return `<h2>${esc(t("Next: test"))}</h2><p class="bigtime">${testWhen(n)}</p><p>${esc(n.course_name)} · ${esc(n.batch_code)}${n.last_class_date ? `<br><span class="hint">${esc(t("classes ended on {d}").replace("{d}", n.last_class_date))}</span>` : ""}</p>${ended}${warn}`;
  if (!n) return `<h2>${t("next_class")}</h2>${ended ? "" : `<p>${t("no_next_class")}</p>`}${ended}${warn}`;
  const join = n.can_join ? `<a class="btn alt big" href="${esc(safeUrl(n.meet_link))}" target="_blank" rel="noopener">${t("join")}</a>` : n.meet_link ? `<p class="hint">${t("join_early_note")}</p>` : `<p class="hint">${t("no_meet_link")}</p>`;
  return `<h2>${t("next_class")}</h2><p class="bigtime">${whenHtml(n)} ${n.live ? tag(t("live_now"), "ok") : ""}</p><p>${esc(n.course_name)} · ${esc(n.batch_code)}${n.teacher_name ? " · " + esc(n.teacher_name) : ""}${n.topic ? "<br>" + esc(n.topic) : ""}</p>${join}${ended}${warn}`;
}
function weekList(h) {
  if (!h.week.length) return `<p>${t("empty")}</p>`;
  return h.week.map(classRow).join("");
}
const statusTag = a => {
  if (a.my.grade != null) return tag(t("graded"), "ok");
  if (a.my.submitted) return tag(t("submitted") + (a.my.is_late ? " · " + t("late_tag") : ""));
  if (a.kind === "test") return tag(t("test"));
  return tag(t("to_do"), "warn");
};

// ---------- home (student and teacher) ----------
views.home = async () => {
  const h = await api("/my/home");
  let html = `<h1>${t("home")}</h1><div class="panel next">${nextCard(h)}</div>`;
  if (S.user.role === "student") {
    html += `<div class="stats">${h.courses.map(c => `<div class="stat"><b>${pct(c.attendance_pct)}</b>${esc(c.course_name)} · ${t("attendance_pct")}<br><small>${t("avg_pct")}: ${pct(c.avg_pct)}</small></div>`).join("")}</div>`;
    html = html.replace(`<h1>${t("home")}</h1>`, `<h1>${t("home")}</h1>` + nextSteps(h));   // v0.8.35: "What to do next" first
  } else {
    html = html.replace(`<h1>${t("home")}</h1>`, `<h1>${t("home")}</h1>` + teacherToday(h));   // v0.8.35: today's classes with Take attendance
    const d = await api("/teacher/dashboard").catch(() => null);   // Session 19: the batch picked in the header (or all batches); same numbers as everywhere else
    if (d) {
      const card = (n, k) => `<div class="stat"><b>${n}</b>${t(k)}</div>`, A = d.assignments, C = d.classes;
      html += `<div class="stats">${card(d.batches.length, "dash_batches")}${card(d.students, "dash_students")}${card(C.held, "dash_held")}${card(C.upcoming, "dash_upcoming")}${card(A.given, "dash_assignments")}${card(A.tests, "dash_tests")}${card(d.tutorials.given, "dash_tutorials")}${card(A.submissions, "dash_submissions")}${card(A.pending_grading, "pending_grading")}${card(A.graded, "dash_graded")}${card(pct(d.attendance.pct), "attendance_pct")}${card(d.attendance.low_students, "low_att_students")}</div>`;
      html += `<div class="panel"><h2>${t("dash_batches")}</h2>${d.batches.map(b => `<div class="cl"><div><b>${esc(b.course_name)}</b> · ${esc(b.code)}<br><span class="hint">${esc(b.days || "")} ${hhmm(b)} · ${b.students} ${t("dash_students")}</span></div></div>`).join("") || `<p>${t("empty")}</p>`}</div>`;
      if (d.recent_activity.length) html += `<div class="panel"><h2>${t("dash_recent")}</h2>${d.recent_activity.map(r => `<div class="cl"><div>${esc(r.action.replace(/_/g, " "))}${r.detail ? " · " + esc(r.detail) : ""}<br><span class="hint"><bdi dir="ltr">${esc(fmtTime(r.at))}</bdi></span></div></div>`).join("")}</div>`;
    } else html += `<div class="stats"><div class="stat"><b>${h.to_grade}</b>${t("pending_grading")}</div><div class="stat"><b>${h.low_attendance.length}</b>${t("low_att_students")}</div></div>`;
    if (h.low_attendance.length) html += `<div class="panel"><h2>${t("low_att_students")}</h2>${h.low_attendance.map(s => `<div class="cl"><div><b>${esc(s.full_name)}</b><br>${esc(s.course_name)} · ${esc(s.batch_code)}</div>${tag(pct(s.pct), "bad")}</div>`).join("")}</div>`;
  }
  return html + `<div class="panel"><h2>${t("this_week")}</h2>${weekList(h)}</div>`;
};
DO.goA = d => { go({view: "assignments", aid: +d.id}); return false; };
// v0.8.35: the student's "What to do next": work to hand in (late first), new grades, new materials. The fee notice (fees.js) stays above it.
function nextSteps(h) {
  const items = [];
  (h.todo || []).forEach(a => items.push(`<div class="cl"><div><b>${esc(a.title)}</b> ${a.overdue ? tag(t("Late"), "bad") : ""}<br><span class="hint">${esc(a.course_name)} · ${a.due_date ? esc(t("due_date")) + " <bdi dir=\"ltr\">" + esc(a.due_date) + "</bdi>" : esc(t("no_due"))}</span></div><button class="btn sm" data-do="goA" data-id="${a.id}">${t("Hand in")}</button></div>`));
  if ((h.todo_count || 0) > (h.todo || []).length) items.push(`<p class="hint">${esc(t("and_n_more").replace("{n}", h.todo_count - h.todo.length))} <button class="linkbtn" data-do="goTab" data-v="assignments">${t("assignments")}</button></p>`);
  (h.new_grades || []).forEach(g => items.push(`<div class="cl"><div><b>${esc(g.title)}</b> ${tag(t("New grade"), "ok")}<br><span class="hint">${esc(g.course_name)} · ${esc(g.grade)} / ${esc(g.max_points)}</span></div><button class="btn sm alt" data-do="goA" data-id="${g.id}">${t("open")}</button></div>`));
  (h.new_materials || []).forEach(m => items.push(`<div class="cl"><div><b>${esc(m.title)}</b> ${tag(t("New material"))}<br><span class="hint">${esc(m.course_name)} · <bdi dir="ltr">${esc(fmtDate(m.created_at))}</bdi></span></div><button class="btn sm alt" data-do="goTab" data-v="materials">${t("open")}</button></div>`));
  return `<div class="panel" id="nextp"><h2>${t("What to do next")}</h2>${items.join("") || `<p class="msg ok">${esc(t("nothing_to_do"))}</p>`}</div>`;
}
// v0.8.35: the teacher's classes today, each with Take attendance (or Attendance taken), and the grading queue
function teacherToday(h) {
  const rows = (h.today || []).filter(o => o.status !== "cancelled").map(o => `<div class="cl"><div><b>${esc(o.course_name)} · ${esc(o.batch_code)}</b><br><span class="hint"><bdi dir="ltr">${esc(o.start_time)}–${esc(o.end_time)}</bdi></span></div>`
    + (o.attendance_taken ? `<div class="rowflex">${tag("✓ " + t("Attendance taken"), "ok")}<button class="btn sm alt" data-do="takeAtt" data-b="${o.batch_id}">${t("edit")}</button></div>`
      : `<button class="btn sm${o.started ? "" : " alt"}" data-do="takeAtt" data-b="${o.batch_id}">${t("Take attendance")}</button>`) + `</div>`).join("");
  const grade = h.to_grade ? `<div class="cl"><div><b>${h.to_grade}</b> ${esc(t("pending_grading"))}</div><button class="btn sm" data-do="goGrade">${t("open")}</button></div>` : "";
  const tut = h.tut_to_grade ? `<div class="cl"><div><b>${h.tut_to_grade}</b> ${esc(t("tut_answers_to_grade"))}</div><button class="btn sm" data-do="goTab" data-v="tutorials">${t("open")}</button></div>` : "";
  return `<div class="panel" id="todayp"><h2>${t("Today")}</h2>${rows || `<p class="hint">${esc(t("no_class_today"))}</p>`}${grade}${tut}</div>`;
}
DO.goTab = d => { openTab(d.v); return false; };
DO.takeAtt = d => {
  const b = +d.b;
  if ((S.mine || []).some(x => x.id === b)) { S.sb = b; sessionStorage.setItem("sb", b); } else S.cb = b;
  openTab("classroom", {ct: "attendance", adate: null, aid: null}); return false;
};
DO.goGrade = () => { openTab("classroom", {ct: "assignments", aid: null}); return false; };

// ---------- student: assignments ----------
views.assignments = async () => {
  const list = await api("/assignments");
  const a = list.find(x => x.id === S.aid);
  if (a) {
    const m = a.my;
    const fileLink = m.has_file ? `<button class="btn sm" data-do="dlSub" data-id="${m.submission_id}" data-name="${esc(m.file_name || "file")}">${esc(m.file_name || t("download"))}</button>` : "";
    const done = m.grade != null ? `<div class="msg ok"><b>${t("grade")}: ${m.grade}/${a.max_points}</b>${m.feedback ? "<br>" + esc(m.feedback) : ""}</div>` : "";
    let action;
    if (m.grade != null) action = `<p class="hint">${t("graded_locked")}</p>`;
    else action = `${a.kind === "test" ? `<p class="hint">${t("test_note")}</p>` : ""}${m.submitted ? `<p class="hint">${t("resubmit_note")}</p>` : ""}<label>${t("your_answer")}<textarea id="atext" rows="5">${esc(m.text_answer || "")}</textarea></label><br><label>${t("attach_file")}<input type="file" id="afile" accept=".pdf,.jpg,.jpeg,.png,.docx,.mp3,.m4a,.mp4"></label><br><button class="btn" data-do="submitA" data-id="${a.id}">${t("submit")}</button>`;
    return `${crumbFor(a.title, {aid: null})}<h1>${t("assignments")}</h1><div class="panel" data-detail><button class="btn sm alt" data-do="backA">${t("back")}</button><h2>${esc(a.title)} ${statusTag(a)}</h2><p>${esc(a.course_name)} · ${a.due_date ? esc(t("due_date")) + " " + esc(a.due_date) : t("no_due")} · ${a.max_points} pts</p><p class="pre">${esc(a.description || "")}</p>${a.has_attachment ? `<p><button class="btn sm" data-do="dlAtt" data-id="${a.id}" data-name="${esc(a.attachment_name || "file")}">${t("attachment_from_teacher")}: ${esc(a.attachment_name || "")}</button></p>` : ""}${done}${m.submitted ? `<p class="hint">${t("submitted")}${m.is_late ? " · " + t("late_tag") : ""}</p>${m.text_answer ? `<p class="pre">${esc(m.text_answer)}</p>` : ""}${fileLink}` : ""}<div class="mt1">${action}</div></div>`;
  }
  return `<h1>${t("assignments")}</h1>` + (list.length ? list.map(x => `<div class="panel cl"><div><b>${esc(x.title)}</b> ${statusTag(x)}<br>${esc(x.course_name)} · ${x.due_date ? esc(t("due_date")) + " " + esc(x.due_date) : t("no_due")}</div><button class="btn sm" data-do="goA" data-id="${x.id}">${t(x.my.grade == null && !x.my.submitted ? "submit_work" : "open")}</button></div>`).join("") : `<p>${t("empty")}</p>`);
};
DO.backA = () => { navBack({aid: null}); return false; };
DO.dlAtt = async d => { await viewFile("/assignments/" + d.id + "/attachment", d.name); return false; };
DO.dlSub = async d => { await viewFile("/submissions/" + d.id + "/file", d.name); return false; };
DO.submitA = async d => {
  const fd = new FormData(); fd.append("text", $("#atext").value);
  const f = $("#afile").files[0]; if (f) fd.append("file", f);
  await apiForm("/assignments/" + d.id + "/submit", fd);
  flash(t("saved"), true);
};

// ---------- results per course (v0.8.89): the parts of the final mark, as the course is set up. Used by Progress and Student information ----------
const resStat = c => { const r = c.result;
  if (!r) return `<div class="stat"><b>${pct(c.avg_pct)}</b>${t("avg_pct")}</div>`;
  if (r.final) return `<div class="stat"><b>${r.final.total} / 100</b>${t("Final result")} ${tag(t(r.final.passed ? "Pass mark reached" : "Below the pass mark"), r.final.passed ? "ok" : "bad")}</div>`;
  return `<div class="stat"><b>${r.out_of ? `${r.earned} / ${r.out_of}` : "–"}</b>${t("Marks so far")}</div>`; };
const resItem = i => `<li><span dir="auto">${esc(i.title)}</span>: ${i.grade != null ? `<b>${i.grade} / ${i.max_points}</b>` : tag(t(i.status), i.status === "submitted" ? "" : "warn")}${i.feedback ? `<br><span class="hint" dir="auto">${esc(i.feedback)}</span>` : ""}</li>`;
const resPanel = r => { const f = r.final, live = Object.fromEntries(r.parts.map(p => [p.part, p])), ps = f ? f.parts : r.parts;
  return `<div class="res">${ps.map(p => { const items = (live[p.part] || {}).items || [];
      return `<div class="cl"><div><b>${t("rp_" + p.part)}</b>${items.length ? `<ul class="resl">${items.map(resItem).join("")}</ul>` : `<br><span class="hint">${t("No marks yet")}</span>`}</div><b class="resm">${p.marks == null ? "–" : p.marks} / ${p.weight}</b></div>`; }).join("")}</div>
    <p class="hint">${esc(t(f ? "res_final_hint" : "res_sofar_hint").replace("{p}", f ? f.pass_mark : r.pass_mark))}</p>
    ${r.other.length ? `<h3>${t("Other marks (not part of the final mark)")}</h3><ul class="resl">${r.other.map(resItem).join("")}</ul>` : ""}`; };

// ---------- student: progress (attendance + grades) ----------
views.progress = async () => {
  const [gr, at] = await Promise.all([api("/my/grades"), api("/my/attendance")]);
  const A = Object.fromEntries(at.map(x => [x.batch_id, x]));
  return `<h1>${t("progress")}</h1>` + (gr.map(c => {
    const a = A[c.batch_id] || {recent: []};
    return `<div class="panel"><h2>${esc(c.course_name)} · ${esc(c.batch_code)}</h2><div class="stats"><div class="stat"><b>${pct(a.pct)}</b>${t("attendance_pct")} ${a.low ? tag(t("low_attendance"), "bad") : ""}</div>${resStat(c)}</div>
      <p>${a.recent.map(r => tag(r.date.slice(5) + " " + t(r.status), r.status === "absent" ? "bad" : r.status === "present" ? "ok" : "")).join(" ") || t("empty")}</p>
      ${c.result ? resPanel(c.result) : c.items.length ? `<table><thead><tr><th>${t("title")}</th><th>${t("kind")}</th><th>${t("due_date")}</th><th>${t("status")}</th><th>${t("grade")}</th><th>${t("teacher_comment")}</th></tr></thead><tbody>${c.items.map(i => `<tr><td>${esc(i.title)}</td><td>${t("ty_" + i.type)}</td><td>${esc(i.due_date || "–")}</td><td>${tag(t(i.status === "graded" ? "graded" : i.status === "submitted" ? "submitted" : "pending"), i.status === "graded" ? "ok" : i.status === "submitted" ? "" : "warn")}</td><td>${i.grade != null ? i.grade + "/" + i.max_points : "–"}</td><td>${i.feedback ? esc(i.feedback) : "–"}</td></tr>`).join("")}</tbody></table>` : `<p>${t("empty")}</p>`}</div>`;
  }).join("") || `<p>${t("empty")}</p>`);
};

// ---------- course outline, rules and regulations (v0.8.84): the office uploads; teachers and students open them ----------
const docFor = d => d.scope === "all" ? t("cd_all") : d.scope === "course" ? esc(d.course_name) + " · " + t("cd_course") : t("batch") + " " + esc(d.batch_code);
const docRow = (d, canDelete) => `<div class="cl"><div><b dir="auto">${esc(d.title)}</b> ${tag(t("cd_" + d.kind))}<br><span class="hint">${docFor(d)} · <bdi dir="ltr">${esc((d.created_at || "").slice(0, 10))}</bdi></span>${d.note ? `<br><span dir="auto">${esc(d.note)}</span>` : ""}</div><div><button class="btn sm" data-do="cdOpen" data-id="${d.id}" data-name="${esc(d.file_name || "file")}">${t("open")}</button>${canDelete ? ` <button class="btn sm alt" data-do="cdDel" data-id="${d.id}" data-t="${esc(d.title)}" data-s="${d.scope}">${t("delete")}</button>` : ""}</div></div>`;
DO.cdOpen = async d => { await viewFile("/class-docs/" + d.id + "/file", d.name); return false; };
DO.cdDel = async d => {
  if (!await ui.confirm(t("confirm_delete"), {danger: true, details: [d.t, ...(d.s === "batch" ? [] : [t(d.s === "all" ? "cd_del_all" : "cd_del_course")])]})) return false;
  await api("/class-docs/" + d.id, "DELETE"); flash(t("saved"), true);
};

// ---------- materials list (student view; teachers manage in classroom) ----------
const matRow = (m, canDelete) => `<div class="cl"><div><b>${esc(m.title)}</b> ${tag(m.kind === "link" ? t("link") : t("file"))}<br>${esc(m.course_name)} · ${esc(m.batch_code)}${m.uploader ? " · " + esc(m.uploader) : ""} · ${esc((m.created_at || "").slice(0, 10))}${m.description ? "<br>" + esc(m.description) : ""}</div><div>${m.kind === "link" ? `<a class="btn sm" href="${esc(safeUrl(m.url))}" target="_blank" rel="noopener noreferrer">${t("open")}</a>` : `<button class="btn sm" data-do="dlMat" data-id="${m.id}" data-name="${esc(m.file_name || "file")}">${t("download")}</button>`}${canDelete ? ` <button class="btn sm alt" data-do="delMat" data-id="${m.id}">${t("delete")}</button>` : ""}</div></div>`;
views.materials = async () => {
  const [list, docs] = await Promise.all([api("/materials"), api("/class-docs")]);
  return `<h1>${t("materials")}</h1>${docs.length ? `<div class="panel" id="cdp"><h2>${t("class_docs")}</h2>${docs.map(d => docRow(d, false)).join("")}</div><h2>${t("Class materials")}</h2>` : ""}<div class="panel">${list.map(m => matRow(m, false)).join("") || `<p>${t("empty")}</p>`}</div>`;
};
DO.dlMat = async d => { await viewFile("/materials/" + d.id + "/file", d.name); return false; };
DO.delMat = async d => { if (!await ui.confirm(t("confirm_delete"), {danger: true})) return false; await api("/materials/" + d.id, "DELETE"); flash(t("saved"), true); };

// ---------- classroom (teacher: own batches; admin: all batches) ----------
CH.batch = async el => {
  if (S.attDirty && !await ui.confirm(t("att_unsaved"), {okText: t("Discard changes")})) { el.value = S.cb; return; }
  S.cb = +el.value; S.aid = null; S.adate = null; render();
};
// Session 14: changing the date with marks not yet saved asks first
CH.adate = async el => {
  if (S.attAsking) return;   // a date field can send "change" twice in a row: ask once
  if (S.attDirty) {
    S.attAsking = true;
    const go_ = await ui.confirm(t("att_unsaved"), {okText: t("Discard changes")}).finally(() => { S.attAsking = false; });
    if (!go_) { el.value = S.adate || mvToday(); return; }
  }
  S.adate = el.value; render();
};
DO.ctab = d => { S.ct = d.v; S.aid = null; };
const ctSelect = async k => { if (S.attDirty && !await ui.confirm(t("att_unsaved"), {okText: t("Discard changes")})) return false; S.ct = k; S.aid = null; };

views.classroom = async () => {
  S.attDirty = false;   // a redraw replaces the attendance marks, so nothing is "unsaved" any more
  const bs = await api("/batches");
  if (!bs.length) return `<h1>${t("classroom")}</h1><div class="panel"><p>${t("empty")}</p></div>`;
  if (S.user.role === "teacher" && bs.some(b => b.id === S.sb)) S.cb = S.sb;   // a teacher works in the batch chosen in the header (Session 15)
  if (!bs.some(b => b.id === S.cb)) S.cb = bs[0].id;
  const tab = CT[S.ct] && (S.ct !== "final_test" || S.user.role !== "admin" || S.user.tabs.includes("final_test")) ? S.ct : "attendance", b = bs.find(x => x.id === S.cb);
  const sel = S.user.role === "teacher" ? `<h2>${esc(b.course_name)} · ${esc(b.code)}</h2>` : `<label>${t("select_batch")}<select data-ch="batch">${bs.map(x => `<option value="${x.id}" ${x.id === S.cb ? "selected" : ""}>${esc(x.course_name)} · ${esc(x.code)}${S.user.role === "admin" && x.teacher_name ? " (" + esc(x.teacher_name) + ")" : ""}</option>`).join("")}</select></label>`;
  const keys = ["attendance", "assignments", "gradebook", "class_docs", "materials", "recordings", "schedule", ...(S.user.role !== "admin" || S.user.tabs.includes("final_test") ? ["final_test"] : [])];   // v0.8.85: an admin needs the Final test area
  const body = await CT[tab](b);
  const sa = tab === "assignments" && S.aid ? (S.ctAssign || {}) : null;   // the open assignment's title, for the breadcrumb
  return `${sa && sa.title ? crumb([{label: t("classroom"), patch: {aid: null}}, {label: sa.title}]) : ""}<h1>${t("classroom")}</h1><div class="panel">${sel}</div>${tabs({id: "classroom", items: keys.map(k => [k, t(k)]), current: tab, onSelect: ctSelect, label: t("classroom")})}` + body;
};

// ---------- All classes (v0.8.90): every teacher's classes, to look at only. The same screens as Classroom, given a batch marked `ro` (read only):
// they leave out every form and button that changes something. The server refuses those changes too (learning.py reads_all). ----------
const AC_KEYS = ["attendance", "assignments", "gradebook", "class_docs", "materials", "recordings", "tutorials", "schedule", "final_test"];
views.all_classes = async () => {
  S.attDirty = false;
  const list = await api("/all-classes"), b = list.find(x => x.id === S.ac);
  if (b) {
    const keys = AC_KEYS.filter(k => k !== "tutorials" || S.user.tabs.includes("tutorials")), tab = keys.includes(S.act) ? S.act : "attendance";
    const body = await (tab === "tutorials" ? acTutorials(b) : CT[tab]({...b, ro: true}));
    const name = `${b.course_name} · ${b.code}`;
    return `${crumbFor(name, {ac: null, aid: null})}<h1>${esc(name)}</h1><div class="panel"><p class="m0">${t("teacher")}: <b dir="auto">${esc(b.teacher_name || "–")}</b> ${tag(t("View only"))}</p></div>${tabs({id: "all_classes", items: keys.map(k => [k, t(k)]), current: tab, onSelect: k => { S.act = k; S.aid = null; }, label: t("all_classes")})}` + body;
  }
  mount(() => { const f = $("#acf"); if (f) f.onsubmit = e => { e.preventDefault(); S.acq = {q: val("ac_q"), tid: val("ac_t"), closed: $("#ac_c").checked}; render(); }; });
  const f = S.acq || {}, q = (f.q || "").toLowerCase();
  const teachers = [...new Map(list.filter(x => x.teacher_id).map(x => [x.teacher_id, x.teacher_name])).entries()].sort((a, c) => String(a[1]).localeCompare(String(c[1])));
  const shown = list.filter(x => (f.closed || x.status !== "closed") && (!f.tid || String(x.teacher_id) === f.tid) && (!q || `${x.course_name} ${x.code} ${x.teacher_name || ""}`.toLowerCase().includes(q)));
  const courses = [...new Map(shown.map(x => [x.course_id, x.course_name])).entries()];
  const row = x => `<div class="cl"><div><b>${esc(x.code)}</b> ${x.mine ? tag(t("Your class"), "ok") : ""}${x.status === "closed" ? tag(t("closed")) : ""}<br><span class="hint">${t("teacher")}: <span dir="auto">${esc(x.teacher_name || "–")}</span> · ${esc(x.days ? x.days.split(",").map(dayName).join(", ") : "–")} ${hhmm(x)} · ${esc(t("{n} students").replace("{n}", x.students))}</span></div><button class="btn sm" data-do="acOpen" data-id="${x.id}" aria-label="${esc(t("open") + ": " + x.course_name + " " + x.code)}">${t("open")}</button></div>`;
  return `<h1>${t("all_classes")}</h1><p class="hint">${t("ac_hint")}</p>${S.user.tabs.includes("staff_room") ? `<p><button class="btn" data-do="acPapers">${t("Test papers from all teachers")}</button></p>` : ""}
    <div class="panel"><form id="acf" class="row"><label>${t("search")}<input id="ac_q" value="${esc(f.q || "")}"></label><label>${t("teacher")}<select id="ac_t"><option value="">${t("All teachers")}</option>${teachers.map(([i, n]) => `<option value="${i}" ${String(i) === f.tid ? "selected" : ""}>${esc(n)}</option>`).join("")}</select></label><label class="inl"><input type="checkbox" id="ac_c" ${f.closed ? "checked" : ""}> ${t("Show closed classes")}</label><button class="btn alt">${t("Show")}</button></form></div>
    ${courses.map(([i, n]) => `<div class="panel"><h2>${esc(n)}</h2>${shown.filter(x => x.course_id === i).map(row).join("")}</div>`).join("") || `<div class="panel"><p>${t(list.length ? "no_match" : "empty")}</p></div>`}`;
};
DO.acOpen = d => { go({ac: +d.id, aid: null}); return false; };
DO.acPapers = () => { SR.tab = "papers"; SR.paper = null; openTab("staff_room"); return false; };
async function acTutorials(b) {
  const list = await api(`/tutorials?batch_id=${b.id}&limit=100`), open = list.find(x => x.id === S.topen && x.can_view_answers);
  const panel = open ? answersList({...await api("/tutorials/" + open.id + "/submissions"), view_only: true}) : "";
  return list.map(x => `<div class="panel"><b dir="auto">${esc(x.title)}</b><br><span class="hint">${esc(x.uploader)} · ${esc((x.created_at || "").slice(0, 10))}</span>${x.text ? `<p class="pre" dir="auto">${esc((S.tfull || {})[x.id] ?? x.text)}${x.text_truncated && (S.tfull || {})[x.id] == null ? `… <button class="btn sm" data-do="readTut" data-id="${x.id}">${t("read_more")}</button>` : ""}</p>` : ""}
    <div class="rowflex">${x.has_file ? `<button class="btn sm" data-do="dlTut" data-id="${x.id}" data-name="${esc(x.file_name || "file")}">${t("download")}: ${esc(x.file_name || t("file"))}</button>` : ""}${x.url ? `<a class="btn sm" href="${esc(safeUrl(x.url))}" target="_blank" rel="noopener noreferrer">${t("open")} ${t("link")}</a>` : ""}${x.can_view_answers ? `<button class="btn sm alt" data-do="openT" data-id="${x.id}">${open && open.id === x.id ? t("close") : `${t("tutorial_answers")} (${x.answer_count || 0})`}</button>` : ""}</div>${open && open.id === x.id ? panel : ""}</div>`).join("") || `<div class="panel"><p>${t("empty")}</p></div>`;
}
const attTable = sm => `<div class="panel"><h2>${t("attendance_pct")} (${t("classes_held")}: ${sm.classes_held})</h2><table><thead><tr><th>${t("student")}</th><th>${t("present")}</th><th>${t("late")}</th><th>${t("absent")}</th><th>${t("excused")}</th><th>${t("attendance_pct")}</th></tr></thead><tbody>${sm.students.map(s => `<tr><td>${esc(s.full_name)}</td><td>${s.present}</td><td>${s.late}</td><td>${s.absent}</td><td>${s.excused}</td><td>${pct(s.pct)} ${s.low ? tag(t("low_attendance"), "bad") : ""}</td></tr>`).join("")}</tbody></table></div>`;

CT.attendance = async b => {
  const date = S.adate || mvToday();
  mount(() => { const p = $("#attp"); if (p) p.addEventListener("change", e => { if (e.target.matches(".seg input")) S.attDirty = true; }); });
  const [r, sm] = await Promise.all([api(`/batches/${b.id}/attendance?date=${date}`), api(`/batches/${b.id}/attendance/summary`)]);
  const cancelled = r.session && r.session.status === "cancelled";
  if (b.ro) return `<div class="panel" id="attp"><h2>${t("attendance")}</h2><div class="rowflex row"><label>${t("date")}<input type="date" id="adate" data-ch="adate" value="${date}" max="${mvToday()}"></label></div>${r.session && r.session.topic ? `<p>${t("topic")}: <span dir="auto">${esc(r.session.topic)}</span></p>` : ""}${cancelled ? `<div class="msg err">${t("class_cancelled")}</div>` : ""}
    ${!cancelled && r.students.length && !r.students.some(s => s.status) ? `<p class="hint">${t("No attendance was taken on this date.")}</p>` : ""}${r.students.map(s => `<div class="cl"><b>${esc(s.full_name)}</b><span>${s.status ? tag(t(s.status), s.status === "absent" ? "bad" : s.status === "present" ? "ok" : "") : "–"}</span></div>`).join("") || `<p>${t("empty")}</p>`}</div>` + attTable(sm);
  const list = r.students.map(s => `<div class="cl"><b>${esc(s.full_name)}</b><div class="seg" role="radiogroup" aria-label="${esc(s.full_name)}">${["present", "late", "absent", "excused"].map(k => `<label><input type="radio" name="att_${s.id}" value="${k}" ${(s.status || "present") === k ? "checked" : ""}><span>${t(k)}</span></label>`).join("")}</div></div>`).join("");
  return `<div class="panel" id="attp"><h2>${t("attendance")}</h2><div class="rowflex row"><label>${t("date")}<input type="date" id="adate" data-ch="adate" value="${date}" max="${mvToday()}"></label><label>${t("topic")}<input id="atopic" value="${esc((r.session && r.session.topic) || "")}"></label></div>
    ${cancelled ? `<div class="msg err">${t("class_cancelled")}</div>` : ""}<p class="hint">${t("high_attendance_note")}</p>${r.students.length && !cancelled ? `<p><button type="button" class="btn sm alt" data-do="attAllPresent">${t("Mark all present")}</button></p>` : ""}${list || `<p>${t("empty")}</p>`}${r.students.length && !cancelled ? `<button class="btn" data-do="saveAtt">${t("save_attendance")}</button>` : ""}</div>
    ${attTable(sm)}`;
};
DO.saveAtt = async () => {
  const recs = [...document.querySelectorAll(".seg input:checked")].map(i => ({student_id: +i.name.slice(4), status: i.value}));
  await api(`/batches/${S.cb}/attendance`, "POST", {date: S.adate || mvToday(), topic: $("#atopic").value.trim() || null, records: recs});
  S.attDirty = false;
  flash(t("att_saved_n").replace("{n}", recs.length), true);
};
DO.attAllPresent = () => { document.querySelectorAll('#attp .seg input[value="present"]').forEach(i => { i.checked = true; }); S.attDirty = true; announce(t("att_all_present_done")); return false; };

// v0.8.89: the type decides the part of the final mark it counts in
const TYPES = () => ["assignment", "classwork", "test", "final_test"].map(k => [k, t("ty_" + k)]);
DO.saveType = async d => { await api("/assignments/" + d.id, "PATCH", {kind: val("akx")}); flash(t("saved"), true); };
CT.assignments = async b => {
  const list = await api(`/assignments?batch_id=${b.id}`);
  const sel = list.find(x => x.id === S.aid);
  S.ctAssign = sel || null;
  mount(() => {
    $("#am") && ($("#am").value = 100);
    onSubmit("fa", async () => {
      const fd = new FormData(); fd.append("title", val("at")); fd.append("kind", val("ak")); if (val("ad")) fd.append("due_date", val("ad")); fd.append("max_points", val("am")); fd.append("description", $("#adesc").value.trim());
      const file = $("#aatt").files[0]; if (file) fd.append("file", file);
      await apiForm(`/batches/${b.id}/assignments`, fd);
    });
  });
  let html = b.ro ? "" : `<div class="panel"><h2>${t("create_assignment")}</h2>${form("fa", field("at", "title") + field("ak", "kind", "", TYPES()) + field("ad", "due_date", "date") + field("am", "max_points", "number") + `<label class="full">${t("description")}<textarea id="adesc" rows="4"></textarea></label><label class="full">${t("assignment_file")}<input type="file" id="aatt" accept=".pdf,.jpg,.jpeg,.png,.docx,.pptx,.xlsx,.mp3,.m4a,.mp4"></label><p class="full m0 hint">${t("assignment_hint")}</p>`, "create_assignment")}</div>`;
  html += `<div class="panel"><table><thead><tr><th>${t("title")}</th><th>${t("kind")}</th><th>${t("due_date")}</th><th>${t("submitted")}</th><th>${t("graded")}</th><th></th></tr></thead><tbody>${list.map(a => `<tr><td>${esc(a.title)}${a.has_attachment ? " " + tag(t("file")) : ""}</td><td>${t("ty_" + a.type)}</td><td>${esc(a.due_date || "–")}</td><td>${a.submitted_count}/${a.student_count}</td><td>${a.graded_count}/${a.student_count}</td><td><button class="btn sm" data-do="selA" data-id="${a.id}">${t("submissions")}</button>${b.ro ? "" : ` <button class="btn sm alt" data-do="delA" data-id="${a.id}">${t("delete")}</button>`}</td></tr>`).join("")}</tbody></table>${list.length ? "" : `<p>${t("empty")}</p>`}</div>`;
  if (sel) {
    const s = await api(`/assignments/${sel.id}/submissions`);
    if (b.ro) return html + `<div class="panel" data-detail id="gradep"><h2>${esc(s.assignment.title)} · ${s.assignment.max_points} pts</h2>${s.assignment.description ? `<p class="pre" dir="auto">${esc(s.assignment.description)}</p>` : ""}${sel.has_attachment ? `<p><button class="btn sm" data-do="acAtt" data-id="${sel.id}" data-name="${esc(sel.attachment_name || "file")}">${esc(sel.attachment_name || t("download"))}</button></p>` : ""}${s.students.map(r => `<div class="sub"><div><b>${esc(r.full_name)}</b> ${r.submitted ? tag(t("submitted") + (r.is_late ? " · " + t("late_tag") : ""), r.is_late ? "warn" : "ok") : tag(t("not_submitted"), "warn")} ${r.grade != null ? tag(`${t("grade")} ${r.grade}/${s.assignment.max_points}`, "ok") : ""}</div>${r.text_answer ? `<p class="pre" dir="auto">${esc(r.text_answer)}</p>` : ""}${r.has_file ? `<button class="btn sm" data-do="dlSub" data-id="${r.submission_id}" data-name="${esc(r.file_name || "file")}">${esc(r.file_name || t("download"))}</button>` : ""}${r.feedback ? `<p>${t("feedback")}: <span dir="auto">${esc(r.feedback)}</span></p>` : ""}</div>`).join("") || `<p>${t("empty")}</p>`}</div>`;
    const editable = s.students.some(r => !(r.grade != null && !s.can_edit_grades));
    html += `<div class="panel" data-detail id="gradep" data-can-edit="${s.can_edit_grades ? 1 : 0}"><h2>${esc(s.assignment.title)} · ${s.assignment.max_points} pts</h2>${s.assignment.from_final_test ? "" : `<div class="rowflex row"><label>${t("kind")}<select id="akx">${TYPES().map(([k, l]) => `<option value="${k}" ${k === s.assignment.type ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></label><button type="button" class="btn sm alt" data-do="saveType" data-id="${sel.id}">${t("Change type")}</button></div>`}${editable ? `<p><button type="button" class="btn alt" data-do="saveGAll" data-aid="${sel.id}">${t("Save all")}</button> <span class="hint">${t("save_all_hint")}</span></p>` : ""}${s.students.map(r => `<div class="sub" data-sid="${r.student_id}" data-name="${esc(r.full_name)}"><div><b>${esc(r.full_name)}</b> ${r.submitted ? tag(t("submitted") + (r.is_late ? " · " + t("late_tag") : ""), r.is_late ? "warn" : "ok") : tag(t("not_submitted"), "warn")}</div>${r.text_answer ? `<p class="pre">${esc(r.text_answer)}</p>` : ""}${r.has_file ? `<button class="btn sm" data-do="dlSub" data-id="${r.submission_id}" data-name="${esc(r.file_name || "file")}">${esc(r.file_name || t("download"))}</button>` : ""}
      <div class="row" style="display:flex;gap:.5rem;flex-wrap:wrap;align-items:end;margin-top:.4rem">${(() => { const lock = r.grade != null && !s.can_edit_grades ? "disabled" : ""; return `<label style="flex:0 0 110px">${t("grade")} /${s.assignment.max_points}<input type="number" step="0.5" min="0" max="${s.assignment.max_points}" id="g_${r.student_id}" value="${r.grade ?? ""}" data-orig="${esc(r.grade ?? "")}" ${lock}></label><label>${t("feedback")}<input id="f_${r.student_id}" value="${esc(r.feedback || "")}" data-orig="${esc(r.feedback || "")}" ${lock}></label>` + (lock ? `<span class="hint">${t("grade_locked_teacher")}</span>` : `<button class="btn sm" data-do="saveG" data-sid="${r.student_id}" data-aid="${sel.id}">${t("save_grade")}</button><span class="saved" id="gs_${r.student_id}" hidden>✓ ${t("saved")}</span>`); })()}</div></div>`).join("")}</div>`;
    html += impBox("grades", t("xl_imp_grades") + " · " + s.assignment.title, {query: "assignment_id=" + sel.id});   // v0.8.38: the template is this class list
  }
  return html;
};
DO.acAtt = async d => { await viewFile("/assignments/" + d.id + "/attachment", d.name); return false; };
DO.selA = d => { go({aid: +d.id}); return false; };
DO.delA = async d => { if (!await ui.confirm(t("confirm_delete"), {danger: true})) return false; await api("/assignments/" + d.id, "DELETE"); if (S.aid === +d.id) closeDetail({aid: null}); flash(t("saved"), true); };
// Session 14: a grade is saved in place: no redraw, the cursor stays where it was, a "Saved" mark appears next to the row
async function saveOneGrade(aid, sid) {
  const g = $("#g_" + sid), f = $("#f_" + sid);
  await api(`/assignments/${aid}/grades`, "POST", {student_id: +sid, grade: g.value, feedback: f.value});
  g.dataset.orig = g.value; f.dataset.orig = f.value;
  const m = $("#gs_" + sid); if (m) m.hidden = false;
  if (g.value !== "" && $("#gradep").dataset.canEdit !== "1") {   // a saved grade is locked for a teacher without "Change saved grades", as a redraw would show it
    g.disabled = f.disabled = true;
    const btn = document.querySelector(`[data-do="saveG"][data-sid="${sid}"]`);
    if (btn) { const had = document.activeElement === btn || document.activeElement === document.body, h = document.createElement("span"); h.className = "hint"; h.textContent = t("grade_locked_teacher"); btn.replaceWith(h); if (had && m) { m.tabIndex = -1; m.focus(); } }   // keep the cursor in this row
  }
}
DO.saveG = async d => { await saveOneGrade(d.aid, d.sid); announce(t("saved")); return false; };
DO.saveGAll = async d => {
  const rows = [...document.querySelectorAll("#gradep .sub[data-sid]")].filter(r => { const g = $("#g_" + r.dataset.sid), f = $("#f_" + r.dataset.sid); return g && !g.disabled && (g.value !== g.dataset.orig || f.value !== f.dataset.orig); });
  let n = 0;
  for (const r of rows) {
    try { await saveOneGrade(d.aid, r.dataset.sid); n++; }
    catch (x) { throw new Error(`${r.dataset.name}: ${x.message}` + (n ? ` (${t("grades_saved_n").replace("{n}", n)})` : "")); }
  }
  announce(n ? t("grades_saved_n").replace("{n}", n) : t("nothing_to_save"));
  const m = document.createElement("span"); m.className = "saved"; m.setAttribute("data-err", ""); m.textContent = " ✓ " + (n ? t("grades_saved_n").replace("{n}", n) : t("nothing_to_save"));
  const old = document.querySelector("#gradep .saved[data-err]"); if (old) old.remove();
  document.querySelector('#gradep [data-do="saveGAll"]').after(m);
  return false;
};

DO.xlAtt = async d => { const m = val("xl_am") || mvToday().slice(0, 7), x = d.x || "xlsx"; await fetchFile(`/batches/${d.b}/attendance.${x}?month=${m}`, {name: `attendance-${d.c}-${m}.${x}`}); return false; };   // v0.8.48: .pdf too
CT.gradebook = async b => {
  const [g, r] = await Promise.all([api(`/batches/${b.id}/gradebook`), api(`/results/${b.id}`)]);
  const mine = S.user.role === "teacher" && !b.ro ? (await api(`/my/given-grades?batch_id=${b.id}`)).grades : [];
  const given = mine.length ? `<div class="panel"><h2>${t("grades_i_gave")}</h2><table><thead><tr><th>${t("student")}</th><th>${t("title")}</th><th>${t("grade")}</th><th>${t("feedback")}</th></tr></thead><tbody>${mine.map(x => `<tr><td>${esc(x.full_name)}</td><td>${esc(x.title)}</td><td>${x.grade}/${x.max_points}</td><td>${esc(x.feedback || "–")}</td></tr>`).join("")}</tbody></table></div>` : "";
  const mo = mvToday().slice(0, 7);
  const xl = `<div class="panel"><h2>${t("xl_downloads")}</h2><div class="rowflex row"><button type="button" class="btn sm alt" data-do="xlGet" data-p="/batches/${b.id}/gradebook" data-n="gradebook-${esc(b.code)}" data-x="xlsx">${t("xl_gradebook")}</button><button type="button" class="btn sm alt" data-do="xlGet" data-p="/batches/${b.id}/gradebook" data-n="gradebook-${esc(b.code)}" data-x="pdf">${t("Gradebook PDF")}</button>
    <label>${t("fx_month")}<input id="xl_am" type="month" value="${mo}"></label><button type="button" class="btn sm alt" data-do="xlAtt" data-b="${b.id}" data-c="${esc(b.code)}">${t("xl_attendance")}</button><button type="button" class="btn sm alt" data-do="xlAtt" data-b="${b.id}" data-c="${esc(b.code)}" data-x="pdf">${t("Attendance PDF")}</button></div></div>`;
  return resBatch(b, r) + given + xl + `<div class="panel"><h2>${t("gradebook")}</h2><table><thead><tr><th>${t("student")}</th><th>${t("graded_items")}</th><th>${t("avg_pct")}</th><th>${t("attendance_pct")}</th></tr></thead><tbody>${g.map(s => `<tr><td>${esc(s.full_name)}</td><td>${s.graded_items}</td><td>${pct(s.avg_pct)}</td><td>${pct(s.attendance_pct)} ${s.low_attendance ? tag(t("low_attendance"), "bad") : ""}</td></tr>`).join("")}</tbody></table>${g.length ? "" : `<p>${t("empty")}</p>`}</div>`;
};

// v0.8.89: the final mark of each student, by the parts the course is set up with. An admin publishes; until then students see their marks so far
const resWhy = s => s.not_ready.map(w => (w.why === "to_grade" ? t("res_to_grade").replace("{n}", w.n) : t("No mark yet")) + ": " + t("rp_" + w.part)).join("; ");
function resBatch(b, r) {
  const adm = S.user.role === "admin", ready = r.students.filter(s => s.if_published), pub = r.students.filter(s => s.final).length;
  S.resInfo = {ready: ready.length, not: r.students.length - ready.length, zero: ready.reduce((n, s) => n + s.missing, 0), pub};
  if (!r.parts.length) return `<div class="panel" id="resp"><h2>${t("Results")}</h2><p>${t(adm ? "res_none_admin" : "res_none_teacher")}</p></div>`;
  const state = s => (s.final ? `<b>${s.final.total}</b> ${tag(t(s.final.passed ? "Pass mark reached" : "Below the pass mark"), s.final.passed ? "ok" : "bad")}${s.changed ? " " + tag(t("Marks changed since"), "warn") : ""}` : "")
    + (s.not_ready.length ? `<div class="hint">${esc(resWhy(s))}</div>` : s.final ? "" : tag(t("Ready to publish"), "ok")) + (s.missing ? `<div class="hint">${esc(t("res_missing").replace("{n}", s.missing))}</div>` : "");
  return `<div class="panel" id="resp"><h2>${t("Results")}</h2><p class="hint">${esc(t("res_batch_hint").replace("{p}", r.pass_mark))}</p>
    ${r.students.length ? `<table><thead><tr><th>${t("student")}</th>${r.parts.map(p => `<th>${t("rp_" + p.part)} /${p.weight}</th>`).join("")}<th>${t("Marks so far")}</th><th>${t("attendance_pct")}</th><th>${t("Final result")}</th></tr></thead><tbody>${r.students.map(s => `<tr><td>${esc(s.full_name)}</td>${s.parts.map(p => `<td>${p.marks == null ? "–" : p.marks}</td>`).join("")}<td>${s.out_of ? `${s.earned} / ${s.out_of}` : "–"}</td><td>${pct(s.attendance_pct)}</td><td><div>${state(s)}</div></td></tr>`).join("")}</tbody></table>` : `<p>${t("empty")}</p>`}
    ${adm ? `<p><button type="button" class="btn" data-do="resPub" data-b="${b.id}">${t(pub ? "Publish again" : "Publish final results")}</button>${pub ? ` <button type="button" class="btn alt" data-do="resBack" data-b="${b.id}">${t("Take results back")}</button>` : ""}</p>` : `<p class="hint">${t("An admin publishes the final results.")}</p>`}</div>`;
}
DO.resPub = async d => {
  const i = S.resInfo;
  if (i.ready && !await ui.confirm(t("Publish the final results to the students?"), {details: [t("res_c_ready").replace("{n}", i.ready), ...(i.not ? [t("res_c_not").replace("{n}", i.not)] : []), ...(i.zero ? [t("res_c_zero").replace("{n}", i.zero)] : [])]})) return false;
  const r = await api(`/results/${d.b}/publish`, "POST", {});
  flash(t("res_published").replace("{n}", r.published), true);
};
DO.resBack = async d => {
  if (!await ui.confirm(t("Take back the final results of this batch?"), {danger: true, details: [t("Students then see only their marks so far. You can publish again later.")]})) return false;
  await api(`/results/${d.b}/withdraw`, "POST", {}); flash(t("saved"), true);
};

// v0.8.84: admins upload and delete; teachers only read (the server checks it too)
CT.class_docs = async b => {
  const adm = S.user.role === "admin", list = await api(`/class-docs?batch_id=${b.id}`);
  if (adm) mount(() => {
    $("#cd_k").onchange = e => { $("#cd_s").value = e.target.value === "rules" ? "all" : "course"; };   // the usual choice; it can be changed
    onSubmit("fcd", async () => {
      const file = $("#cd_f").files[0]; if (!file) throw new Error(t("cd_choose_file"));
      const fd = new FormData(); fd.append("kind", val("cd_k")); fd.append("scope", val("cd_s")); fd.append("batch_id", b.id); fd.append("title", val("cd_t")); fd.append("note", val("cd_n")); fd.append("file", file);
      await apiForm("/class-docs", fd);
    });
  });
  const add = adm ? `<div class="panel"><h2>${t("cd_upload")}</h2>${form("fcd", field("cd_k", "kind", "", [["outline", t("cd_outline")], ["rules", t("cd_rules")]])
    + field("cd_s", "cd_who", "", [["course", t("cd_opt_course").replace("{c}", b.course_name)], ["batch", t("cd_opt_batch").replace("{b}", b.code)], ["all", t("cd_opt_all")]])
    + field("cd_t", "cd_title") + field("cd_n", "cd_note") + `<label>${t("file")}<input type="file" id="cd_f" accept=".pdf,.docx,.pptx,.jpg,.jpeg,.png"></label>`, "upload")}<p class="hint">${t("cd_hint")}</p></div>` : "";
  const part = k => { const x = list.filter(d => d.kind === k); return `<div class="panel" id="cd_${k}"><h2>${t("cd_" + k)}</h2>${x.map(d => docRow(d, adm)).join("") || `<p>${t("cd_none")}</p>`}</div>`; };
  return add + part("outline") + part("rules");
};

CT.materials = async b => {
  const list = await api(`/materials?batch_id=${b.id}`);
  mount(() => onSubmit("fm", async () => { const fd = new FormData(); fd.append("title", val("mt")); fd.append("description", val("md")); if (val("mu")) fd.append("url", val("mu")); const file = $("#mf").files[0]; if (file) fd.append("file", file); await apiForm(`/batches/${b.id}/materials`, fd); }));
  if (b.ro) return `<div class="panel">${list.map(m => matRow(m, false)).join("") || `<p>${t("empty")}</p>`}</div>`;
  return `<div class="panel"><h2>${t("materials")}</h2><form class="row" id="fm">${field("mt", "title")}${field("md", "description")}<label>${t("file")}<input type="file" id="mf" accept=".pdf,.jpg,.jpeg,.png,.docx,.pptx,.xlsx,.mp3,.m4a,.mp4"></label>${field("mu", "url", "url")}<button class="btn alt">${t("upload")}</button></form><p class="hint">${t("file_or_link")}</p></div><div class="panel">${list.map(m => matRow(m, true)).join("") || `<p>${t("empty")}</p>`}</div>`;
};

CT.schedule = async b => {
  const d0 = mvToday(), d1 = new Date(Date.now() + 5 * 3600e3 + 14 * 864e5).toISOString().slice(0, 10);
  const tl = await api(`/timetable?batch_id=${b.id}&from=${d0}&to=${d1}`);
  const canLinks = !b.ro && (S.user.permissions == null || S.user.permissions.includes("class_links"));   // the server checks it too
  mount(() => onSubmit("fx", () => api(`/batches/${b.id}/sessions`, "POST", {date: val("xd"), start_time: val("xt") || undefined, topic: val("xp") || undefined, ...(canLinks && val("xm") ? {meet_link: val("xm")} : {})})));
  const none = !(b.days && b.start_time);
  const linkPanel = `<div class="panel"><h2>${t("class_link")}</h2>${b.meet_link ? `<p><a href="${esc(safeUrl(b.meet_link))}" target="_blank" rel="noopener noreferrer">${esc(b.meet_link)}</a></p>` : `<p class="hint">${t("no_meet_link")}</p>`}
    ${canLinks ? `<div class="rowflex row"><label class="full">${t("meet")}<input type="url" id="ml" value="${esc(b.meet_link || "")}" placeholder="https://meet.google.com/..."></label><button class="btn" data-do="saveLink">${t("save")}</button></div><p class="hint">${t("class_link_hint")}</p>` : b.ro ? "" : `<p class="hint">${t("class_link_locked")}</p>`}</div>`;
  return `${linkPanel}<div class="panel"><h2>${t("schedule")}</h2><p>${esc(b.days ? b.days.split(",").map(dayName).join(", ") : "–")} · ${hhmm(b) || "–"}</p>${b.last_class_date ? `<p class="hint">${esc(t(b.last_class_date < mvToday() ? "classes ended on {d}" : "Last class: {d}").replace("{d}", b.last_class_date))}${b.test_date ? " · " + esc(t("test on")) + ` <bdi dir="ltr">${esc(b.test_date)}${b.test_time ? " " + esc(b.test_time) : ""}</bdi>` : ""}</p>` : ""}${none ? `<div class="msg err">${t("no_schedule_warn")} ${esc(b.course_name)} ${esc(b.code)}. ${t("set_days_hint")}</div>` : ""}${tl.map(o => o.kind === "test" ? testRow(o) : `<div class="cl ${o.status === "cancelled" ? "off" : ""}"><div><b>${whenHtml(o)}</b> ${o.status === "cancelled" ? tag(t("class_cancelled"), "bad") : ""}${o.extra ? tag(t("extra")) : ""}${o.own_link ? tag(t("own_link")) : ""}${o.topic ? "<br>" + esc(o.topic) : ""}</div><div>${canLinks && o.own_link ? `<button class="btn sm" data-do="rmOneLink" data-date="${o.date}" data-time="${o.start_time}">${t("remove_class_link")}</button> ` : ""}${b.ro ? "" : `<button class="btn sm alt" data-do="setSess" data-date="${o.date}" data-time="${o.start_time}" data-st="${o.status === "cancelled" ? "scheduled" : "cancelled"}">${t(o.status === "cancelled" ? "reinstate" : "cancel_class")}</button>`}</div></div>`).join("") || `<p>${t("empty")}</p>`}</div>
    ${b.ro ? "" : `<div class="panel"><h2>${t("add_class")}</h2>${form("fx", field("xd", "date", "date") + field("xt", "time", "time") + field("xp", "topic") + (canLinks ? field("xm", "one_off_link", "url") + `<p class="full m0 hint">${t("one_off_link_hint")}</p>` : ""), "add")}</div>`}`;
};
DO.saveLink = async () => { await api(`/batches/${S.cb}/meet-link`, "PUT", {meet_link: val("ml")}); flash(t("saved"), true); };
DO.rmOneLink = async d => { await api(`/batches/${S.cb}/sessions`, "POST", {date: d.date, start_time: d.time, meet_link: ""}); flash(t("saved"), true); };
DO.setSess = async d => { await api(`/batches/${S.cb}/sessions`, "POST", {date: d.date, start_time: d.time, status: d.st}); flash(t("saved"), true); };

// ---------- recordings (Session 5): teachers add a Google Drive link per batch; students of that batch open it ----------
const recRow = (r, canDelete) => `<div class="cl"><div><b>${esc(r.title)}</b><br><bdi dir="ltr">${esc(r.recorded_on)}</bdi> · ${esc(r.course_name)} · ${esc(r.batch_code)}${r.added_by ? " · " + esc(r.added_by) : ""}</div><div><a class="btn sm" href="${esc(safeUrl(r.url))}" target="_blank" rel="noopener noreferrer">${t("open")}</a>${r.download_url ? ` <a class="btn sm alt" href="${esc(safeUrl(r.download_url))}" target="_blank" rel="noopener noreferrer">${t("download")}</a>` : ""}${canDelete ? ` <button class="btn sm alt" data-do="delRec" data-id="${r.id}">${t("delete")}</button>` : ""}</div></div>`;
views.recordings = async () => {
  const list = await api("/recordings");
  return `<h1>${t("recordings")}</h1><p class="hint">${t("recordings_student_hint")}</p><div class="panel">${list.map(r => recRow(r, false)).join("") || `<p>${t("empty")}</p>`}</div>`;
};
CT.recordings = async b => {
  const list = await api(`/recordings?batch_id=${b.id}`);
  const canAdd = !b.ro && (S.user.permissions == null || S.user.permissions.includes("add_recordings"));   // the server checks it too
  mount(() => onSubmit("fr", () => api(`/batches/${b.id}/recordings`, "POST", {title: val("rt"), recorded_on: val("rd"), url: val("ru")})));
  return `${b.ro ? "" : canAdd ? `<div class="panel"><h2>${t("add_recording")}</h2>${form("fr", field("rt", "title") + field("rd", "class_date", "date") + field("ru", "drive_link", "url") + `<p class="full m0 hint">${t("recording_hint")}</p>`, "add")}</div>` : `<div class="panel"><p class="hint">${t("recording_locked")}</p></div>`}
    <div class="panel"><h2>${t("recordings")}</h2>${list.map(r => recRow(r, canAdd)).join("") || `<p>${t("empty")}</p>`}</div>`;
};
DO.delRec = async d => { if (!await ui.confirm(t("confirm_delete"), {danger: true})) return false; await api("/recordings/" + d.id, "DELETE"); flash(t("saved"), true); };

// ---------- tutorials: teachers and admins post; students read, download and send an answer; the poster and admins read the answers ----------
DO.dlTut = async d => { await viewFile("/tutorials/" + d.id + "/file", d.name); return false; };
DO.readTut = async d => { S.tfull = S.tfull || {}; S.tfull[d.id] = (await api("/tutorials/" + d.id)).text; };
DO.moreTut = () => { S.tlimit = (S.tlimit || 30) + 30; };
DO.delTut = async d => { if (!await ui.confirm(t("confirm_delete"), {danger: true})) return false; await api("/tutorials/" + d.id, "DELETE"); if (S.topen === +d.id) S.topen = null; flash(t("saved"), true); };
DO.openT = d => { S.topen = S.topen === +d.id ? null : +d.id; };   // opens or closes the answer box (student) or the answers list (teacher/admin) under one tutorial
DO.dlTAns = async d => { await viewFile("/tutorial-submissions/" + d.id + "/file", d.name); return false; };
DO.sendTAns = async d => {
  const text = $("#tans_x").value.trim(), file = $("#tans_f").files[0];
  if (!text && !file) throw new Error(t("tutorial_answer_need"));   // an error keeps what the student typed (Session 1)
  const fd = new FormData(); fd.append("text", text); if (file) fd.append("file", file);
  await apiForm("/tutorials/" + d.id + "/submission", fd);
  flash(t("answer_sent"), true);
};
const answerBox = (x, mine) => `<div class="sub"><h3>${t("your_answer")}</h3>
  ${mine ? `<p class="hint">${t("answered")} · <bdi dir="ltr">${esc((mine.submitted_at || "").slice(0, 16))}</bdi></p>` : ""}
  ${mine && mine.graded_at ? `<div class="msg ok"><b>${x.max_points != null ? t("grade") + ": " + gradeTxt(mine.grade, x.max_points) : t("tut_comment")}</b>${mine.feedback ? `<br>${esc(mine.feedback)}` : ""}</div>` : ""}
  <p class="hint">${t("tutorial_answer_hint")}</p>
  <label>${t("your_answer")}<textarea id="tans_x" rows="5" maxlength="10000">${esc((mine && mine.text_answer) || "")}</textarea></label>
  ${mine && mine.has_file ? `<p>${t("your_file")}: <button class="btn sm" data-do="dlTAns" data-id="${mine.id}" data-name="${esc(mine.file_name || "file")}">${esc(mine.file_name || t("download"))}</button></p>` : ""}
  <label>${t("attach_file")}<input type="file" id="tans_f" accept=".pdf,.jpg,.jpeg,.png,.docx,.mp3,.m4a,.mp4"></label>
  <p><button class="btn" data-do="sendTAns" data-id="${x.id}">${t(mine ? "send_answer_again" : "send_answer")}</button></p></div>`;
// v0.8.37: tutorial grading. Answers waiting for a grade come first; a saved grade is changed only by an admin or a teacher with "edit_grades"
const gradeTxt = (g, mx) => mx == null ? "" : `${+g}/${mx}`;
const ansGrade = (r, a) => {
  const mx = r.tutorial.max_points, done = !!a.graded_at, locked = done && !r.can_edit_grades;
  const shown = done ? `<p>${mx != null ? tag(t("grade") + " " + gradeTxt(a.grade, mx), "ok") + " " : ""}${a.feedback ? esc(a.feedback) : ""} <span class="hint">${esc(a.graded_by_name || "")}</span>${a.changed_after_grading ? " " + tag(t("tut_changed_after"), "warn") : ""}</p>` : "";
  if (r.view_only) return shown;   // v0.8.90: another teacher's tutorial, to look at
  if (locked) return shown + `<p class="hint">${t("tut_grade_locked")}</p>`;
  return shown + `<div class="rowflex row">${mx != null ? `<label style="flex:0 1 130px">${t("grade")} (${t("out_of")} ${mx})<input id="tg_${a.id}" type="number" min="0" max="${mx}" step="0.5" inputmode="decimal" value="${done && a.grade != null ? +a.grade : ""}"></label>` : ""}
    <label style="flex:1 1 220px">${t(mx != null ? "feedback" : "tut_comment")}<input id="tc_${a.id}" maxlength="2000" value="${esc(a.feedback || "")}"></label>
    <button class="btn sm" data-do="tGrade" data-id="${a.id}" data-mx="${mx ?? ""}">${t(done ? "tut_update_grade" : "tut_save_grade")}</button></div>`;
};
DO.tGrade = async d => {
  const g = d.mx ? $("#tg_" + d.id).value.trim() : "", fb = $("#tc_" + d.id).value.trim();
  if (d.mx && g === "") throw new Error(t("tut_grade_need"));
  if (!d.mx && !fb) throw new Error(t("tut_comment_need"));
  await api(`/tutorial-submissions/${d.id}/grade`, "POST", {grade: d.mx ? g : null, feedback: fb}); flash(t("saved"), true);
};
const answersList = (r) => `<div class="sub"><h3>${t("tutorial_answers")} (${r.submissions.length})</h3>${r.submissions.map(a => `<div class="bk cl" data-ans="${a.id}"><div style="flex:1"><b>${esc(a.full_name)}</b> ${a.graded_at ? "" : tag(t("tut_to_grade"), "warn")} <span class="hint"><bdi dir="ltr">${esc((a.submitted_at || "").slice(0, 16))}</bdi></span>${a.text_answer ? `<p class="pre">${esc(a.text_answer)}</p>` : ""}${a.has_file ? `<p><button class="btn sm" data-do="dlTAns" data-id="${a.id}" data-name="${esc(a.file_name || "file")}">${t("download")}: ${esc(a.file_name || t("file"))}</button></p>` : ""}${ansGrade(r, a)}</div></div>`).join("") || `<p>${t("no_answers_yet")}</p>`}</div>`;

views.tutorials = async () => {
  const f = S.tf || {}, q = new URLSearchParams();
  const tch = S.user.role === "teacher";   // Session 18: a teacher has no course selector; the header batch decides (the server limits the list to their own batches)
  if (f.course && !tch) q.set("course_id", f.course); if (f.q) q.set("q", f.q);
  const lim = S.tlimit || 30; q.set("limit", lim);
  const [list, courses] = await Promise.all([api("/tutorials?" + q), S.courses ? S.courses : api("/courses").then(c => (S.courses = c)).catch(() => [])]);
  // the one tutorial that is open: load its answer (student) or all its answers (teacher/admin)
  const open = list.find(x => x.id === S.topen && (x.can_submit || x.can_view_answers));
  let panel = "";
  if (open && open.can_submit) panel = answerBox(open, (await api("/tutorials/" + open.id + "/submission")).submission);
  else if (open && open.can_view_answers) panel = answersList(await api("/tutorials/" + open.id + "/submissions"));
  mount(() => {
    const ff = $("#tff"); if (ff) { if ($("#tf_c")) $("#tf_c").value = f.course || ""; ff.onsubmit = e => { e.preventDefault(); S.tf = {course: $("#tf_c") ? val("tf_c") : "", q: val("tf_q")}; S.tlimit = 30; render(); }; }
    onSubmit("tfp", async () => {
      const fd = new FormData(); fd.append("title", val("tp_t")); fd.append("text", $("#tp_x").value.trim());
      if (val("tp_u")) fd.append("url", val("tp_u")); const pc = tch ? ((S.mine || []).find(b => b.id === S.sb) || {}).course_id : val("tp_c"); if (pc) fd.append("course_id", pc);
      const file = $("#tp_f").files[0]; if (file) fd.append("file", file);
      fd.append("max_points", val("tp_m"));
      await apiForm("/tutorials", fd);
    });
  });
  const opts = [["", "-"], ...courses.map(c => [c.id, c.name + (c.level ? " " + c.level : "")])];
  const card = x => {
    const isOpen = open && open.id === x.id;
    const ms = x.my_submission;
    const status = x.can_submit ? (ms ? (ms.graded ? tag(x.max_points != null ? t("grade") + " " + gradeTxt(ms.grade, x.max_points) : t("tut_commented"), "ok") : tag(t("answered"), "ok")) : tag(t("not_answered"), "warn"))
      : x.can_view_answers && x.ungraded_count ? tag(t("tut_n_to_grade").replace("{n}", x.ungraded_count), "warn") : "";
    const act = x.can_submit ? `<button class="btn sm alt" data-do="openT" data-id="${x.id}">${isOpen ? t("close") : t(x.my_submission ? "edit_answer" : "answer_tutorial")}</button>`
      : x.can_view_answers ? `<button class="btn sm alt" data-do="openT" data-id="${x.id}">${isOpen ? t("close") : t("tutorial_answers") + " (" + (x.answer_count || 0) + ")"}</button>` : "";
    return `<div class="panel"><div class="cl"><div><b>${esc(x.title)}</b> ${status}${!x.accepts_answers ? tag(t("older_post")) : ""}<br><span class="hint">${esc(x.uploader)} · ${esc(t(x.uploader_role))} · ${esc((x.created_at || "").slice(0, 10))}${x.course_name ? " · " + esc(x.course_name) : ""}</span></div>${x.can_delete ? `<button class="btn sm alt" data-do="delTut" data-id="${x.id}">${t("delete")}</button>` : ""}</div>
    ${x.text ? `<p class="pre">${esc((S.tfull || {})[x.id] ?? x.text)}${x.text_truncated && (S.tfull || {})[x.id] == null ? `… <button class="btn sm" data-do="readTut" data-id="${x.id}">${t("read_more")}</button>` : ""}</p>` : ""}<div class="seg">${x.has_file ? `<button class="btn sm" data-do="dlTut" data-id="${x.id}" data-name="${esc(x.file_name || "file")}">${t("download")}: ${esc(x.file_name || t("file"))}</button>` : ""}${x.url ? `<a class="btn sm" href="${esc(safeUrl(x.url))}" target="_blank" rel="noopener noreferrer">${t("open")} ${t("link")}</a>` : ""}${act}</div>${isOpen ? panel : ""}</div>`;
  };
  const canPost = S.user && ["admin", "teacher"].includes(S.user.role) && (S.user.permissions == null || S.user.permissions.includes("create_tutorials"));
  return `<h1>${t("tutorials")}</h1><p class="hint">${t("tutorials_intro")}</p>
    ${canPost ? `<div class="panel"><h2>${t("share_tutorial")}</h2><form id="tfp" class="row">${field("tp_t", "title")}${tch ? "" : field("tp_c", "course_optional", "", opts)}
      <label class="full">${t("tutorial_text")}<textarea id="tp_x" rows="5" maxlength="8000"></textarea></label>
      <label>${t("file")}<input type="file" id="tp_f" accept=".pdf,.jpg,.jpeg,.png,.docx,.pptx,.xlsx,.mp3,.m4a,.mp4"></label>${field("tp_u", "url", "url")}
      <label>${t("tut_marks_out_of")}<input id="tp_m" type="number" min="1" max="1000" step="1" inputmode="numeric" value="100" aria-describedby="tp_mh"><span class="hint" id="tp_mh">${t("tut_marks_hint")}</span></label>
      <p class="full m0 hint">${t("tutorial_need")}</p><button class="btn alt">${t("post")}</button></form></div>` : ""}
    <div class="panel"><form id="tff" class="row">${tch ? "" : field("tf_c", "course", "", [["", t("all_courses")], ...opts.slice(1)])}<label>${t("search")}<input id="tf_q" value="${esc(f.q || "")}"></label><button class="btn">${t("search")}</button></form></div>
    ${list.length ? list.map(card).join("") : `<div class="panel"><p>${t("empty")}</p></div>`}${list.length >= lim ? `<p><button class="btn" data-do="moreTut">${t("load_more")}</button></p>` : ""}`;
};

// ---------- my information (Session 16): read-only page for the signed-in student or teacher ----------
views.my_information = async () => {
  const r = await api("/my/information"), p = r.profile, st = r.role === "student";
  const row = (k, v) => v ? `<tr><th scope="row">${esc(t(k))}</th><td>${esc(v)}</td></tr>` : "";
  const who = [row("my_id", st ? p.student_code : p.teacher_code), row("login_id", p.login_id), row("full_name", p.full_name), row("email", p.email), row("phone", p.phone)];
  if (st) who.push(row("date_of_birth", p.date_of_birth), row("grade", p.grade), row("island", p.island), row("guardian_name", p.guardian_name), row("guardian_relationship", p.guardian_relationship), row("guardian_phone", p.guardian_phone));
  else who.push(row("bio", p.bio));
  const bl = r.batches.map(b => `<div class="cl"><div><b>${esc(b.course_name)}</b> ${b.course_kind === "tuition" ? tag(t("tuition")) : ""}<br>${esc(b.code)}${b.days ? " · " + esc(b.days) : ""}${b.start_time ? " " + hhmm(b) : ""}${b.teacher_name ? " · " + esc(b.teacher_name) : ""}${b.enrol_code ? " · " + esc(b.enrol_code) : ""}</div></div>`).join("");
  return `<h1>${t("my_information")}</h1><p class="hint">${t("my_info_hint")}</p><div class="panel"><table class="kv">${who.join("")}</table></div><div class="panel"><h2>${t(st ? "my_batches" : "my_teaching_batches")}</h2>${bl || `<p>${t("empty")}</p>`}</div>`;
};

// ---------- my earnings (Session 31): a teacher's own approved earnings ----------
views.my_earnings = async () => {
  let r;
  try { r = await api("/my/earnings"); } catch (e) { return `<h1>${t("my_earnings")}</h1><p>${esc(e.message || "")}</p>`; }
  const money = n => `<bdi dir="ltr">MVR ${esc(n)}</bdi>`;
  const body = r.items.map(x => `<tr><td>${esc(x.period)}</td><td>${esc(x.course_name)} ${esc(x.batch_code)}</td><td>${money(x.collected_mvr)}</td><td>${x.share_percent}%</td><td>${money(x.teacher_share_mvr)}</td></tr>`).join("");
  const pays = r.payments.map(x => `<tr><td>${esc(x.paid_on)}</td><td>${money(x.amount_mvr)}</td><td>${esc(x.method)} ${esc(x.reference || "")}</td></tr>`).join("");
  return `<h1>${t("my_earnings")}</h1><p class="hint">${esc(r.note)}</p><div class="stats"><div class="stat"><b>${money(r.earned_mvr)}</b>${t("Earned")}</div><div class="stat"><b>${money(r.paid_mvr)}</b>${t("Paid")}</div><div class="stat"><b>${money(r.outstanding_mvr)}</b>${t("Outstanding")}</div></div>
    <div class="panel">${body ? `<div class="scrollx"><table><thead><tr><th>${t("Month")}</th><th>${t("batch")}</th><th>${t("Collected")}</th><th>${t("Share")}</th><th>${t("Your share")}</th></tr></thead><tbody>${body}</tbody></table></div>` : `<p>${t("empty")}</p>`}</div>
    <div class="panel"><h2>${t("Payments received")}</h2>${pays ? `<table><thead><tr><th>${t("Date")}</th><th>${t("Amount")}</th><th>${t("Method")}</th></tr></thead><tbody>${pays}</tbody></table>` : `<p>${t("empty")}</p>`}</div>`;
};

// ---------- timetable (v0.8.37): one week of classes, every batch the person may see (all batches for an admin) ----------
const addDays = (iso, n) => new Date(Date.parse(iso + "T00:00:00Z") + n * 864e5).toISOString().slice(0, 10);
const mondayOf = iso => addDays(iso, -((new Date(iso + "T00:00:00Z").getUTCDay() + 6) % 7));
DO.ttWeek = d => { S.ttw = d.w === "0" ? 0 : (S.ttw || 0) + +d.w; };
views.timetable = async () => {
  const today = mvToday(), d0 = addDays(mondayOf(today), 7 * (S.ttw || 0)), d1 = addDays(d0, 6);
  const adm = S.user.role === "admin";
  // batch_id=0: the whole week across all the person's batches, not only the one picked at the top (the server still limits it to their batches)
  const list = await api(`/timetable?from=${d0}&to=${d1}&batch_id=0`);
  const f = S.ttf || {};
  mount(() => { ["ttf_t", "ttf_c"].forEach(id => { const e = $("#" + id); if (e) e.onchange = () => { S.ttf = {t: val("ttf_t"), c: val("ttf_c")}; render(); }; }); });
  const teachers = [...new Set(list.map(o => o.teacher_name).filter(Boolean))].sort(), courses = [...new Set(list.map(o => o.course_name))].sort();
  const shown = list.filter(o => (!f.t || o.teacher_name === f.t) && (!f.c || o.course_name === f.c));
  const days = [...Array(7)].map((_, i) => addDays(d0, i));
  const item = o => o.kind === "test" ? `<div class="tt-i test"><b><bdi dir="ltr">${esc(o.start_time)}</bdi></b> ${tag(t("Test"), "warn")}<br>${esc(o.course_name)} · ${esc(o.batch_code)}${S.user.role !== "teacher" && o.teacher_name ? `<br><span class="hint">${esc(o.teacher_name)}</span>` : ""}</div>` : `<div class="tt-i${o.status === "cancelled" ? " off" : ""}${o.live ? " live" : ""}"><b><bdi dir="ltr">${esc(o.start_time)}–${esc(o.end_time)}</bdi></b><br>${esc(o.course_name)} · ${esc(o.batch_code)}${S.user.role !== "teacher" && o.teacher_name ? `<br><span class="hint">${esc(o.teacher_name)}</span>` : ""}${o.topic ? `<br><span class="hint">${esc(o.topic)}</span>` : ""}
    ${o.status === "cancelled" ? "<br>" + tag(t("class_cancelled"), "bad") : o.extra ? "<br>" + tag(t("extra")) : ""}${o.can_join ? `<br><a class="btn sm" href="${esc(safeUrl(o.meet_link))}" target="_blank" rel="noopener noreferrer">${t("join")}</a>` : ""}</div>`;
  const col = d => { const its = shown.filter(o => o.date === d), wd = new Date(d + "T00:00:00Z").getUTCDay();
    return `<section class="tt-d${d === today ? " now" : ""}" aria-label="${esc(dayName(["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][wd]) + " " + d)}"><h3>${esc(dayName(["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][wd]))} <span class="hint"><bdi dir="ltr">${esc(d.slice(5))}</bdi></span>${d === today ? " " + tag(t("today"), "ok") : ""}</h3>${its.map(item).join("") || `<p class="hint">${t("tt_no_class")}</p>`}</section>`; };
  const filters = adm && list.length ? `<div class="row">${field("ttf_t", "teacher", "", [["", t("all")], ...teachers.map(x => [x, x])])}${field("ttf_c", "course", "", [["", t("all_courses")], ...courses.map(x => [x, x])])}</div>` : "";
  mount(() => { if ($("#ttf_t")) $("#ttf_t").value = f.t || ""; if ($("#ttf_c")) $("#ttf_c").value = f.c || ""; });
  return `<h1>${t("timetable")}</h1><div class="panel"><div class="rowflex"><button class="btn sm alt" data-do="ttWeek" data-w="-1" aria-label="${t("tt_prev")}">‹ ${t("tt_prev")}</button>${S.ttw ? `<button class="btn sm alt" data-do="ttWeek" data-w="0">${t("tt_this_week")}</button>` : ""}<button class="btn sm alt" data-do="ttWeek" data-w="1" aria-label="${t("tt_next")}">${t("tt_next")} ›</button>
    <b><bdi dir="ltr">${esc(d0)} – ${esc(d1)}</bdi></b> <span class="hint">${t("tt_count").replace("{n}", shown.filter(o => o.kind !== "test" && o.status !== "cancelled").length)}</span></div>${filters}</div>
    <div class="tt">${days.map(col).join("")}</div>`;
};

// ---------- my files (v0.8.37): every file the person can open, in one list with a search ----------
const MF_KINDS = ["class_doc", "material", "assignment", "my_work", "tutorial", "my_tutorial_answer", "slip", "receipt"];
DO.mfOpen = async d => { await viewFile(d.path, d.name); return false; };
views.my_files = async () => {
  const r = await api("/my/files"), f = S.mff || {};
  mount(() => { const fm = $("#mff"); if (fm) fm.onsubmit = e => { e.preventDefault(); S.mff = {q: val("mff_q"), k: val("mff_k")}; render(); };
    if ($("#mff_k")) $("#mff_k").value = f.k || ""; });
  const q = (f.q || "").toLowerCase();
  const list = r.files.filter(x => (!f.k || x.kind === f.k) && (!q || [x.title, x.file_name, x.where].join(" ").toLowerCase().includes(q)));
  const kinds = MF_KINDS.filter(k => r.files.some(x => x.kind === k));
  const row = x => `<div class="cl"><div><b>${esc(x.title || x.file_name || "")}</b> ${tag(t("mf_" + x.kind))}<br><span class="hint"><bdi>${esc(x.file_name || "")}</bdi>${x.where ? " · " + esc(x.where) : ""}${x.date ? ` · <bdi dir="ltr">${esc(x.date)}</bdi>` : ""}</span></div>
    <button class="btn sm" data-do="mfOpen" data-path="${esc(x.path)}" data-name="${esc(x.file_name || "file")}">${t("open")}</button></div>`;
  return `<h1>${t("my_files")}</h1><p class="hint">${t("mf_intro")}</p>
    <div class="panel"><form id="mff" class="row"><label>${t("search")}<input id="mff_q" value="${esc(f.q || "")}"></label>${field("mff_k", "mf_kind", "", [["", t("all")], ...kinds.map(k => [k, t("mf_" + k)])])}<button class="btn">${t("search")}</button></form></div>
    <div class="panel"><p class="hint">${t("mf_count").replace("{n}", list.length)}</p>${list.map(row).join("") || `<p>${t("empty")}</p>`}</div>`;
};

// ---------- v0.8.38: one Excel/CSV import box, used on Courses, Batches, Finance and the grades of an assignment ----------
// Download the template, fill it in Excel, Check file (nothing is saved), then Import. Every row goes through the same checks as the screen.
const IMPS = {};   // kind -> {query}: set when the box is drawn
const XL_ACCEPT = ".xlsx,.csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/csv";
function impBox(kind, title, opts = {}) {
  IMPS[kind] = {query: opts.query || ""};
  const r = (S.imps || {})[kind], q = IMPS[kind].query;
  const st = {would_create: t("xl_would_save"), created: t("xl_saved"), rejected: t("rejected"), skipped: t("xl_skipped"), unchanged: t("xl_unchanged")};
  const res = r ? impStopped(r) + `<p role="status"><b>${r.dry_run ? t("Check result: nothing was saved") : t("Imported")}</b> · ${r.ok} ${r.dry_run ? t("would be created") : t("created")} · ${r.rejected} ${t("rejected")} / ${r.total}</p>`
    + r.rows.filter(x => x.status === "rejected").map(x => `<div class="msg err">${t("Row")} ${x.row}${x.name ? " · " + esc(x.name) : ""}: ${esc(x.message)}</div>`).join("")
    + (r.rows.some(x => ["skipped", "unchanged"].includes(x.status)) ? `<details class="sub"><summary>${r.rows.filter(x => ["skipped", "unchanged"].includes(x.status)).length} ${esc(t("xl_skipped"))}</summary><p class="hint">${r.rows.filter(x => ["skipped", "unchanged"].includes(x.status)).map(x => `${t("Row")} ${x.row}${x.name ? " · " + esc(x.name) : ""}: ${esc(x.message || st[x.status])}`).join("<br>")}</p></details>` : "")
    + (r.rows.some(x => ["created", "would_create"].includes(x.status) && x.message) ? `<details class="sub"><summary>${esc(t("What each row did"))}</summary><p class="hint">${r.rows.filter(x => ["created", "would_create"].includes(x.status) && x.message).map(x => `${t("Row")} ${x.row}${x.name ? " · " + esc(x.name) : ""}: ${esc(x.message)}`).join("<br>")}</p></details>` : "")
    + (r.dry_run && r.ok && !r.rejected ? `<p class="hint">${t("xl_all_good")}</p>` : "") : "";
  return `<details class="panel addp" data-imp="${kind}"${r || opts.open ? " open" : ""}><summary>${esc(title)}</summary>
    <p class="hint">${opts.hint ? esc(opts.hint) : t("xl_import_hint")}</p>${opts.extra || ""}
    <div class="rowflex row"><button type="button" class="btn sm alt" data-do="impTpl" data-k="${kind}">${t("xl_template")}</button>
    <label>${t("xl_file")}<input id="impf_${kind}" type="file" accept="${XL_ACCEPT}">${(S.impFiles || {})[kind] ? `<span class="hint">${t("xl_chosen")}: <bdi>${esc(S.impFiles[kind].name)}</bdi></span>` : ""}</label>
    <button type="button" class="btn alt" data-do="impChk" data-k="${kind}">${t("Check file")}</button><button type="button" class="btn" data-do="impRun" data-k="${kind}">${t("Import")}</button></div><p class="hint" role="status" id="impprog_${kind}"></p>${res}</details>`;
}
const impSend = async (k, dry) => {
  // the page is redrawn after a check, which empties the file field: the chosen file is kept so Import does not ask for it again
  const f = $("#impf_" + k).files[0] || (S.impFiles || {})[k]; if (!f) throw new Error(t("xl_choose_file"));
  S.impFiles = {...(S.impFiles || {}), [k]: f};
  const q = IMPS[k].query;
  S.imps = {...(S.imps || {}), [k]: await importInParts(`/import/${k}${q ? "?" + q : ""}`, f, dry, impProgress("impprog_" + k))};
};
DO.impTpl = async d => { const q = IMPS[d.k].query; await fetchFile(`/import/${d.k}/template.xlsx${q ? "?" + q : ""}`, {name: `import-${d.k}-template.xlsx`}); return false; };
DO.impChk = async d => { await impSend(d.k, true); };
DO.impRun = async d => {
  const r = (S.imps || {})[d.k];
  if (!await ui.confirm(t("xl_import_q"), {okText: t("Import"), details: r && r.dry_run ? [`${r.ok} ${t("would be created")} · ${r.rejected} ${t("rejected")}`] : [t("xl_not_checked")]})) return false;
  await impSend(d.k, false); flash(t("saved"), true);
};
// Excel / CSV download buttons: xlBtns("path-without-extension", "query", "file-name")
const xlBtns = (path, query, name, csv = true) => `<span class="seg xl"><button type="button" class="btn sm alt" data-do="xlGet" data-p="${esc(path)}" data-q="${esc(query || "")}" data-n="${esc(name)}" data-x="xlsx">${t("Download Excel")}</button>${csv ? `<button type="button" class="btn sm alt" data-do="xlGet" data-p="${esc(path)}" data-q="${esc(query || "")}" data-n="${esc(name)}" data-x="csv">${t("Download CSV")}</button>` : ""}</span>`;
DO.xlGet = async d => { await fetchFile(`${d.p}.${d.x}${d.q ? "?" + d.q : ""}`, {name: `${d.n}.${d.x}`}); return false; };
