/* v0.8.85: Final tests (finaltest.py).
   - views.final_test: the tab. Admins set tests up and give access; invigilators open their room; students read the rules and enter.
   - CT.final_test: the same list inside Classroom, for one batch (teachers: to look, and v0.8.91 to join the room of their own batch's test).
   - FT: the two live rooms, the student's test area and the invigilator's room. They sit in #ftroom, on top of the page and OUTSIDE #root, so a redraw of the
     portal never touches the camera or a half-answered test.
   The camera goes straight from the student's browser to the invigilator's (WebRTC). The portal passes only the connection notes; nothing is recorded.
   When a network blocks that, the invigilator's page asks for a still picture every few seconds. The server decides times, access and when the link is given. */
const ftWhen = s => new Date(s * 1000 + MV_MS).toISOString().slice(0, 16).replace("T", " ");
const ftHm = s => ftWhen(s).slice(11);
const ftDays = s => { const d = new Date(s * 1000 + MV_MS); return `${dayName(DAYS7[(d.getUTCDay() + 6) % 7])} ${ftWhen(s)}`; };
const ftLeft = ms => { const s = Math.max(0, Math.ceil(ms / 1000)), h = Math.floor(s / 3600), p = n => String(n).padStart(2, "0"); return (h ? h + ":" : "") + p(Math.floor(s / 60) % 60) + ":" + p(s % 60); };
const FT_PH = {early: ["Coming up", ""], waiting: ["Open: starts soon", "warn"], reading: ["Reading time", "ok"], running: ["Running now", "ok"], handin: ["Time is up", "warn"], over: ["Over", ""]};
const FT_ST = {allowed: ["Has access", "ok"], in: ["In the test", "ok"], finished: ["Finished", ""], removed: ["Removed", "bad"]};
const ftTag = m => tag(t(m[0]), m[1]);
const ftRules = r => `<ol class="ft-rules">${String(r || "").split("\n").map(x => x.trim()).filter(Boolean).map(x => `<li dir="auto">${esc(x)}</li>`).join("")}</ol>`;
const ftMeta = x => `<b dir="auto">${esc(x.title)}</b> ${ftTag(FT_PH[x.phase])}<br><span class="hint">${esc(x.course_name)} · ${esc(x.batch_code)} · <bdi dir="ltr">${esc(ftDays(x.starts_at))}–${esc(ftHm(x.ends_at))}</bdi> · ${esc(x.reading_min ? t("{a} min reading + {b} min writing").replace("{a}", x.reading_min).replace("{b}", x.duration_min) : x.duration_min + " " + t("minutes"))}</span><br><span class="hint">${esc(t("Invigilator"))}: ${esc(x.invigilators.join(", ") || t("not chosen yet"))}</span>`;
const FT_EV = {entered: "entered the test area", entered_again: "came back into the test area", other_device: "opened the test again (a reload, or another device or tab)", left_before: "left before the start", left_page: "left the test page",
  back: "came back to the test page", cam_on: "turned the camera on", cam_off: "camera went off", hand: "raised a hand", gap: "had no connection for {n} seconds", finished: "finished the test", time_up: "was still inside when the time ended",
  removed: "was removed: {n}", allowed: "was let in", time_added: "got {n} more minutes", ended: "The test was ended", reopened: "The test was opened again",
  stopped_writing: "stopped writing and is handing in", pages_ok: "had the pages checked and may finish", pages_back: "had the pages sent back: {n}", handed_in: "handed in, files uploaded: {n}", page_added: "got a page added: {n}", page_removed: "had a page taken away: {n}", paper_replaced: "The question paper was replaced", paper_changed: "was given another question paper: {n}",
  work_send: "work checked and sent to the admin", work_return: "work sent back to the invigilator: {n}", work_approve: "work approved and sent to the teacher", work_submit: "grade sent to the admin", work_return_grades: "grade sent back to the teacher: {n}", work_publish: "grade approved, now in the gradebook"};
const ftEvent = e => { const s = t(e.kind === "time_added" && !e.student_id ? "{n} minutes added for everyone" : FT_EV[e.kind] || e.kind).replace("{n}", e.detail || ""); return `${e.student_id ? `<b dir="auto">${esc(e.student || t("A removed student"))}</b> ` : ""}${esc(s)}${e.by_name ? ` <span class="hint">(${esc(e.by_name)})</span>` : ""}`; };
const FT_WARN = ["left_page", "cam_off", "removed", "gap"];

// ---------- the lists ----------
views.final_test = async () => {
  if (S.user.role === "admin" && S.ft) return ftDetail(S.ft);
  const r = await api("/final-tests"), role = S.user.role;
  const h = `<h1>${t("final_test")}</h1>`;
  if (role === "student") return h + ftStudentList(r);
  if (role === "invigilator" && S.ft) return ftInvigilate(r.tests.find(x => x.id === S.ft));
  if (role === "invigilator") return h + (r.tests.map(x => `<div class="panel cl"><div>${ftMeta(x)}<br>${ftWork(x)}</div><div class="rowflex">${!x.room ? "" : `<button class="btn" data-do="ftWatch" data-id="${x.id}">${t("Open the test room")}</button>`}${x.phase === "early" ? "" : `<button class="btn${x.work.submitted ? " alt" : ""}" data-do="ftOpen" data-id="${x.id}">${t("Check the papers")}</button>`}</div></div>`).join("")
    || `<div class="panel"><p>${t("No tests yet. When an admin chooses you as the invigilator of a test, it appears here.")}</p></div>`) + `<div class="panel"><h2>${t("Test rules")}</h2>${ftRules(r.rules)}</div>`;
  return h + `<p class="hint">${t("Set up a final test, give students access and watch it live. Nothing is recorded.")}</p>` + await ftNew() + ftAdminList(r.tests);
};
CT.final_test = async b => {
  const r = await api("/final-tests?batch_id=" + b.id);
  if (S.user.role === "admin") return await ftNew(b.id) + ftAdminList(r.tests) + `<div class="panel"><h2>${t("Test rules")}</h2>${ftRules(r.rules)}</div>`;
  const full = await Promise.all(r.tests.slice(0, 5).map(x => api("/final-tests/" + x.id)));
  const work = await Promise.all(full.map(x => x.phase === "over" ? api(`/final-tests/${x.id}/papers`) : null));   // v0.8.86: the teacher grades here
  return (full.map((x, i) => `<div class="panel">${ftMeta(x)}${!b.ro && r.tests[i].can_join && x.room ? `<p class="mt1"><button class="btn" data-do="ftWatch" data-id="${x.id}">${t("Join the test room")}</button></p><p class="hint">${t("You can see, listen, talk and write to students. The invigilator runs the test: time, ending it and removing a student stay with them.")}</p>` : ""}${work[i] ? ftPapers(work[i], b.ro) : ""}<details class="ft-d"><summary>${t("Students")} (${x.students.filter(s => s.access).length} / ${x.students.length})</summary>${x.students.map(s => `<div class="cl"><span dir="auto">${esc(s.full_name)}</span>${s.access ? ftTag(FT_ST[s.status]) : tag(t("No access yet"), "warn")}</div>`).join("")}</details></div>`).join("")
    || `<div class="panel"><p>${t("No final test yet. The academy's admin sets it up.")}</p></div>`) + `<div class="panel"><h2>${t("Test rules")}</h2>${ftRules(r.rules)}</div>`;
};
const ftAdminList = tests => tests.map(x => { const c = x.counts, n = Object.values(c).reduce((a, b) => a + b, 0);
  return `<div class="panel cl"><div>${ftMeta(x)}<br>${n ? tag(t("ft_n_access").replace("{n}", n), "ok") : tag(t("Nobody has access yet"), "warn")} ${x.has_link || x.has_paper ? "" : tag(t("No question paper or link yet"), "bad")} ${ftWork(x)}</div><div class="rowflex"><button class="btn sm" data-do="ftOpen" data-id="${x.id}">${t("Manage")}</button>${!x.room ? "" : `<button class="btn sm alt" data-do="ftWatch" data-id="${x.id}">${t("Open the test room")}</button>`}</div></div>`; }).join("")
  || `<div class="panel"><p>${t("No final tests yet.")}</p></div>`;

function ftStudentList(r) {
  const next = r.tests.filter(x => x.access && x.phase === "early" && !["finished", "removed"].includes(x.status)).map(x => x.opens_at - r.now).sort((a, b) => a - b)[0];
  if (next != null && next < 7200) mount(() => { clearTimeout(S.ftTimer); S.ftTimer = setTimeout(() => { if (S.view === "final_test" && !$("#ftroom") && S.token) render(); }, next * 1000 + 1500); });
  const act = x => {
    if (!x.access) return `<p class="msg warn m0">🔒 ${esc(t(x.phase === "over" ? "This test is over." : "Locked. An admin has to give you access to this test."))}</p>`;
    if (x.status === "finished") return ftResult(x);
    if (x.status === "removed") return `<p class="msg err m0">${t("The invigilator has removed you from this test. Contact the academy.")}</p>`;
    if (x.phase === "over" || (x.phase === "handin" && x.status !== "in" && !x.uploads)) return `<p class="msg warn m0">${t("This test is over.")}</p>`;
    if (x.phase === "early") return `<p class="msg ok m0">${esc(t("You have access. The test area opens at {t}.").replace("{t}", ftWhen(x.opens_at)))}</p>`;
    return `<button class="btn big" data-do="ftEnter" data-id="${x.id}" data-title="${esc(x.title)}" data-cam="${x.camera}" data-mic="${x.mic ? 1 : 0}" data-up="${x.uploads && x.phase === "handin" ? 1 : 0}">${t(x.status === "in" ? "Go back into the test" : "Enter the test area")}</button>`;
  };
  const cam = x => x.camera === "off" ? "" : `<p class="hint">📷 ${esc(t(x.camera === "required" ? (x.mic ? "You need a camera and microphone. The invigilator and your teacher can see and hear you during the test. Nothing is recorded." : "You need a camera. The invigilator and your teacher can see you during the test. Nothing is recorded.") : "The invigilator and your teacher can see you if you turn your camera on. Nothing is recorded."))}</p>`;
  const plan = x => !x.access || x.phase === "over" || x.status === "finished" ? "" : (x.has_paper && x.reading_min ? `<p class="hint">📄 ${esc(t("First you have {n} minutes to read the question paper. Then the writing time starts.").replace("{n}", x.reading_min))}</p>` : "") + (x.uploads ? `<p class="hint">📤 ${esc(t("Have paper and a pen ready. At the end you have {n} minutes to photograph or scan your pages and upload them here.").replace("{n}", x.handin_min))}</p>` : "");
  S.ftRules = Object.fromEntries(r.tests.map(x => [x.id, x.rules]));
  return (r.tests.map(x => `<div class="panel${x.access && x.phase !== "over" ? " next" : ""}">${ftMeta(x)}${x.access ? cam(x) + plan(x) : ""}${act(x)}</div>`).join("") || `<div class="panel"><p>${t("You have no final test yet.")}</p></div>`)
    + `<div class="panel"><h2>${t("Test rules")}</h2>${ftRules(r.rules)}</div>`;
}

// ---------- admin: set up ----------
const ftBox = (id, label, on) => `<label class="inl"><input type="checkbox" id="${id}"${on ? " checked" : ""}> ${esc(t(label))}</label>`;
function ftFields(o, x, bid) {
  const b0 = x ? null : (o.batches.find(b => b.id === bid) || {});
  const num = (k, label, d, lo, hi) => `<label>${esc(t(label))}<input id="ft_${k}" type="number" inputmode="numeric" min="${lo}" max="${hi}" value="${x ? x[k] : d}" required></label>`;
  return (x ? "" : sel("ft_batch", "batch", [["", "—"], ...o.batches.filter(b => b.status !== "closed" || b.id === bid).map(b => [b.id, `${b.course_name} · ${b.code}`])], bid))
    + (list => list.length ? `<fieldset class="full days"><legend>${t("Other batches that take the same test")}</legend>${list.map(b => `<label><input type="checkbox" name="ft_more" value="${b.id}"${x && x.batches.slice(1).some(z => z.id === b.id) ? " checked" : ""}> <span dir="auto">${esc(b.course_name)} · ${esc(b.code)}</span></label>`).join("")}<span class="hint">${esc(t("Everyone has the same time and the same test room. Each teacher sees and grades only their own students."))}</span></fieldset>` : "")(o.batches.filter(b => (b.status !== "closed" || (x && x.batches.some(z => z.id === b.id))) && !(x && b.id === x.batch_id)))
    + `<label class="full">${t("Title")}<input id="ft_title" maxlength="160" required value="${esc(x ? x.title : "")}" placeholder="${esc(t("Final test, Arabic Level 1"))}"></label>`
    + (x ? "" : `<label class="full">${t("Question paper (PDF, JPG or PNG)")}<input id="ft_paper" type="file" accept=".pdf,.jpg,.jpeg,.png"><span class="hint">${esc(t("Students see it in the test area when the reading time starts, not before. A Word file: save it as PDF first. You can also add it later."))}</span></label>`)
    + `<label class="full">${t("Link to an online test (optional)")}<input id="ft_url" type="url" maxlength="1500" dir="ltr" value="${esc((x && x.test_url) || "")}" placeholder="https://docs.google.com/forms/…"><span class="hint">${esc(t("ft_link_hint"))}</span></label>`
    + `<label>${t("Date")}<input id="ft_date" type="date" required value="${esc(x ? x.date : b0.test_date || "")}"></label><label>${t("Start time (Maldives)")}<input id="ft_time" type="time" required value="${esc(x ? x.time : b0.test_time || "")}"></label>`
    + num("reading_min", "Reading time before writing starts (minutes)", 10, 0, 60) + num("duration_min", "Writing time (minutes)", 60, 5, 360) + num("early_min", "Area opens (minutes before)", 15, 0, 120) + num("late_min", "Latest entry (minutes after the start, 0 = no limit)", 15, 0, 360) + num("handin_min", "Hand-in time after the test (minutes)", 10, 0, 60)
    + num("max_points", "Marks for the whole test", 100, 1, 1000)
    + sel("ft_camera", "Camera", [["required", t("Required")], ["optional", t("Optional")], ["off", t("Off")]], x ? x.camera : "required")
    + sel("ft_embed", "Where the test opens", [["1", t("Inside the test area (best)")], ["0", t("In a new tab")]], x && !x.embed ? "0" : "1")
    + `<div class="full">${ftBox("ft_uploads", "Students write on paper and upload photos or scans of their pages in the hand-in time", x ? x.uploads : true)}</div>`
    + `<div class="full">${ftBox("ft_mic", "Microphone always on, so the invigilator can listen to a student at any time. When off, students can still answer when someone talks to them.", x ? x.mic : false)}</div>`
    + `<fieldset class="full days"><legend>${t("Invigilators")}</legend>${o.invigilators.map(i => `<label><input type="checkbox" name="ft_inv" value="${i.id}"${x && x.invigilator_ids.includes(i.id) ? " checked" : ""}> <span dir="auto">${esc(i.full_name)}</span></label>`).join("") || `<span class="hint">${esc(t("No invigilator yet. Add one in People: Add person, role Invigilator."))}</span>`}</fieldset>`
    + `<label class="full">${t("Rules for this test")}<textarea id="ft_rules" rows="9" maxlength="4000" dir="auto">${esc(x ? x.rules : o.rules)}</textarea><span class="hint">${esc(t("One rule on each line. The standard rules can be changed in Settings, Final test."))}</span></label>`;
}
const ftBody = () => ({batch_ids: [...document.querySelectorAll("input[name=ft_more]:checked")].map(i => +i.value).filter(i => i !== +((document.querySelector("#ft_batch") || {}).value || 0)), title: val("ft_title"), test_url: val("ft_url"), date: val("ft_date"), time: val("ft_time"), duration_min: val("ft_duration_min"), early_min: val("ft_early_min"), late_min: val("ft_late_min"), handin_min: val("ft_handin_min"), reading_min: val("ft_reading_min"), max_points: val("ft_max_points"), uploads: $("#ft_uploads").checked,
  camera: val("ft_camera"), embed: val("ft_embed") === "1", mic: $("#ft_mic").checked, rules: val("ft_rules"), invigilator_ids: [...document.querySelectorAll("input[name=ft_inv]:checked")].map(i => +i.value)});
async function ftNew(bid) {
  const o = await api("/final-tests/options");
  mount(() => {
    const f = $("#ftf"); if (!f) return;
    const b = $("#ft_batch"); b.required = true;
    const same = () => document.querySelectorAll("input[name=ft_more]").forEach(i => { i.closest("label").hidden = i.value === b.value; }); same();   // the first batch is not also an "other" one
    b.onchange = () => { same(); const x = o.batches.find(y => y.id === +b.value); if (x && x.test_date && !val("ft_date")) { $("#ft_date").value = x.test_date; $("#ft_time").value = x.test_time || ""; } };
    f.onsubmit = async e => { e.preventDefault(); const s = f.querySelector("button.btn.alt"); busy(s, true);
      try { const r = await api("/final-tests", "POST", {batch_id: +val("ft_batch"), ...ftBody()}), p = $("#ft_paper").files[0];
        let bad = ""; if (p) try { const fd = new FormData(); fd.append("file", p); await apiForm(`/final-tests/${r.id}/paper`, fd); } catch (x) { bad = x.message; }
        flash(bad ? t("The test is set up, but the question paper was not added:") + " " + bad : t("The test is set up. Now give the students access."), !bad); go({view: "final_test", ft: r.id}); }
      catch (x) { busy(s, false); showErr(f, x.message); } };
  });
  return addPanel("final_test", "Set up a final test", form("ftf", ftFields(o, null, bid), "Set up the test"));
}
async function ftDetail(id) {
  const [x, o, work] = await Promise.all([api("/final-tests/" + id), api("/final-tests/options"), api(`/final-tests/${id}/papers`)]);
  const edit = S.ftEdit === id, no = x.students.filter(s => !s.access), many = x.batches.length > 1, open = !["handin", "over"].includes(x.phase), qp = x.papers.length > 0;
  mount(() => document.querySelectorAll("select[data-qp]").forEach(e => { e.onchange = async () => { e.disabled = true; try { await api(`/final-tests/${id}/assign-paper`, "POST", {paper_id: +e.value, ...(e.dataset.qp === "b" ? {batch_id: +e.dataset.id} : {student_ids: [+e.dataset.id]})}); flash(t("saved"), true); } catch (z) { flash(z.message); } render(); }; }));
  const pick = (kind, i, cur, label) => `<label class="ft-qp">${esc(t("Question paper"))}<select data-qp="${kind}" data-id="${i}" aria-label="${esc(t("Question paper") + ": " + label)}"${open ? "" : " disabled"}>${[{id: 0, label: t("Main paper")}, ...x.papers].map(p => `<option value="${p.id}"${p.id === cur ? " selected" : ""}>${esc(p.label)}</option>`).join("")}</select></label>`;
  const qpanel = x.has_paper || x.test_url ? `<div class="panel" id="ftqp"><h2>${t("Question papers")}</h2><p class="hint">${esc(t("Everyone gets the main paper. Add another one only when some students need a different test, then choose who gets it under Who may enter."))}</p><div class="cl"><b>${t("Main paper")}</b>${x.has_paper ? `<button class="btn sm" data-do="ftPaper" data-id="${id}">${t("View the paper")}</button>` : `<span class="hint">${t("Online test")}</span>`}</div>${x.papers.map(p => `<div class="cl"><div><b dir="auto">${esc(p.label)}</b>${p.test_url ? `<br><a class="hint" href="${esc(safeUrl(p.test_url))}" target="_blank" rel="noopener" dir="ltr">${esc(p.test_url)}</a>` : ""}</div><div class="rowflex">${p.has_file ? `<button class="btn sm" data-do="ftPaper" data-id="${id}" data-p="${p.id}">${t("View the paper")}</button>` : ""}${open ? `<button class="btn sm" data-do="ftQpEdit" data-id="${id}" data-p="${p.id}" data-label="${esc(p.label)}" data-url="${esc(p.test_url || "")}" data-file="${x.has_paper ? 1 : 0}">${t("edit")}</button><button class="btn sm danger" data-do="ftQpDel" data-id="${id}" data-p="${p.id}" data-label="${esc(p.label)}">${t("Remove")}</button>` : ""}</div></div>`).join("")}${open ? `<p class="mt1"><button class="btn alt" data-do="ftQpAdd" data-id="${id}" data-file="${x.has_paper ? 1 : 0}">${t("Add another question paper")}</button></p>` : ""}</div>` : "";
  mount(() => { const f = $("#ftf"); if (f) f.onsubmit = async e => { e.preventDefault(); const s = f.querySelector("button.btn.alt"); busy(s, true);
    try { await api("/final-tests/" + id, "PATCH", ftBody()); S.ftEdit = null; flash(t("saved"), true); render(); } catch (z) { busy(s, false); showErr(f, z.message); } }; });
  const head = `<div class="panel" data-detail>${ftMeta(x)}<table class="kv nostack"><tbody>
    <tr><th scope="row">${t("Question paper")}</th><td>${x.has_paper ? `<button class="btn sm" data-do="ftPaper" data-id="${id}">${t("View the paper")}</button> ` : tag(t(x.test_url ? "None" : "Not added yet"), x.test_url ? "" : "bad") + " "}${["handin", "over"].includes(x.phase) ? "" : `<button class="btn sm${x.has_paper ? "" : " alt"}" data-do="ftPaperSet" data-id="${id}">${t(x.has_paper ? "Replace" : "Add the question paper")}</button>${x.has_paper && ["early", "waiting"].includes(x.phase) ? ` <button class="btn sm danger" data-do="ftPaperDel" data-id="${id}">${t("Remove")}</button>` : ""}`}</td></tr>
    <tr><th scope="row">${t("Times")}</th><td>${esc([x.has_paper ? t("Reading time: {n} minutes").replace("{n}", x.reading_min) : "", t("Writing time: {n} minutes").replace("{n}", x.duration_min), t("Hand-in time: {n} minutes").replace("{n}", x.handin_min)].filter(Boolean).join(" · "))}${x.uploads ? "<br>" + esc(t("Students upload scans of their pages")) : ""}</td></tr>
    <tr><th scope="row">${t("Marks for the whole test")}</th><td>${x.max_points}</td></tr>
    <tr><th scope="row">${t("Link to the test")}</th><td>${x.test_url ? `<a href="${esc(safeUrl(x.test_url))}" target="_blank" rel="noopener" dir="ltr">${esc(x.test_url)}</a>` : esc(t("None"))}</td></tr>
    <tr><th scope="row">${t("Test area opens")}</th><td><bdi dir="ltr">${esc(ftWhen(x.opens_at))}</bdi></td></tr>
    <tr><th scope="row">${t("Camera")}</th><td>${t({required: "Required", optional: "Optional", off: "Off"}[x.camera])}${x.mic ? " · " + esc(t("microphone on")) : ""}</td></tr></tbody></table>
    <div class="rowflex mt1">${!x.room ? "" : `<button class="btn" data-do="ftWatch" data-id="${id}">${t("Open the test room")}</button>`}<button class="btn alt" data-do="ftEdit" data-id="${id}">${t(edit ? "Close editing" : "Change the setup")}</button>${x.ended ? `<button class="btn alt" data-do="ftReopen" data-id="${id}">${t("Open the test again")}</button>` : ""}<button class="btn danger" data-do="ftDel" data-id="${id}" data-title="${esc(x.title)}">${t("delete")}</button></div></div>`;
  const people = `<div class="panel"><h2>${t("Who may enter")} (${x.students.length - no.length} / ${x.students.length})</h2><p class="hint">${esc(t("Only students with access can open the test area. They are told as soon as you give it."))}</p>${no.length ? `<p><button class="btn" data-do="ftAll" data-id="${id}" data-ids="${no.map(s => s.id).join(",")}">${esc(t("Give access to all {n} without it").replace("{n}", no.length))}</button></p>` : ""}`
    + (x.batches.map(b => { const l = x.students.filter(s => s.batch_id === b.id); return (many || qp ? `<div class="ft-bh"><h3 dir="auto">${esc(b.course_name)} · ${esc(b.code)} <span class="hint">(${l.filter(s => s.access).length} / ${l.length})</span></h3>${qp ? pick("b", b.id, x.batch_papers[b.id] || 0, b.code) : ""}</div>` : "") + l.map(s => `<div class="cl"><div><b dir="auto">${esc(s.full_name)}</b> <bdi class="hint" dir="ltr">${esc(s.login_id || "")}</bdi>${s.access ? " " + ftTag(FT_ST[s.status]) : ""}${s.entered_at ? `<br><span class="hint">${esc(t("Entered"))} <bdi dir="ltr">${esc(fmtTime(s.entered_at).slice(11))}</bdi>${s.finished_at ? ` · ${esc(t("Finished"))} <bdi dir="ltr">${esc(fmtTime(s.finished_at).slice(11))}</bdi>` : ""} · ${esc(t("Left the page: {n}").replace("{n}", s.away_count))}${s.extra_min ? ` · +${s.extra_min} ${esc(t("minutes"))}` : ""}</span>` : ""}</div><div class="rowflex">${qp && s.access ? pick("s", s.id, s.paper_id ?? (x.batch_papers[b.id] || 0), s.full_name) : ""}${s.entered_at || s.status === "in" ? "" : `<button class="btn sm${s.access ? " danger" : ""}" data-do="ftOne" data-id="${id}" data-s="${s.id}" data-on="${s.access ? 0 : 1}">${t(s.access ? "Take access away" : "Give access")}</button>`}</div></div>`).join("") + (l.length ? "" : `<p>${t("This batch has no students yet.")}</p>`); }).join("")) + `</div>`;
  const log = x.events.length ? `<div class="panel"><h2>${t("What happened in the test")}</h2><ul class="ft-log">${x.events.map(e => `<li class="${FT_WARN.includes(e.kind) ? "w" : ""}"><bdi dir="ltr">${esc(fmtTime(e.at).slice(11))}</bdi> ${ftEvent(e)}</li>`).join("")}</ul></div>` : "";
  return crumbFor(x.title, {ft: null}) + `<h1 dir="auto">${esc(x.title)}</h1>${head}${edit ? `<div class="panel"><h2>${t("Change the setup")}</h2>${form("ftf", ftFields(o, x), "save")}</div>` : ""}${qpanel}${x.phase === "early" || x.phase === "waiting" ? "" : `<div class="panel">${ftPapers(work)}</div>`}${people}${log}<div class="panel"><h2>${t("Test rules")}</h2>${ftRules(x.rules)}</div>`;
}
DO.ftOpen = d => { S.ftEdit = null; go({view: "final_test", ft: +d.id}); return false; };
DO.ftEdit = d => { S.ftEdit = S.ftEdit === +d.id ? null : +d.id; };
DO.ftAll = async d => { await api(`/final-tests/${d.id}/access`, "POST", {student_ids: d.ids.split(",").map(Number), on: true}); flash(t("Access given."), true); };
DO.ftOne = async d => { await api(`/final-tests/${d.id}/access`, "POST", {student_ids: [+d.s], on: d.on === "1"}); };
const ftQpForm = async (d, title) => {
  const v = await ui.form(t(title), [{id: "label", label: t("Name, for example Paper B or Arabic Level 2 (students do not see it)"), required: true, value: d.label || "", maxlength: 80},
    ...(d.file === "1" ? [{id: "file", label: t(d.p ? "New file (leave empty to keep the file)" : "Question paper (PDF, JPG or PNG)"), type: "file", accept: ".pdf,.jpg,.jpeg,.png", required: !d.p}] : []),
    {id: "url", label: t(d.file === "1" ? "Link to an online test (optional)" : "Link to the online test"), value: d.url || "", required: d.file !== "1"}], {okText: t("save")});
  if (!v) return false;
  const fd = new FormData(); fd.append("label", v.label); fd.append("test_url", v.url || ""); if (v.file) fd.append("file", await ftShrink(v.file));
  await apiForm(`/final-tests/${d.id}/question-papers${d.p ? "/" + d.p : ""}`, fd); flash(t(d.p ? "saved" : "Added. Now choose who gets it, under Who may enter."), true);
};
DO.ftQpAdd = d => ftQpForm(d, "Add another question paper");
DO.ftQpEdit = d => ftQpForm(d, "Change the question paper");
DO.ftQpDel = async d => { if (!await ui.confirm(t("Remove this question paper?"), {danger: true, details: [d.label]})) return false; await api(`/final-tests/${d.id}/question-papers/${d.p}`, "DELETE"); };
DO.ftReopen = async d => { await api(`/final-tests/${d.id}/reopen`, "POST"); flash(t("The test is open again."), true); };
DO.ftDel = async d => { if (!await ui.confirm(t("Delete this test with its question paper, the pages students handed in, messages and log? Its grades are also taken out of the gradebook. This cannot be undone."), {danger: true, details: [d.title]})) return false; await api("/final-tests/" + d.id, "DELETE"); flash(t("deleted"), true); closeDetail({ft: null}); };
DO.ftWatch = async d => { await FT.watch(+d.id); return false; };
DO.ftEnter = async d => { await FT.check(+d.id, d.title, d.up === "1" ? "off" : d.cam, d.up !== "1" && d.mic === "1"); return false; };   // coming back only to hand in: no camera needed

// ---------- v0.8.86: the question paper on screen, and the students' work after the test ----------
// Shows a PDF (every page) or a picture inside `el`. Phones often cannot show a PDF in a page, so the portal draws it itself (static/vendor, pdf.js, loaded only here).
let ftPdf = null;
const ftLib = () => ftPdf = ftPdf || import("/vendor/pdf.min.js").then(m => { m.GlobalWorkerOptions.workerSrc = "/vendor/pdf.worker.min.js"; return m; }).catch(() => { ftPdf = null; throw new Error(t("The paper could not be opened. Check your connection and try again.")); });   // also used by meeting.js
async function ftDraw(el, blob, lock) {   // lock (v0.8.93): the question paper on a student's screen, a picture is drawn like a PDF page so there is no image to save
  if (/^image\//.test(blob.type)) { const i = new Image(); i.alt = ""; i.src = URL.createObjectURL(blob); await i.decode().catch(() => {}); if (!i.naturalWidth) throw new Error(t("This picture cannot be shown."));
    if (lock) { const c = document.createElement("canvas"), k = Math.min(1, 2400 / Math.max(i.naturalWidth, i.naturalHeight)); c.width = i.naturalWidth * k; c.height = i.naturalHeight * k; c.getContext("2d").drawImage(i, 0, 0, c.width, c.height); c.setAttribute("role", "img"); c.setAttribute("aria-label", t("Question paper")); URL.revokeObjectURL(i.src); el.appendChild(c); return; }
    el.appendChild(i); return; }
  const lib = await ftLib(), task = lib.getDocument({data: await blob.arrayBuffer(), isEvalSupported: false}), doc = await task.promise;
  const want = Math.min(1800, Math.max(900, (el.clientWidth || 800) * Math.min(2, window.devicePixelRatio || 1) * 1.4));
  for (let n = 1; n <= doc.numPages; n++) {
    if (!el.isConnected) break;
    const p = await doc.getPage(n), v = p.getViewport({scale: want / p.getViewport({scale: 1}).width}), c = document.createElement("canvas");
    c.width = Math.round(v.width); c.height = Math.round(v.height); c.setAttribute("role", "img"); c.setAttribute("aria-label", `${t("Page")} ${n} / ${doc.numPages}`); el.appendChild(c);
    await p.render({canvasContext: c.getContext("2d"), viewport: v}).promise;
  }
  task.destroy();
}
async function ftBlob(path) {
  const r = await send(API + "/api" + path, {headers: {Authorization: "Bearer " + S.token}}, 120000);
  if (!r.ok) throw new Error(await readError(r));
  return r.blob();
}
// a photo from a phone is 3 to 8 MB; a page stays readable at 1700 pixels and about 0.3 MB. PDF files go as they are.
async function ftShrink(file) {
  if (/\.pdf$/i.test(file.name) || file.type === "application/pdf") return /\.pdf$/i.test(file.name) ? file : new File([file], file.name + ".pdf", {type: "application/pdf"});
  let b; try { b = await createImageBitmap(file, {imageOrientation: "from-image"}); } catch (_) { throw new Error(t("{n} could not be read. Choose a photo (JPG or PNG) or a PDF.").replace("{n}", file.name)); }
  const k = Math.min(1, 1700 / Math.max(b.width, b.height)), c = document.createElement("canvas"); c.width = Math.round(b.width * k); c.height = Math.round(b.height * k);
  const x = c.getContext("2d"); x.fillStyle = "#fff"; x.fillRect(0, 0, c.width, c.height); x.drawImage(b, 0, 0, c.width, c.height); b.close();
  const out = await new Promise(r => c.toBlob(r, "image/jpeg", .75));
  return new File([out], file.name.replace(/\.[^.]*$/, "").slice(0, 60) + ".jpg", {type: "image/jpeg"});
}
const FT_WK = {submitted: ["With the invigilator, to check", "warn"], sent: ["Waiting for an admin to approve", "warn"], released: ["With the teacher, to grade", "warn"], graded: ["Grades waiting for an admin", "warn"], published: ["In the gradebook", "ok"]};
const ftWork = x => Object.entries(x.work || {}).filter(e => e[1]).map(([k, n]) => tag(`${t(FT_WK[k][0])}: ${n}`, FT_WK[k][1])).join(" ");
const ftFiles = (tid, list) => `<div class="ft-pages" data-pages="${tid}">${list.map((f, i) => `<figure data-f="${f.id}"><figcaption>${esc(t("Page"))} ${i + 1} · <bdi>${esc(f.name || "")}</bdi>${f.by_staff ? " · " + esc(t("added by the academy")) : ""} <button class="btn sm" data-do="ftDl" data-id="${tid}" data-f="${f.id}" data-name="${esc(f.name || "")}">${t("download")}</button></figcaption><div class="ft-sheet"><p class="hint">${t("Opening…")}</p></div></figure>`).join("")}</div>`;
function ftLoadPages() {
  document.querySelectorAll(".ft-pages").forEach(async box => { for (const f of box.querySelectorAll("figure")) { const s = f.querySelector(".ft-sheet"); try { const b = await ftBlob(`/final-tests/${box.dataset.pages}/files/${f.dataset.f}`); if (!s.isConnected) return; s.innerHTML = ""; await ftDraw(s, b); } catch (x) { if (s.isConnected) s.innerHTML = `<p class="msg err">${esc(x.message)}</p>`; } } });
}
// one list for the three of them; each sees only their own steps
function ftPapers(j, ro) {   // ro (v0.8.90, All classes): the same list with nothing to press but "open"
  const T = j.test, role = j.role, tid = T.id, has = s => j.students.filter(x => x.state === s), ids = l => l.map(x => x.id).join(",");
  const move = (step, l, label, cls = "alt") => l.length ? `<button class="btn ${cls}" data-do="ftMove" data-id="${tid}" data-step="${step}" data-ids="${ids(l)}">${esc(t(label).replace("{n}", l.length))}</button>` : "";
  const staff = role !== "teacher", grader = role !== "invigilator", edit = grader && !ro, ready = has("released").filter(x => x.grade != null);
  const many = (step, l, label) => l.length > 1 ? move(step, l, label) : "";   // one student: the button on their own row is enough
  const bulk = (staff ? many("send", has("submitted").filter(x => x.status === "finished"), "Send all {n} checked papers to the admin") : "")
    + (role === "admin" ? many("approve", has("sent"), "Approve all {n} papers for the teacher") + many("publish", has("graded"), "Approve all {n} grades for the gradebook") : "") + (edit ? move("submit", ready, "Send {n} grades to the admin") : "");
  mount(ftLoadPages);
  const row = x => {
    const on = S.ftP === `${tid}:${x.id}`, one = [x], st = x.state, pages = x.files.length;
    const fix = staff && (st === "submitted" || (st === "sent" && role === "admin") || (!st && T.phase === "over" && x.status !== "in"));
    const open = !on ? "" : `<div class="ft-open">${x.note ? `<p class="msg warn">${esc(t("Sent back"))}: <span dir="auto">${esc(x.note)}</span></p>` : ""}${x.paper && x.paper.file ? `<p><button class="btn sm" data-do="ftPaper" data-id="${tid}" data-p="${x.paper.id}">${t("View this student's question paper")}</button></p>` : ""}${pages ? ftFiles(tid, x.files) : `<p class="hint">${t(T.uploads ? "No pages were handed in." : "This test has no scanned pages. Grade it from the form's answers.")}</p>`}
      ${fix ? `<div class="rowflex mt1"><button class="btn sm" data-do="ftAdd" data-id="${tid}" data-s="${x.id}">${t("Add a page for this student")}</button>${x.files.map((f, i) => `<button class="btn sm danger" data-do="ftRmPage" data-id="${tid}" data-f="${f.id}">${esc(t("Take away page {n}").replace("{n}", i + 1))}</button>`).join("")}</div>` : ""}
      ${edit && st === "released" ? `<div class="grid mt1"><label>${esc(t("Grade"))} (0–${T.max_points})<input id="ftg_${x.id}" type="number" inputmode="decimal" min="0" max="${T.max_points}" step="any" value="${x.grade ?? ""}"></label><label class="full">${t("feedback")}<textarea id="ftb_${x.id}" rows="3" maxlength="2000" dir="auto">${esc(x.feedback || "")}</textarea></label></div>` : grader && x.grade != null ? `<p class="mt1"><b>${esc(t("Grade"))}: ${x.grade} / ${T.max_points}</b>${x.graded_by ? ` <span class="hint">${esc(x.graded_by)}</span>` : ""}${x.feedback ? `<br><span class="pre" dir="auto">${esc(x.feedback)}</span>` : ""}</p>` : ""}
      <div class="rowflex mt1">${edit && st === "released" ? `<button class="btn alt" data-do="ftGrade" data-id="${tid}" data-s="${x.id}">${t("Save the grade")}</button>` : ""}${staff && st === "submitted" ? move("send", one, "Pages are fine: send to the admin") : ""}${role === "admin" && st === "sent" ? move("approve", one, "Approve for the teacher") + move("return", one, "Send back to the invigilator", "danger") : ""}${role === "admin" && st === "graded" ? move("publish", one, "Approve the grade") : ""}${role === "admin" && (st === "graded" || st === "published") ? move("return_grades", one, "Send back to the teacher", "danger") : ""}</div></div>`;
    return `<div class="ft-pr${on ? " on" : ""}"><div class="cl"><div><b dir="auto">${esc(x.full_name)}</b> <bdi class="hint" dir="ltr">${esc(x.login_id || "")}</bdi>${x.batch_code ? ` <span class="hint">· ${esc(x.batch_code)}</span>` : ""}${x.paper ? ` <span class="hint">· 📄 <span dir="auto">${esc(x.paper.label || t("Main paper"))}</span></span>` : ""}<br>${st ? ftTag(FT_WK[st]) : tag(t(x.status === "in" ? "In the test" : "Did not take the test"))}${x.status === "removed" ? " " + ftTag(FT_ST.removed) : ""} ${st && T.uploads ? tag(t("Pages: {n}").replace("{n}", pages), pages ? "" : "bad") : ""} ${st === "submitted" && x.checked ? tag(t("Checked in the test"), "ok") : ""} ${grader && x.grade != null ? tag(`${x.grade} / ${T.max_points}`, "ok") : ""}${x.note && !on ? " " + tag(t("Sent back"), "bad") : ""}</div>${st || fix ? `<button class="btn sm" data-do="ftSee" data-k="${tid}:${x.id}" aria-expanded="${on}">${t(on ? "Close" : edit && st === "released" ? "Open and grade" : "open")}</button>` : ""}</div>${open}</div>`;
  };
  return `<h2 class="mt1">${t("Test papers and grades")}</h2>${j.waiting ? `<p class="hint">${esc(t("Still being checked by the academy: {n}").replace("{n}", j.waiting))}</p>` : ""}${T.phase !== "over" && staff ? `<p class="hint">${t("Papers can be sent as soon as a student has handed in.")}</p>` : ""}${T.has_paper && !(role === "admin") && !j.students.some(x => x.paper) ? `<p><button class="btn sm" data-do="ftPaper" data-id="${tid}">${t("View the question paper")}</button></p>` : ""}${bulk ? `<div class="rowflex">${bulk}</div>` : ""}${j.students.map(row).join("") || (j.waiting ? "" : `<p>${t("No papers yet.")}</p>`)}`;
}
async function ftInvigilate(x) {
  if (!x) return `${crumbFor(t("final_test"), {ft: null})}<div class="panel"><p>${t("empty")}</p></div>`;
  const work = x.phase === "early" ? null : await api(`/final-tests/${x.id}/papers`);
  return `${crumbFor(x.title, {ft: null})}<h1 dir="auto">${esc(x.title)}</h1><div class="panel cl"><div>${ftMeta(x)}</div>${!x.room ? "" : `<button class="btn" data-do="ftWatch" data-id="${x.id}">${t("Open the test room")}</button>`}</div>${work ? `<div class="panel">${ftPapers(work)}</div>` : ""}<div class="panel"><h2>${t("Test rules")}</h2>${ftRules(x.rules || "")}</div>`;
}
function ftResult(x) {
  const r = x.result || {files: []}, g = r.grade != null;
  return `<p class="msg ok m0">${g ? `<b>${esc(t("Your result"))}: ${r.grade} / ${r.max_points}</b>${r.feedback ? `<br><span class="pre" dir="auto">${esc(r.feedback)}</span>` : ""}` : t("You have finished this test.") + " " + t("Your result appears here and in your gradebook when it is approved.")}</p>`
    + (r.files.length ? `<details class="ft-d"><summary>${esc(t("Pages you handed in"))} (${r.files.length})</summary><div class="rowflex">${r.files.map((f, i) => `<button class="btn sm" data-do="ftDl" data-id="${x.id}" data-f="${f.id}" data-name="${esc(f.name || "")}">${esc(t("Page"))} ${i + 1}</button>`).join("")}</div></details>` : "");
}
const FT_ASK = {return: "What should the invigilator do?", return_grades: "What should the teacher change?"};
const FT_OK = {send: ["Send the work of {n} student(s) to the admin? After this you cannot add or take away pages.", "Sent to the admin."], approve: ["Send the work of {n} student(s) to the teacher for grading?", "The teacher can grade them now."], submit: ["Send the grades of {n} student(s) to the admin? After this you cannot change them.", "Sent to the admin for approval."], publish: ["Approve the grades of {n} student(s)? They go to the gradebook and the students are told.", "The grades are in the gradebook."]};
DO.ftSee = d => { S.ftP = S.ftP === d.k ? null : d.k; };
DO.ftDl = async d => { await viewFile(`/final-tests/${d.id}/files/${d.f}`, d.name); return false; };
DO.ftPaper = async d => { const el = document.createElement("dialog"); el.className = "ft-dlg"; el.setAttribute("aria-label", t("Question paper")); el.innerHTML = `<div class="ft-ch"><h2>${t("Question paper")}</h2><button class="btn">${t("Close")}</button></div><div class="ft-sheet"></div>`;
  const b = await ftBlob(`/final-tests/${d.id}/paper?paper_id=${+d.p || 0}`); document.body.appendChild(el); el.querySelector("button").onclick = () => el.close(); el.onclose = () => el.remove(); el.showModal(); await ftDraw(el.querySelector(".ft-sheet"), b); return false; };
DO.ftPaperSet = async d => { const v = await ui.form(t("Question paper"), [{id: "file", label: t("Question paper (PDF, JPG or PNG)"), type: "file", accept: ".pdf,.jpg,.jpeg,.png", required: true}], {okText: t("upload")}); if (!v) return false; const fd = new FormData(); fd.append("file", v.file); await apiForm(`/final-tests/${d.id}/paper`, fd); flash(t("The question paper is added."), true); };
DO.ftPaperDel = async d => { if (!await ui.confirm(t("Take the question paper away? Without it there is no reading time."), {danger: true})) return false; await api(`/final-tests/${d.id}/paper`, "DELETE"); };
DO.ftAdd = async d => { const v = await ui.form(t("Add a page for this student"), [{id: "file", label: t("Photo or PDF"), type: "file", accept: "image/*,.pdf", required: true}], {okText: t("upload"), hint: t("For example when the student sent it to the academy because the upload failed.")}); if (!v) return false; const fd = new FormData(); fd.append("student_id", d.s); fd.append("file", await ftShrink(v.file)); await apiForm(`/final-tests/${d.id}/files`, fd); };
DO.ftRmPage = async d => { if (!await ui.confirm(t("Take this page away? It is deleted."), {danger: true})) return false; await api(`/final-tests/${d.id}/files/${d.f}`, "DELETE"); };
DO.ftGrade = async d => { await api(`/final-tests/${d.id}/papers/${d.s}/grade`, "POST", {grade: val("ftg_" + d.s), feedback: $("#ftb_" + d.s).value}); flash(t("Grade saved. Send it to the admin when you are done."), true); S.ftP = null; };
DO.ftMove = async d => {
  const list = d.ids.split(",").map(Number); let note;
  if (FT_ASK[d.step]) { note = await ui.ask(t("Send back"), {label: t(FT_ASK[d.step]), required: true, okText: t("Send back")}); if (!note) return false; }
  else if (!await ui.confirm(t(FT_OK[d.step][0]).replace("{n}", list.length), {okText: t(d.step === "approve" || d.step === "publish" ? "Approve" : "Send")})) return false;
  await api(`/final-tests/${d.id}/papers/move`, "POST", {step: d.step, student_ids: list, note}); S.ftP = null; flash(t(note ? "Sent back." : FT_OK[d.step][1]), true);
};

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

  // v0.8.94: each voice connection also has a data channel: who is talking to whom, and a student who answers. Faster than the notes over the server
  const tell = (dc, o) => { if (dc && dc.readyState === "open") try { dc.send(JSON.stringify(o)); } catch (_) {} };
  const heard = (dc, fn) => { dc.onmessage = e => { let d; try { d = JSON.parse(e.data); } catch (_) { return; } if (d && typeof d === "object") fn(d); }; };
  const VOICE = {echoCancellation: true, noiseSuppression: true};
  const openMic = async () => { try { return await navigator.mediaDevices.getUserMedia({audio: VOICE}); } catch (_) { throw new Error(t("The microphone is blocked. Allow it for this site in the browser's settings.")); } };

  // ===== student: rules and camera check =====
  async function check(id, title, cam, mic) {
    open("ft-check", title, `<div class="ft-card"><h1 dir="auto">${esc(title)}</h1><div class="ft-say" role="alert" hidden></div><h2>${t("1. Read the rules")}</h2><div class="ft-rbox" tabindex="0">${ftRules((S.ftRules || {})[id])}</div>
      ${cam === "off" ? "" : `<h2>${t("2. Turn on your camera")}</h2><div class="ft-prev"><video playsinline autoplay muted hidden></video><p class="hint">${esc(t(mic ? "The browser asks to use your camera and microphone. Press Allow. Only the invigilator, your teacher and the academy's admins can see and hear you. Nothing is recorded." : "The browser asks to use your camera. Press Allow. Only the invigilator, your teacher and the academy's admins can see you. Nothing is recorded."))}</p>${mic ? "" : `<p class="hint">${esc(t("Your microphone stays off. When the invigilator or your teacher talks to you, you can press Speak to answer."))}</p>`}</div><button class="btn" data-ft="cam">${t("Turn on camera")}</button>`}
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
      <div class="ft-say msg" role="alert" hidden></div><div class="ft-call" role="status" hidden><span dir="auto"></span><button class="btn" data-ft="speak" aria-pressed="false">🎙 ${t("Speak")}</button></div>
      <nav class="ft-tabs" hidden></nav><div class="ft-main"><div class="ft-wait" data-pane="wait"><p></p></div><div class="ft-paper" data-pane="paper" hidden><div class="ft-zoom"><button class="btn sm" data-ft="zoom" data-by="-1" aria-label="${esc(t("Smaller"))}">−</button><button class="btn sm" data-ft="zoom" data-by="1" aria-label="${esc(t("Larger"))}">+</button></div><div class="ft-sheet"></div></div><div class="ft-form" data-pane="form" hidden></div><div class="ft-up" data-pane="up" hidden></div><div class="ft-up" data-pane="done" hidden></div>${o.cam === "off" ? "" : `<div class="ft-self"><video playsinline autoplay muted aria-label="${esc(t("Your camera"))}"></video><span>${t("Camera is off")}</span></div>`}</div>${chatHtml()}
      <audio class="ft-voice" autoplay></audio>
      <footer class="ft-bot"><button class="btn sm" data-ft="hand" aria-pressed="false">✋ ${t("Raise hand")}</button><button class="btn sm" data-ft="chat">💬 ${t("Messages")} <span class="bdg ft-un" hidden></span></button>${o.cam === "off" ? "" : `<button class="btn sm" data-ft="cam" hidden>📷 ${t("Turn on camera")}</button>`}<button class="btn sm alt" data-ft="finish">${t("Finish")}</button></footer>`);
    const r = Object.assign(R, o, {peers: new Map(), snapUntil: 0, snapAt: 0, hand: false, blurAt: 0, warned: {}});
    const base = `/final-tests/${o.id}`;
    const setCam = s => { r.stream = s || null; const v = q(".ft-self video"); if (!v) return; v.srcObject = r.stream; q(".ft-self").classList.toggle("off", !camOn()); };
    const camOn = () => !!(r.stream && r.stream.getVideoTracks().some(x => x.readyState === "live" && !x.muted));
    const micOn = () => !!(r.stream && r.stream.getAudioTracks().some(x => x.readyState === "live"));
    setCam(o.stream);
    const watchTracks = () => r.stream && r.stream.getTracks().forEach(x => ["ended", "mute", "unmute"].forEach(k => x.addEventListener(k, () => { if (r.live) r.poke(); })));
    watchTracks();
    r.stop.push(() => { r.peers.forEach(p => p.pc.close()); if (r.stream) r.stream.getTracks().forEach(x => x.stop()); hush(); if (r.lock) r.lock.release().catch(() => {}); });
    // keep the phone's screen on; the browser drops this when the page is hidden, so ask again on return
    const wake = () => { if (navigator.wakeLock && !document.hidden) navigator.wakeLock.request("screen").then(l => { if (r.live) r.lock = l; else l.release(); }).catch(() => {}); };
    wake();
    // away = another tab or app. Typing inside the test (the frame) keeps the page's focus, so it does not count
    const away = () => { if (r.asking && !document.hidden) return false;   // the browser's own question about the microphone
      if (r.newTab || !(r.embed || r.paperV) || !(["reading", "running"].includes(r.phase) || (r.phase === "handin" && !r.t.uploads))) return false; if (document.hidden) return true; if (document.hasFocus()) { r.blurAt = 0; return false; } r.blurAt = r.blurAt || Date.now(); return Date.now() - r.blurAt > 3000; };
    listen(document, "visibilitychange", () => { if (!document.hidden) wake(); r.poke(); });
    listen(window, "beforeunload", e => { e.preventDefault(); e.returnValue = ""; });
    // v0.8.93: the paper is only for looking at: no save, print, copy or drag from this page (a screenshot cannot be stopped)
    ["contextmenu", "dragstart", "copy"].forEach(k => listen(r.el, k, e => { if (e.target.closest && e.target.closest(".ft-paper")) e.preventDefault(); }));
    listen(document, "keydown", e => { if ((e.ctrlKey || e.metaKey) && ["s", "p"].includes(e.key.toLowerCase())) e.preventDefault(); });

    async function offer(peer, n) {   // an invigilator's page asked for the camera
      const old = r.peers.get(peer); if (old) { r.peers.delete(peer); old.pc.close(); mouth(); }
      if (!RTC() || !camOn()) return;
      const pc = new RTCPeerConnection({iceServers: r.ice}); const me = {pc, n, talk: null}; r.peers.set(peer, me);
      const gone = () => { if (r.live && r.peers.get(peer) === me && me.talk) { me.talk = null; mouth(); } };   // they left: my microphone must not stay on
      me.dc = pc.createDataChannel("talk"); me.dc.onclose = gone;
      heard(me.dc, d => { if (!r.live || r.peers.get(peer) !== me) return; me.talk = ["one", "all"].includes(d.talk) ? d.talk : null; me.teacher = typeof d.teacher === "string" ? d.teacher : ""; mouth(); });
      pc.onconnectionstatechange = () => { if (["failed", "closed"].includes(pc.connectionState)) gone(); };
      const v = pc.addTransceiver(r.stream.getVideoTracks()[0], {direction: "sendonly", streams: [r.stream]}), a = r.stream.getAudioTracks()[0];
      me.snd = pc.addTransceiver(a || "audio", {direction: "sendrecv", streams: [r.stream]}).sender;   // without a microphone: silent until the student answers
      pc.ontrack = e => { const el = q(".ft-voice"); if (e.track.kind !== "audio" || !el) return; el.srcObject = new MediaStream([...(el.srcObject ? el.srcObject.getTracks().filter(x => x.readyState === "live") : []), e.track]); el.play().catch(() => {}); };
      await pc.setLocalDescription(await pc.createOffer()); await gathered(pc);
      if (!r.live || r.peers.get(peer).pc !== pc) return;
      try { const p = v.sender.getParameters(); if (p.encodings && p.encodings[0]) { p.encodings[0].maxBitrate = 180000; await v.sender.setParameters(p); } } catch (_) {}
      await api(base + "/signal", "POST", {client: r.client, to: peer, kind: "offer", data: JSON.stringify({n, sdp: pc.localDescription.sdp})});
    }
    // v0.8.94: answering. The microphone goes only to the people who talk to this student now, and is off again when they stop.
    // In a test with "microphone always on" it is connected already; then a private talk needs no button.
    function hush() { if (r.say) { r.say.getTracks().forEach(x => x.stop()); r.say = null; } r.speak = false; }
    function mouth() {
      const c = [...r.peers.values()].filter(p => p.talk); if (!c.length) hush();
      const own = micOn() ? r.stream.getAudioTracks()[0] : null, extra = r.speak && r.say ? r.say.getAudioTracks()[0] : null;
      r.peers.forEach(p => { const tr = own || (p.talk && extra) || null; if (p.snd && p.snd.track !== tr) p.snd.replaceTrack(tr).catch(() => {}); tell(p.dc, {speak: !!(p.talk && r.speak)}); });
      const box = q(".ft-call"); if (!box) return; box.hidden = !c.length; if (!c.length) return;
      const p = c.find(x => x.talk === "one") || c[0], one = p.talk === "one", b = box.querySelector("button"), open = one && !!own;
      box.querySelector("span").textContent = "🔊 " + t(open ? "{who} is talking to you. Your microphone is on: you can answer." : r.speak ? "Your microphone is on. {who} hears you." : one ? "{who} is talking to you. Press Speak to answer." : "{who} is talking to everyone. Press Speak to answer.").replace("{who}", () => p.teacher || t("The invigilator"));
      b.hidden = open; b.setAttribute("aria-pressed", !!r.speak); b.textContent = "🎙 " + t(r.speak ? "Stop speaking" : "Speak");
    }
    async function speak() {
      if (r.speak) { hush(); return mouth(); }
      if (!micOn()) {
        let s; r.asking = true; try { s = await openMic(); } finally { r.asking = false; r.blurAt = 0; }
        if (!r.live || ![...r.peers.values()].some(p => p.talk)) return s.getTracks().forEach(x => x.stop());
        r.say = s; s.getAudioTracks()[0].onended = () => { if (r.live && r.say === s) { hush(); mouth(); } };
      }
      r.speak = true; mouth();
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
    // ---- v0.8.86: question paper, and handing in scanned pages
    const PANES = {wait: "", paper: "Question paper", form: "Test form", up: "Hand in", done: "Handed in"};
    function pane(name) { r.pane = name; r.el.querySelectorAll("[data-pane]").forEach(p => { p.hidden = p.dataset.pane !== name; }); r.el.querySelectorAll(".ft-tabs button").forEach(b => b.setAttribute("aria-pressed", b.dataset.p === name)); }
    function panes(list, first) {   // the parts this moment of the test has; the form is only hidden, never loaded again
      const key = list.join(); if (r.panes === key) return; r.panes = key;
      const n = q(".ft-tabs"); n.hidden = list.length < 2; n.innerHTML = list.map(p => `<button class="btn sm" data-ft="pane" data-p="${p}">${t(PANES[p])}</button>`).join(""); pane(first && list.includes(first) ? first : list[0]);
    }
    async function paper(v) {
      if (r.paperV === v || r.paperBusy) return; r.paperBusy = true;
      const box = q(".ft-paper .ft-sheet");
      try { if (!r.paperV) box.innerHTML = `<p class="ft-wait">${t("Opening the question paper…")}</p>`; const b = await ftBlob(`${base}/paper?client=${r.client}`); if (!r.live) return; box.innerHTML = ""; await ftDraw(box, b, true); if (r.paperV) say(t("The question paper has been replaced. Use this one."), "warn", 0); r.paperV = v; }
      catch (x) { if (r.live) box.innerHTML = `<p class="ft-wait">${esc(x.message)} ${esc(t("Trying again…"))}</p>`; } finally { r.paperBusy = false; }
    }
    const coarse = matchMedia("(pointer: coarse)").matches;
    function uploads(files) {
      const box = q(".ft-up"), key = files.map(f => f.id).join() + (r.upBusy || ""); r.pages = files.length;
      if (!box.firstChild) box.innerHTML = `<div class="ft-card"><h2>${t("Hand in your pages")}</h2><p>${t("Take a clear photo of every page, or choose scans (PDF). Put them in the right order.")}</p>
        <div class="rowflex">${coarse ? `<label class="btn big">📷 ${t("Take a photo")}<input type="file" accept="image/*" capture="environment" class="sr-only"></label>` : ""}<label class="btn big alt">📎 ${t("Choose photos or a PDF")}<input type="file" accept="image/*,application/pdf" multiple class="sr-only"></label></div>
        <p class="msg err ft-back" hidden></p><p class="ft-busy hint" role="status"></p><ol class="ft-list"></ol></div>`;
      const bk = box.querySelector(".ft-back"), note = r.t && r.t.check === "back" ? r.t.check_note : ""; bk.hidden = !note; bk.textContent = note ? `${t("The invigilator sent your pages back")}: ${note}` : "";
      if (r.upKey === key) return; r.upKey = key;
      box.querySelector(".ft-list").innerHTML = files.map((f, i) => `<li>${r.thumb && r.thumb[f.id] ? `<img alt="" src="${r.thumb[f.id]}">` : `<span class="ft-doc">📄</span>`}<span><b>${esc(t("Page"))} ${i + 1}</b> ✓<br><small dir="auto">${esc(f.name || "")}</small></span><button class="btn sm danger" data-ft="unpage" data-f="${f.id}">${t("Remove")}</button></li>`).join("");
      box.querySelector(".ft-busy").textContent = r.upBusy || (files.length ? t("{n} uploaded. Check that every page is here, then press Hand in.").replace("{n}", files.length) : t("Nothing uploaded yet."));
    }
    // v0.8.92: handed in; the student waits here until the invigilator has looked at the pages, then Finish opens
    function handed(j) {
      const ok = j.check === "ok", key = j.check + j.files.length; if (r.doneKey === key) return; r.doneKey = key;
      q("[data-pane=done]").innerHTML = `<div class="ft-card center" role="status"><h2>${t(ok ? "Your pages are checked" : "You have handed in")}</h2><p class="msg ${ok ? "ok" : "warn"}">${esc(t(ok ? "The invigilator has checked your pages. Press Finish." : "The invigilator is checking your pages. Stay on this page. You can press Finish when the check is done."))}</p><p class="hint">${esc(t("Pages: {n}").replace("{n}", j.files.length))}</p>${ok ? `<button class="btn big alt" data-ft="finish">${t("Finish")}</button>` : ""}</div>`;
    }
    async function put(list) {
      let done = 0; r.thumb = r.thumb || {};
      for (const f of list) {
        r.upBusy = t("Uploading {a} of {b}…").replace("{a}", ++done).replace("{b}", list.length); uploads(r.files || []);
        try {
          const small = await ftShrink(f); let x, tries = 0;
          for (;;) try { const fd = new FormData(); fd.append("client", r.client); fd.append("file", small); x = await apiForm(base + "/files", fd); break; } catch (e) { if (!r.live) return; if (++tries > 2 || ![t("network_error"), t("network_timeout")].includes(e.message)) throw e; await new Promise(z => setTimeout(z, 1500)); }
          if (!r.live) return;
          if (small.type === "image/jpeg") r.thumb[x.id] = URL.createObjectURL(small);
          r.files = x.files;
        } catch (e) { r.upBusy = ""; if (!r.live) return; uploads(r.files || []); say(e.message, "err", 0); return; }
      }
      r.upBusy = ""; uploads(r.files || []); r.poke();
    }
    r.el.addEventListener("click", e => {   // some phones cannot open their camera app while the page is using a camera
      if (coarse && e.target.matches && e.target.matches(".ft-up input[type=file]") && r.stream) { r.stream.getTracks().forEach(x => x.stop()); setCam(null); }
    });
    r.el.addEventListener("change", e => { if (!e.target.matches(".ft-up input[type=file]")) return; const l = [...e.target.files]; e.target.value = ""; if (l.length) put(l); });
    r.stop.push(() => Object.values(r.thumb || {}).forEach(u => URL.revokeObjectURL(u)));

    function draw(j) {
      const was = r.phase; r.phase = j.phase;
      const handing = j.phase === "handin" && j.uploads, sent = handing && ["waiting", "ok"].includes(j.check);
      q(".ft-net").textContent = t(o.cam === "off" ? "Connected" : camOn() ? "Connected · camera on" : "Connected · camera is off");
      if (o.cam !== "off") { const on = camOn(); q("[data-ft=cam]").hidden = on; q(".ft-self").classList.toggle("off", !on); if (!on && r.hadCam && !handing) say(t(o.cam === "required" ? "Your camera is off. Turn it on now. The invigilator has been told." : "Your camera is off."), "err", 0); if (on && !r.hadCam) q(".ft-say").hidden = true; r.hadCam = on; q(".ft-self").hidden = handing && !on; }
      const w = q(".ft-wait p"), main = q(".ft-form");
      if (r.pid != null && r.pid !== j.paper_id) { r.shown = null; main.innerHTML = ""; }   // given another test: its form opens instead
      r.pid = j.paper_id;
      if (j.paper) paper(j.paper);
      if (j.phase === "waiting") w.textContent = t(j.has_paper && j.writes_at > j.starts_at ? "You are in. The question paper opens here at {t}. Stay on this page." : "You are in. The test opens here at {t}. Stay on this page.").replace("{t}", ftHm(j.starts_at));
      else if (j.url && !r.shown) {   // shown once and then left alone: loading it again would lose the answers
        r.shown = j.url; r.embed = j.embed; r.newTab = !j.embed;
        if (j.embed) { main.innerHTML = ""; const f = document.createElement("iframe"); f.title = r.title; f.referrerPolicy = "no-referrer"; f.setAttribute("sandbox", "allow-scripts allow-same-origin allow-forms allow-popups allow-popups-to-escape-sandbox allow-modals allow-downloads"); f.src = j.url; main.appendChild(f); }
        else main.innerHTML = `<div class="ft-wait"><p>${esc(t("The test opens in a new tab. Keep this page open, and come back here to press Finish."))}</p><a class="btn big" target="_blank" rel="noopener noreferrer" href="${esc(safeUrl(j.url))}">${t("Open the test")}</a></div>`;
      } else if (!r.shown) w.textContent = t(!j.has_link && !j.has_paper ? "The test has started, but it is not here yet. Please wait: it appears by itself." : "Turn on your camera to see the test.");
      if (sent) { r.files = j.files; handed(j); panes(["done"]); if (j.check !== r.check) { q(".ft-say").hidden = true; if (j.check === "ok") say(t("The invigilator has checked your pages. Press Finish."), "ok", 0); } }
      else if (handing) { if (j.check === "back" && r.check !== "back") { r.doneKey = null; say(`${t("The invigilator sent your pages back")}: ${j.check_note || ""}`, "err", 0); } if (!r.upBusy) { r.files = j.files; uploads(j.files); } panes(r.shown ? ["up", "form"] : ["up"], "up"); }
      else { const l = [...(["reading", "running"].includes(j.phase) && (j.paper || r.paperV) ? ["paper"] : []), ...(r.shown ? ["form"] : [])]; panes(l.length ? l : ["wait"], r.pane); if (j.phase === "handin" && !r.shown) w.textContent = t("The time is up. Stop writing."); }
      r.check = j.check;
      const f = q(".ft-bot [data-ft=finish]"); f.hidden = j.phase === "reading"; f.disabled = sent && j.check !== "ok"; f.textContent = t(sent ? "Finish" : handing ? "Hand in" : j.uploads && j.phase === "running" ? "Stop writing and hand in" : j.phase === "waiting" ? "Leave" : "Finish");
      if (was === "reading" && j.phase === "running") say(t("The writing time starts now. You may write."), "ok", 15000);
      if (was && was !== "handin" && handing && !sent) say(t("Stop writing now. Take a photo or scan of every page and upload them here."), "err", 0);
    }
    const who = m => (m.teacher ? m.teacher + " · " : "") + t((m.teacher ? "Teacher" : "Invigilator") + (m.student_id ? "" : ", to everyone"));   // v0.8.91: a student sees which teacher writes
    r.failed = x => { q(".ft-net").textContent = t("No connection. Trying again…"); };
    loop(async () => {
      const aw = away(), hs = r.handSet;
      const j = await api(base + "/beat", "POST", {client: r.client, cam: camOn(), mic: micOn(), away: aw, ...(r.handSet == null ? {} : {hand: r.handSet}), after: r.after || 0});
      if (!r.live) return;
      if (hs === r.handSet) r.handSet = null;
      if (j.status !== "in") {
        if (j.status === "elsewhere") return end(t("Opened somewhere else"), t("The test is now open on another device or tab. Only one can be used."), "warn");
        if (j.status === "removed") return end(t("You have been removed"), t("The invigilator has removed you from this test. Contact the academy."), "err");
        return end(t("The test is over"), t(r.t && r.t.uploads ? "The hand-in time is over. The pages you uploaded have been handed in." : "The time is up and the test area has closed."), "ok");
      }
      setClock(j); r.t = j; draw(j);
      if (r.handSet == null) { r.hand = j.hand; q("[data-ft=hand]").setAttribute("aria-pressed", r.hand); }
      if (r.wasAway && !aw) say(t("You left the test page. The invigilator has been told. Stay on this page."), "err", 12000); r.wasAway = aw;
      addMsgs(j.messages, m => ({me: !m.from_staff, who: m.from_staff ? who(m) : t("You")}));
      const last = j.messages.filter(m => m.from_staff).pop(); if (last && r.primed) say(`${who(last)}: ${last.body}`, "warn", 20000);
      r.primed = true;
      for (const s of j.signals) await signal(s).catch(e => console.warn("camera link", e));
      if (j.signals.some(s => s.kind === "want")) r.quick = 6;
      await snap().catch(() => {});
    }, () => (r.quick > 0 ? (r.quick--, 1200) : 4000));
    every(1000, () => { if (r.t && away() !== !!r.wasAway) r.poke(); });
    every(500, () => {
      if (!r.t) return; const k = r.t, n = now(), c = q(".ft-clock"), lab = c.querySelector("small"), b = c.querySelector("b");
      if (k.phase === "handin" && ["waiting", "ok"].includes(k.check)) { lab.textContent = t("Handed in"); b.textContent = "✓"; c.classList.remove("low"); return; }   // their time no longer runs
      const at = n < k.starts_at * 1000 ? ["Starts in", k.starts_at] : n < k.writes_at * 1000 && n < k.ends_at * 1000 ? ["Reading time. Writing starts in", k.writes_at] : n < k.ends_at * 1000 ? ["Time remaining", k.ends_at] : [k.uploads ? "Upload your pages. Closes in" : "Press Submit now. Closes in", k.closes_at], left = at[1] * 1000 - n;
      lab.textContent = t(at[0]); b.textContent = ftLeft(left); c.classList.toggle("low", at[1] !== k.starts_at && at[1] !== k.writes_at && left < 300000);
      if (left <= 0 && r.edge !== at[1]) { r.edge = at[1]; r.poke(); }   // start, end or close reached: ask the server at once
      if (at[1] === k.ends_at && r.phase === "running") for (const m of [10, 5, 1]) if (left <= m * 60000 && !(r.warned[k.ends_at + ":" + m]) && left > (m - 1) * 60000) { r.warned[k.ends_at + ":" + m] = 1; say(t(m === 1 ? (k.uploads ? "1 minute left to write." : "1 minute left. Press Submit in the test now.") : "{n} minutes left.").replace("{n}", m), "warn", 10000); }
      if (at[1] === k.closes_at && k.uploads) { for (const m of [5, 2]) if (left <= m * 60000 && left > (m - 1) * 60000 && !r.warned[k.closes_at + ":" + m]) { r.warned[k.closes_at + ":" + m] = 1; say(t("{n} minutes left to upload your pages.").replace("{n}", m), "err", 15000); } }
      else if (at[1] === k.closes_at && !r.upSaid) { r.upSaid = true; say(t("The time is up. Press Submit in the test now, then press Finish."), "err", 0); } else if (at[1] === k.ends_at) r.upSaid = false;
    });
    q(".ft-cf").onsubmit = async e => { e.preventDefault(); const v = val("ft_msg"); if (!v) return; try { await api(base + "/messages", "POST", {client: r.client, body: v}); if (r.live) { $("#ft_msg").value = ""; r.poke(); } } catch (x) { if (r.live) say(x.message, "err"); } };
    r.on = {chat: toggleChat, speak, pane: d => pane(d.p),
      zoom: d => { r.zoom = Math.max(50, Math.min(300, (r.zoom || 100) + 25 * d.by)); q(".ft-paper .ft-sheet").style.width = r.zoom + "%"; },
      unpage: async d => { if (!await ui.confirm(t("Remove this page?"), {okText: t("Remove"), danger: true}) || !r.live) return; const x = await api(`${base}/files/${d.f}?client=${r.client}`, "DELETE"); if (r.live) { r.files = x.files; uploads(x.files); } },
      hand: (d, b) => { r.hand = r.handSet = !r.hand; b.setAttribute("aria-pressed", r.hand); r.poke(); },
      cam: async () => { const s = await camera(r.mic); if (!r.live) return s.getTracks().forEach(x => x.stop()); if (r.stream) r.stream.getTracks().forEach(x => x.stop()); setCam(s); watchTracks(); r.poke(); },
      finish: async () => {
        const early = r.phase === "waiting", up = r.t && r.t.uploads;
        if (up && r.phase === "running") {   // done before the time is up: their own hand-in time starts now
          if (!await ui.confirm(t("Stop writing now? You then have {n} minutes to upload your pages, and you cannot see the question paper again.").replace("{n}", Math.round((r.t.closes_at - r.t.ends_at) / 60)), {okText: t("Stop writing")}) || !r.live) return;
          await api(base + "/stop-writing", "POST", {client: r.client}); return r.poke();
        }
        if (up && r.phase === "handin" && r.t.check === "ok") {
          await api(base + "/finish", "POST", {client: r.client}); if (!r.live) return;
          return end(t("You have finished"), t("Thank you. Your pages have been handed in. You can close this page."), "ok");
        }
        if (up && r.phase === "handin") {
          if (r.t.check === "waiting") return;
          if (r.upBusy) return say(t("Wait until the upload is finished."), "warn");
          const n = (r.files || []).length;
          if (!await ui.confirm(t(n ? "Hand in now? Files uploaded: {n}. Check that every page is there and easy to read. The invigilator then checks them." : "You have not uploaded any page. Hand in without pages?").replace("{n}", n), {okText: t("Hand in"), danger: !n}) || !r.live) return;
          await api(base + "/hand-in", "POST", {client: r.client}); if (r.live) r.poke(); return;
        }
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
    const run = j0.can_control;   // false for a teacher (v0.8.91): in the room to see and talk, not to run the test
    open("ft-inv", j0.test.title, `<header class="ft-top"><div class="ft-ti"><b dir="auto">${esc(j0.test.title)}</b><small>${esc(j0.test.course_name)} · ${esc(j0.test.batch_code)} · <span class="ft-net"></span></small></div><div class="ft-clock" role="timer"><small></small><b>--:--</b></div>
        <div class="ft-tools"><button class="btn sm" data-ft="talk" aria-pressed="false">🎙 ${t("Talk to everyone")}</button><button class="btn sm" data-ft="chat">💬 ${t("Messages")} <span class="bdg ft-un" hidden></span></button>${run ? `<button class="btn sm" data-ft="time">⏱ ${t("Add time")}</button><button class="btn sm danger" data-ft="end">${t("End the test")}</button>` : ""}<button class="btn sm alt" data-ft="x">${t("Leave the room")}</button></div></header>
      <div class="ft-mates" role="group" aria-label="${esc(t("Staff in the room"))}"></div><div class="ft-say msg" role="alert" hidden></div><div class="ft-body"><div class="ft-left"><div class="ft-nobody msg warn" hidden></div><div class="ft-grid"></div><section class="ft-rest"></section></div><section class="ft-side"><h2>${t("What is happening")}</h2><ul class="ft-log" aria-live="polite"></ul></section></div>
      ${chatHtml(`<label class="sr-only" for="ft_to">${t("To")}</label><select id="ft_to"><option value="">${t("To everyone")}</option></select>`)}`);
    const r = Object.assign(R, {id, tiles: new Map(), mates: new Map(), talk: null, mic: null, lastEvent: 0});
    r.stop.push(() => { r.tiles.forEach(drop); r.mates.forEach(hang); if (r.mic) r.mic.getTracks().forEach(x => x.stop()); });
    const note = (to, kind, data) => api(base + "/signal", "POST", {peer, to, kind, data: data && JSON.stringify(data)});
    const sig = (sid, kind, data) => note("s:" + sid, kind, data);
    // v0.8.94: r.talk = null, "all", a student's id, or the page of one member of the staff ("v:..."): then no student gets the voice
    const line = who => r.talk === "all" ? "all" : r.talk === who ? "one" : null;
    const myTrack = who => r.mic && line(who) ? r.mic.getAudioTracks()[0] : null;
    const tellK = k => tell(k.dc, {talk: r.mic ? line(k.id) : null, teacher: S.user.role === "teacher" ? S.user.full_name : ""});
    // the sound of one student: Listen, or their answer while I talk to them
    const ears = k => { const v = k.el.querySelector("video"), on = !!(k.hear || (line(k.id) && k.speak) || (line(k.id) === "one" && k.s && k.s.mic)); if (v.muted === on) { v.muted = !on; if (on && v.srcObject) v.play().catch(() => {}); } };
    const voice = k => { if (k.snd) k.snd.replaceTrack(myTrack(k.id)).catch(() => {}); };
    function drop(k) { if (k.pc) { k.pc.onconnectionstatechange = null; k.pc.close(); } k.pc = null; k.snd = null; k.dc = null; k.speak = false; k.state = ""; if (k.url) { URL.revokeObjectURL(k.url); k.url = null; } }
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
      pc.ondatachannel = e => { if (k.pc !== pc) return; k.dc = e.channel; k.dc.onopen = () => tellK(k); tellK(k); heard(k.dc, d => { if (!r.live || k.pc !== pc) return; k.speak = d.speak === true; paint(k); }); };
      await pc.setRemoteDescription({type: "offer", sdp: d.sdp});
      const a = pc.getTransceivers().find(z => z.receiver.track.kind === "audio"); if (a) { a.direction = "sendrecv"; k.snd = a.sender; voice(k); }
      await pc.setLocalDescription(await pc.createAnswer()); await gathered(pc);
      if (r.live && k.pc === pc) await sig(k.id, "answer", {n: d.n, sdp: pc.localDescription.sdp});
    }
    // ---- v0.8.94: the voice between the staff in the room. Of two pages the one whose name comes first calls, the other answers.
    const MATE = {admin: "Admin", teacher: "Teacher", invigilator: "Invigilator"};
    function hang(m) { clearTimeout(m.lost); if (m.pc) { m.pc.onconnectionstatechange = null; m.pc.close(); } m.pc = m.dc = m.snd = null; m.state = ""; m.says = null; }
    const voiceM = m => { if (m.snd) m.snd.replaceTrack(myTrack(m.peer)).catch(() => {}); };
    const tellM = m => tell(m.dc, {talk: r.mic ? line(m.peer) : null});
    function wire(m) {
      hang(m); const pc = m.pc = new RTCPeerConnection({iceServers: r.ice});
      pc.ontrack = e => { m.au.srcObject = new MediaStream([e.track]); m.au.play().catch(() => {}); };
      const lost = () => { if (r.live && m.pc === pc) { hang(m); drawMates(); } };
      pc.onconnectionstatechange = () => {
        if (!r.live || m.pc !== pc) return; const c = pc.connectionState; clearTimeout(m.lost);
        if (c === "connected") { m.state = "live"; m.tries = 0; } else if (c === "failed") return lost(); else if (c === "disconnected") m.lost = setTimeout(lost, 6000);
        drawMates();
      };
      m.hook = dc => { m.dc = dc; dc.onopen = () => tellM(m); tellM(m); dc.onclose = lost;
        heard(dc, d => {
          if (!r.live || m.pc !== pc) return; const was = m.says; m.says = ["one", "all"].includes(d.talk) ? d.talk : null; drawMates();
          if (m.says && m.says !== was) say(t(m.says === "one" ? "{who} is talking to you privately. Students do not hear it." : "{who} is talking to everyone.").replace("{who}", () => m.name) + (m.au.paused ? " " + t("Tap anywhere to turn the sound on.") : ""), "ok", 8000);
        }); };
      return pc;
    }
    async function dial(m) {
      const T0 = Date.now(); if (!RTC() || m.state === "live" || peer > m.peer) return;
      if (m.state && T0 - m.askAt < (m.tries < 3 ? 15000 : 60000)) return;
      const pc = wire(m), n = m.n = rid(); m.state = "ask"; m.askAt = T0; m.tries = (m.tries || 0) + 1;
      m.hook(pc.createDataChannel("talk")); m.snd = pc.addTransceiver("audio", {direction: "sendrecv"}).sender; voiceM(m);
      await pc.setLocalDescription(await pc.createOffer()); await gathered(pc);
      if (r.live && m.pc === pc) await note(m.peer, "offer", {n, sdp: pc.localDescription.sdp});
    }
    async function onMate(x) {
      const m = r.mates.get(x.from); let d; try { d = JSON.parse(x.data); } catch (_) { return; } if (!m || !d || !RTC()) return;
      if (x.kind === "answer") { if (m.pc && m.n === d.n && m.pc.signalingState === "have-local-offer") await m.pc.setRemoteDescription({type: "answer", sdp: d.sdp}); return; }
      if (x.kind !== "offer" || peer < m.peer) return;
      const pc = wire(m); m.state = "ask"; m.askAt = Date.now(); pc.ondatachannel = e => { if (m.pc === pc) m.hook(e.channel); };
      await pc.setRemoteDescription({type: "offer", sdp: d.sdp});
      const a = pc.getTransceivers().find(z => z.receiver.track.kind === "audio"); if (a) { a.direction = "sendrecv"; m.snd = a.sender; voiceM(m); }
      await pc.setLocalDescription(await pc.createAnswer()); await gathered(pc);
      if (r.live && m.pc === pc) await note(m.peer, "answer", {n: d.n, sdp: pc.localDescription.sdp});
    }
    async function mates(list) {
      const here = new Set(list.map(x => x.peer));
      list.forEach(x => { let m = r.mates.get(x.peer); if (!m) { m = {peer: x.peer, state: "", first: Date.now(), au: document.createElement("audio")}; m.au.autoplay = true; r.el.appendChild(m.au); r.mates.set(x.peer, m); } Object.assign(m, {id: x.id, name: x.full_name, role: x.role}); });
      r.mates.forEach((m, p) => { if (!here.has(p) && m.state !== "live") { hang(m); m.au.remove(); r.mates.delete(p); } });
      if (r.talk && r.talk !== "all" && !r.mates.has(r.talk) && !r.tiles.has(r.talk)) await talk(null);   // the person I talk to has left: my microphone goes off
      await Promise.all([...r.mates.values()].map(m => dial(m).catch(e => { console.warn("staff voice", e); })));
      if (r.live) drawMates();
    }
    function drawMates() {
      const all = [...r.mates.values()], list = all.filter(m => m.state === "live" || !all.some(z => z !== m && z.id === m.id && (z.state === "live" || z.first > m.first)));   // someone who reloaded is there once
      const html = list.length ? `<small>${t("In the room:")}</small>` + list.map(m => { const on = r.talk === m.peer, live = m.state === "live";
        return `<span class="ft-mate${m.says ? " on" : ""}"><span><b dir="auto">${esc(m.name)}</b> <small>${t(MATE[m.role] || "Staff")}</small></span>${m.says ? tag("🔊 " + t(m.says === "one" ? "Talking to you" : "Talking to everyone"), "ok") : ""}<button class="btn sm" data-ft="mate" data-p="${esc(m.peer)}" aria-pressed="${on}"${live || on ? "" : " disabled"}>🎙 ${t(on ? "Stop talking" : !live ? (!RTC() || Date.now() - m.first > 40000 ? "Cannot connect" : "Connecting…") : m.says ? "Answer privately" : "Talk privately")}</button></span>`; }).join("")
        : `<small>${t(run ? "No teacher or admin is in the room now." : "The invigilator is not in the room now.")}</small>`;
      if (r.matesHtml !== html) { const f = document.activeElement, p = f && f.dataset && f.dataset.ft === "mate" ? f.dataset.p : null; r.matesHtml = html; q(".ft-mates").innerHTML = html; if (p) { const b = [...q(".ft-mates").querySelectorAll("button")].find(z => z.dataset.p === p); if (b) b.focus(); } }
    }
    listen(r.el, "click", () => r.mates.forEach(m => { if (m.au.srcObject && m.au.paused) m.au.play().catch(() => {}); }));   // a phone may hold sound back until the first tap
    function tile(s) {
      const el = document.createElement("article"); el.className = "ft-tile"; el.dataset.s = s.id;
      el.innerHTML = `<div class="ft-pic"><video playsinline autoplay muted></video><img alt="" hidden><p class="ft-no"></p><span class="ft-badge"></span></div><div class="ft-nm"><b dir="auto">${esc(s.full_name)}</b>${s.batch_code || s.paper ? `<small class="ft-of hint" dir="auto"></small>` : ""}<span class="ft-fl"></span></div>
        <div class="ft-act"><button class="btn sm" data-ft="big" data-s="${s.id}">${t("Enlarge")}</button><button class="btn sm" data-ft="hear" data-s="${s.id}" aria-pressed="false">${t("Listen")}</button><button class="btn sm" data-ft="say1" data-s="${s.id}" aria-pressed="false">${t("Talk")}</button><button class="btn sm" data-ft="to" data-s="${s.id}">${t("Message")}</button>${run ? `<button class="btn sm" data-ft="time1" data-s="${s.id}">${t("+ Time")}</button><button class="btn sm danger" data-ft="rm" data-s="${s.id}">${t("Remove")}</button>` : ""}</div>`;
      q(".ft-grid").appendChild(el);
      const k = {id: s.id, el, state: "", tries: 0, first: Date.now()}; r.tiles.set(s.id, k); return k;
    }
    function paint(k) {
      const s = k.s, live = k.state === "live" && s.online && s.cam, still = !live && !!k.url && s.online && s.cam, e = x => k.el.querySelector(x);
      e("video").hidden = !live; e("img").hidden = !still;
      e(".ft-no").textContent = live || still ? "" : t(!s.online ? "No connection" : r.t.camera === "off" ? "Camera not used" : !s.cam ? "Camera is off" : "Connecting to the camera…");
      const of = e(".ft-of"); if (of) of.textContent = [s.batch_code, s.paper && "📄 " + s.paper].filter(Boolean).join(" · ");
      e(".ft-badge").textContent = live ? "● " + t("Live") : still ? t("Still picture") : ""; e(".ft-badge").classList.toggle("on", live);
      e(".ft-fl").innerHTML = (s.check_state === "waiting" ? (run ? `<button class="btn sm alt ft-chk" data-ft="pages" data-s="${s.id}">📄 ${esc(t("Check the pages ({n})").replace("{n}", s.pages))}</button> ` : tag(t("Handed in, being checked"), "warn") + " ") : s.check_state === "ok" ? tag("✓ " + t("Checked, may finish"), "ok") + " " : s.check_state === "back" ? tag(t("Sent back"), "bad") + " " : "") + (k.speak ? tag("🎙 " + t("Speaking"), "ok") + " " : "") + (s.hand ? `<button class="tag warn ft-hand" data-ft="handdown" data-s="${s.id}">✋ ${t("Hand up")}</button> ` : "") + (s.away ? tag(t("Left the page"), "bad") + " " : "") + (s.away_count ? `<span class="tag" title="${esc(t("Times the student left the test page"))}">↗ ${s.away_count}</span> ` : "") + (s.extra_min + s.handin_extra ? tag("+" + (s.extra_min + s.handin_extra)) : "") + (r.t.uploads && s.stage === "handin" && !["waiting", "ok"].includes(s.check_state) ? " " + tag(`${t("Handing in")}: ${t("Pages: {n}").replace("{n}", s.pages)}`, "ok") : "");
      k.el.classList.toggle("alert", !!(s.away || !s.online || (r.t.camera === "required" && !s.cam && !(r.t.uploads && s.stage === "handin")))); k.el.classList.toggle("hand", s.hand || s.check_state === "waiting"); k.el.classList.toggle("chk", s.check_state === "waiting");
      e("[data-ft=hear]").hidden = !live || !s.mic; e("[data-ft=say1]").hidden = !live; ears(k);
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
      const html = j.students.filter(s => s.status !== "in").map(s => `<div class="cl"><span dir="auto">${esc(s.full_name)}${s.batch_code ? ` <small class="hint">${esc(s.batch_code)}</small>` : ""}</span><span>${s.status === "allowed" ? tag(t(s.entered_at ? "Outside" : "Not here yet"), "warn") : ftTag(FT_ST[s.status])} ${!run || over || (s.status === "allowed" && (!late || s.late_ok || s.entered_at)) ? "" : `<button class="btn sm" data-ft="let" data-s="${s.id}">${t(s.status === "allowed" ? "Let in late" : "Let back in")}</button>`}</span></div>`).join("");
      if (r.rest !== html) { r.rest = html; q(".ft-rest").innerHTML = html ? `<h2>${t("Not in the test area")}</h2>${html}` : ""; }
      const to = $("#ft_to"), opts = j.students.map(s => s.id + s.full_name).join(); if (r.opts !== opts) { r.opts = opts; const v = to.value; to.innerHTML = `<option value="">${t("To everyone")}</option>` + j.students.map(s => `<option value="${s.id}">${esc(s.full_name)}</option>`).join(""); to.value = v; }
      j.events.forEach(e => { r.lastEvent = Math.max(r.lastEvent, e.id); q(".ft-log").insertAdjacentHTML("afterbegin", `<li class="${FT_WARN.includes(e.kind) ? "w" : ""}"><bdi dir="ltr">${esc(fmtTime(e.at).slice(11))}</bdi> ${ftEvent(e)}</li>`); });
      const w = r.primed && j.events.filter(e => FT_WARN.includes(e.kind) || e.kind === "hand" || e.kind === "handed_in").pop(); if (w) { const x = document.createElement("i"); x.innerHTML = ftEvent(w); say(x.textContent, ["hand", "handed_in"].includes(w.kind) ? "warn" : "err", 10000); }
      const nm = j.messages.filter(m => !m.from_staff).pop(); if (nm && r.primed && q(".ft-chat").hidden) say(`${nm.student || ""}: ${nm.body}`, "warn", 12000);
      addMsgs(j.messages, m => ({me: !!m.from_staff, who: m.from_staff ? `${m.author || t("Invigilator")} → ${m.student || t("everyone")}` : m.student || ""}));
      r.primed = true;
      if (run) q("[data-ft=end]").hidden = !["reading", "running"].includes(r.t.phase); if (run) q("[data-ft=time]").hidden = ["handin", "over"].includes(r.t.phase);
      await mates(j.staff || []); if (!r.live) return;
      await Promise.all(j.signals.filter(x => x.from[0] === "v").map(x => onMate(x).catch(e => console.warn("staff voice", e))));
      if (r.t.camera !== "off") { await Promise.all(j.signals.filter(x => x.kind === "offer" && x.from[0] === "s").map(x => onOffer(x).catch(e => console.warn("camera link", e)))); await Promise.all([...r.tiles.values()].map(k => link(k, k.s))); }
      await Promise.all([...r.tiles.values()].map(k => still(k).catch(() => {})));
    }
    r.failed = () => { q(".ft-net").textContent = t("No connection. Trying again…"); };
    let first = j0;
    loop(async () => { const j = first || await api(`${base}/monitor?peer=${encodeURIComponent(peer)}&after=${r.after || 0}&after_event=${r.lastEvent}`); first = null; if (r.live) await show(j); },
      () => [...r.tiles.values(), ...r.mates.values()].some(k => k.state === "ask" && Date.now() - k.askAt < 12000) ? 1200 : 3000);
    every(500, () => { if (!r.t) return; const k = r.t, n = now(), c = q(".ft-clock"), at = n < k.starts_at * 1000 ? ["Starts in", k.starts_at] : n < k.writes_at * 1000 && n < k.ends_at * 1000 ? ["Reading time. Writing starts in", k.writes_at] : n < k.ends_at * 1000 ? ["Time remaining", k.ends_at] : n < k.closes_at * 1000 ? ["Handing in. Closes in", k.closes_at] : r.tiles.size ? ["Waiting for your check", 0] : ["The test is over", 0];
      c.querySelector("small").textContent = t(at[0]); c.querySelector("b").textContent = at[1] ? ftLeft(at[1] * 1000 - n) : r.tiles.size ? r.tiles.size : "00:00"; c.classList.toggle("low", at[1] === k.ends_at && k.ends_at * 1000 - n < 300000); });
    listen(window, "beforeunload", e => { if (r.t && ["reading", "running", "handin"].includes(r.t.phase)) { e.preventDefault(); e.returnValue = ""; } });
    const nameOf = d => (r.tiles.get(+d.s) || {s: {}}).s.full_name || "";
    async function talk(who) {
      if (r.talk === who) who = null;
      if (who && !r.mic) { const s = await openMic(); if (!r.live || r.mic) s.getTracks().forEach(x => x.stop()); else r.mic = s; if (!r.live) return; }
      r.talk = who; if (!who && r.mic) { r.mic.getTracks().forEach(x => x.stop()); r.mic = null; }
      r.tiles.forEach(k => { voice(k); tellK(k); ears(k); }); r.mates.forEach(m => { voiceM(m); tellM(m); }); drawMates();
      q("[data-ft=talk]").setAttribute("aria-pressed", r.talk === "all"); r.tiles.forEach(k => k.el.querySelector("[data-ft=say1]").setAttribute("aria-pressed", r.talk === k.id));
      if (r.talk) say(t(r.talk === "all" ? "Your microphone is on. Students with a live picture and the staff in the room hear you. A student can press Speak to answer you. Press again to stop." : r.mates.has(r.talk) ? "Your microphone is on for {who} only. Students do not hear you. Press again to stop." : "Your microphone is on for this student only, and the student can answer you. Press again to stop.").replace("{who}", () => r.mates.get(r.talk).name), "ok", 6000);
    }
    const addTime = async (title, url, body) => { const v = await ui.form(title, [{id: "m", label: t("Minutes to add"), type: "number", required: true, min: 1, max: 120, value: 5}], {okText: t("Add time")}); if (!v || !r.live) return; await api(url, "POST", {...body, minutes: +v.m}); r.poke(); };
    q(".ft-cf").onsubmit = async e => { e.preventDefault(); const v = val("ft_msg"); if (!v) return; try { await api(base + "/messages", "POST", {body: v, student_id: +$("#ft_to").value || null}); if (r.live) { $("#ft_msg").value = ""; r.poke(); } } catch (x) { if (r.live) say(x.message, "err"); } };
    // v0.8.92: the pages of a student who has handed in and waits
    async function pages(sid) {
      const s = (r.tiles.get(sid) || {}).s; if (!s) return;
      const list = ((await api(base + "/papers")).students.find(x => x.id === sid) || {files: []}).files; if (!r.live) return;
      const el = document.createElement("dialog"); el.className = "ft-dlg"; el.setAttribute("aria-label", s.full_name);
      el.innerHTML = `<div class="ft-ch"><h2 dir="auto">${esc(s.full_name)}</h2><button class="btn" data-a="x">${t("Close")}</button></div><p class="hint">${t("Check that every page is there and easy to read.")}</p><div class="rowflex ft-chkb"><button class="btn alt" data-a="ok">✓ ${t("OK, the student may finish")}</button><button class="btn danger" data-a="back">${t("Send back to the student")}</button></div><p class="msg err" role="alert" hidden></p>${list.length ? `<div class="ft-pages mt1">${list.map((f, i) => `<figure><figcaption>${esc(t("Page"))} ${i + 1} · <bdi>${esc(f.name || "")}</bdi></figcaption><div class="ft-sheet"><p class="hint">${t("Opening…")}</p></div></figure>`).join("")}</div>` : `<p class="msg warn">${t("No pages were handed in.")}</p>`}`;
      document.body.appendChild(el); const shut = () => el.remove(); r.stop.push(shut); el.onclose = shut; el.showModal();
      const act = async (b, body) => { busy(b, true); try { await api(`${base}/students/${sid}/action`, "POST", body); el.close(); if (r.live) r.poke(); } catch (x) { busy(b, false); const m = el.querySelector("[role=alert]"); m.textContent = x.message; m.hidden = false; } };
      el.querySelector("[data-a=x]").onclick = () => el.close();
      el.querySelector("[data-a=ok]").onclick = e => act(e.currentTarget, {action: "pages_ok"});
      el.querySelector("[data-a=back]").onclick = async e => { const b = e.currentTarget, why = await ui.ask(t("Send back to the student"), {label: t("What should the student do? For example: page 2 is not clear, take it again."), required: true, okText: t("Send back")}); if (why && el.isConnected) await act(b, {action: "pages_back", reason: why}); };
      for (const [i, f] of list.entries()) { const z = el.querySelectorAll(".ft-sheet")[i]; try { const b = await ftBlob(`${base}/files/${f.id}`); if (!el.isConnected) return; z.innerHTML = ""; await ftDraw(z, b); } catch (x) { if (el.isConnected) z.innerHTML = `<p class="msg err">${esc(x.message)}</p>`; } }
    }
    r.on = {chat: toggleChat, talk: () => talk("all"), pages: d => { pages(+d.s).catch(x => { if (r.live) say(x.message, "err"); }); }, say1: d => talk(+d.s), mate: d => talk(d.p),
      x: async () => { if (r.t && ["reading", "running"].includes(r.t.phase) && !await ui.confirm(t("Leave while the test is running? Students stay in the test, but you no longer see them."), {okText: t("Leave the room")})) return; leave(); },
      end: async () => { if (!await ui.confirm(t("End the test for everyone now? Students get {n} minutes to hand in.").replace("{n}", r.t.handin_min), {danger: true, okText: t("End the test")}) || !r.live) return; await api(base + "/end", "POST"); r.poke(); },
      time: () => addTime(t("Add time for everyone"), base + "/add-time", {}), time1: d => addTime(`${t("Add time")}: ${nameOf(d)}`, `${base}/students/${d.s}/action`, {action: "add_time"}),
      to: d => { if (q(".ft-chat").hidden) toggleChat(); $("#ft_to").value = d.s; $("#ft_msg").focus(); },
      handdown: async d => { await api(`${base}/students/${d.s}/action`, "POST", {action: "hand_down"}); r.poke(); },
      big: (d, b) => { const k = r.tiles.get(+d.s), on = !k.el.classList.contains("big"); r.tiles.forEach(z => { z.el.classList.remove("big"); z.el.querySelector("[data-ft=big]").textContent = t("Enlarge"); }); k.el.classList.toggle("big", on); b.textContent = t(on ? "Make smaller" : "Enlarge"); },
      hear: d => { const k = r.tiles.get(+d.s), on = !k.hear; r.tiles.forEach(z => { z.hear = z === k && on; ears(z); z.el.querySelector("[data-ft=hear]").setAttribute("aria-pressed", z.hear); }); },
      rm: async d => { const why = await ui.ask(`${t("Remove from the test")}: ${nameOf(d)}`, {label: t("Reason"), required: true, danger: true, okText: t("Remove")}); if (!why || !r.live) return; await api(`${base}/students/${d.s}/action`, "POST", {action: "remove", reason: why}); r.poke(); },
      let: async d => { await api(`${base}/students/${d.s}/action`, "POST", {action: "allow"}); r.poke(); }};
  }
  return {check, watch, close, get room() { return R; }};
})();
window.FT = FT;
