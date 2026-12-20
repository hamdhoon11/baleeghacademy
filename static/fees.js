/* Phase 4 screens: Fees tab for students and admins, fee notices on Home and Dashboard.
   Loaded after learning.js and reuses its helpers (api, apiForm, download, DO, tag, mvToday, S, t, esc, $, val, field, flash, render, mount, ui).
   Money, dates and invoice numbers are wrapped in <bdi dir="ltr"> so they stay left-to-right inside Dhivehi (right-to-left) text. */
const ltr = s => `<bdi dir="ltr">${esc(s)}</bdi>`;
const mvr = n => `<bdi dir="ltr">MVR ${esc(n)}</bdi>`;
const fxMonth = () => mvToday().slice(0, 7);
const fxMon = p => { const m = /^(\d{4})-(\d{2})$/.exec(p || ""); return m ? new Date(Date.UTC(+m[1], +m[2] - 1, 1)).toLocaleString("en", {month: "short", year: "numeric", timeZone: "UTC"}) : (p === "REG-FEE" ? t("Registration") : (p || "")); };   // v0.8.52: "Oct 2026"
const fxBadge = i => i.overdue ? tag(t("fx_st_overdue"), "bad") : i.partly_paid ? tag(t("fx_st_partial"), "warn")
  : tag(t("fx_st_" + i.status), {paid: "ok", waived: "ok", unpaid: "warn", slip_submitted: "warn"}[i.status] || "");
const fxPrMonth = () => (S.fxf || {}).prm || fxMonth();
// v0.8.66: one month, a range of fee months (from / to), or all months
const fxPrShift = (m, n) => { const d = new Date(Date.UTC(+m.slice(0, 4), +m.slice(5, 7) - 1 + n, 1)); return d.toISOString().slice(0, 7); };
const fxPrPeriod = () => { const f = S.fxf || {}, mode = f.prmode || "month";
  if (mode === "all") return {range: "all"};
  if (mode === "range") { const to = f.prt || fxMonth(), from = f.prf || fxPrShift(to, -5); return {from, to}; }
  return {month: fxPrMonth()}; };
const fxPrName = () => { const p = fxPrPeriod(); return p.month || (p.range ? "all-months" : `${p.from}_to_${p.to}`); };
const fxPrQuery = () => { const f = S.fxf || {}; return Object.entries({...fxPrPeriod(), course_id: f.prc, batch_id: f.prb, kind: f.prk, status: f.prs}).filter(([, v]) => v).map(([k, v]) => k + "=" + encodeURIComponent(v)).join("&"); };
const fxPrTag = r => tag(t(r.status_label), {paid: "ok", waived: "ok", partial: "warn", unpaid: "bad", none: ""}[r.status] || "");
const fxFile = ".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png";

DO.fxGo = () => { openTab("fees"); return false; };
DO.fxRcpt = async d => { await download(`/payments/${d.id}/receipt.pdf`, `receipt-${d.no}.pdf`); return false; };
DO.fxTab = d => { S.fxt = d.v; S.fxmsg = null; };
const fxSelect = k => { S.fxt = k; S.fxmsg = null; S.fxhl = null; };

// ---------- notices on existing screens ----------
const fxHome = views.home;
views.home = async () => {
  const h = await fxHome();
  if (S.user.role !== "student" || !S.user.tabs.includes("fees")) return h;
  let s; try { s = await api("/my/fees/summary"); } catch (x) { return h; }
  if (!s.open_count) return h;
  // v0.8.48: overdue (total and months) in red; what falls due in the next few days in yellow, until the due date; otherwise the old line
  const rm = s.reminder || {}, go_ = `<button class="btn sm alt" data-do="fxGo">${t("fx_view_fees")}</button>`;
  const ban = (cls, title, b) => `<div class="msg ${cls}" role="status" data-fee-reminder="${cls === "err" ? "overdue" : "due_soon"}"><b>${esc(t(title))}</b> ${esc(b.text)} ${go_}</div>`;
  const n = rm.overdue || rm.due_soon ? (rm.overdue ? ban("err", "Fees overdue:", rm.overdue) : "") + (rm.due_soon ? ban("warn", "Payment reminder:", rm.due_soon) : "")
    : `<div class="msg ${s.overdue_count ? "err" : "ok"}" role="status"><b>${t("fx_due_notice")}</b> ${mvr(s.balance_due)} · ${t("fx_due_on")} ${ltr(s.next_due)}${s.overdue_count ? " · " + t("fx_st_overdue") : ""} ${go_}</div>`;
  const i = h.indexOf("</h1>");
  return i < 0 ? n + h : h.slice(0, i + 5) + n + h.slice(i + 5);
};
// Session 8: the fee cards on the admin Dashboard are drawn by admin.js (views.dashboard); the old wrapper here was never shown.

// ---------- student ----------
DO.fxUp = d => { S.fxu = +d.id; };
DO.fxUpClose = () => { S.fxu = null; };

async function fxStudent() {
  const d = await api("/my/fees"), b = d.bank;
  mount(() => {
    onSubmit("fxs", async () => {   // an error keeps the form as typed (Session 1)
      const fd = new FormData();
      fd.append("amount_mvr", wholeNum("fxs_a", "fx_amount_sent", {min: 1, empty: false})); fd.append("transfer_date", val("fxs_d")); fd.append("reference", val("fxs_r"));
      const file = $("#fxs_f").files[0]; if (file) fd.append("file", file);
      await apiForm(`/invoices/${S.fxu}/slips`, fd); S.fxu = null;
      return t("fx_slip_sent");
    });
    if (S.fxhl) { const c = $("#inv-" + S.fxhl); S.fxhl = null; if (c) { c.scrollIntoView({block: "center"}); c.focus({preventScroll: true}); } }   // opened from a notification (Session 15)
  });
  const bank = b.configured
    ? `<p>${esc(b.bank_name)}<br>${esc(b.bank_account_name)}<br><b>${ltr(b.bank_account_number)}</b></p><p class="hint">${t("fx_bank_note")}</p>`
    : `<p>${t("fx_bank_missing")}</p>`;
  const form = i => `<form id="fxs" class="row"><label>${t("fx_amount_sent")}<input id="fxs_a" type="number" min="1" step="1" inputmode="numeric" value="${i.balance}" required></label>
    <label>${t("fx_transfer_date")}<input id="fxs_d" type="date" max="${mvToday()}" value="${mvToday()}" required></label>
    <label>${t("fx_reference")}<input id="fxs_r" maxlength="80"></label>
    <label>${t("fx_slip_file")}<input id="fxs_f" type="file" accept="${fxFile}" required></label>
    <p class="full hint">${t("fx_slip_hint")}</p>
    <button class="btn alt">${t("fx_send_slip")}</button> <button type="button" class="btn" data-do="fxUpClose">${t("close")}</button></form>`;
  const card = i => `<div class="panel${S.fxhl === i.id ? " next" : ""}" id="inv-${i.id}" tabindex="-1"><div class="cl"><div><b>${esc(i.description)}</b><br><span class="hint">${ltr(i.number)} · ${t("fx_due_on")} ${ltr(i.due_date)}</span></div>${fxBadge(i)}</div>
    <p>${t("fx_amount_due")}: ${mvr(i.amount_due_mvr)}${i.discount_mvr ? ` · ${t("fx_discount")}: ${mvr(i.discount_mvr)}` : ""}${i.paid_mvr ? ` · ${t("fx_paid")}: ${mvr(i.paid_mvr)}` : ""}${i.balance && !["paid", "waived"].includes(i.status) ? ` · <b>${t("fx_balance")}: ${mvr(i.balance)}</b>` : ""}</p>
    ${i.overdue ? `<div class="msg err">${t("fx_overdue_by")} ${ltr(i.days_overdue)}</div>` : ""}
    ${i.last_rejection ? `<div class="msg err"><b>${t("fx_slip_rejected")}:</b> ${esc(i.last_rejection.reason)}</div>` : ""}
    ${i.pending_slip ? `<div class="msg ok">${t("fx_slip_waiting")} ${mvr(i.pending_slip.amount_mvr)}</div>` : ""}
    ${S.fxu === i.id ? form(i) : i.can_upload ? `<button class="btn" data-do="fxUp" data-id="${i.id}">${t("fx_upload_slip")}</button>` : ""}</div>`;
  const hist = d.payments.length ? d.payments.map(p => `<div class="cl"><div>${ltr(p.paid_on)} · ${mvr(p.amount_mvr)} · ${t("fx_m_" + p.method)}<br><span class="hint">${ltr(p.receipt_no)} · ${ltr(p.period)}</span></div>
    ${p.reversed_at ? tag(t("fx_reversed"), "bad") : `<button class="btn sm" data-do="fxRcpt" data-id="${p.id}" data-no="${esc(p.receipt_no)}">${t("fx_receipt")}</button>`}</div>`).join("") : `<p>${t("empty")}</p>`;
  return `<h1>${t("fees")}</h1><p><button class="btn alt" data-do="fxMyStmt">${t("fx_statement")}</button> <span class="hint">${t("fx_statement_hint")}</span></p><div class="panel"><h2>${t("fx_bank")}</h2>${bank}</div>${d.invoices.length ? d.invoices.map(card).join("") : `<div class="panel"><p>${t("fx_no_invoices")}</p></div>`}
    <div class="panel"><h2>${t("fx_history")}</h2>${hist}</div>`;
}

// ---------- admin ----------
// Session 4: every reason is asked in a ui.js dialog; the server needs one for all of these
const fxAsk = (title, opts = {}) => ui.ask(title, {label: t("fx_prompt_reason"), required: true, multiline: true, ...opts});
const fxSet = (k, v) => { S.fxf = {...(S.fxf || {}), [k]: v}; };

DO.fxView = async d => { await viewFile(`/slips/${d.id}/file`, d.name || "slip"); return false; };
const fxDoVerify = async (id, amount, dup) => {
  if (dup && !await ui.confirm(t("fx_confirm_dup"), {danger: true, okText: t("fx_verify")})) return false;
  const r = await api(`/slips/${id}/verify`, "POST", {amount_mvr: amount, confirm_duplicate: dup});
  flash(`${t("fx_verified")}: ${r.receipt_no}`, true);
};
DO.fxVerify = d => fxDoVerify(d.id, $("#fxv_" + d.id).value.trim(), d.dup === "1");
DO.fxReject = async d => { const r = await fxAsk(t("reject"), {label: t("fx_prompt_reject")}); if (!r) return false; await api(`/slips/${d.id}/reject`, "POST", {reason: r}); flash(t("saved"), true); };
DO.fxMyStmt = async () => { await download("/my/fees/statement.pdf", "fee-statement.pdf"); return false; };
DO.fxStmt = async d => { await download(`/students/${d.id}/statement.pdf`, `fee-statement-${d.id}.pdf`); return false; };
// v0.8.36: one-tap check. The slip and the invoice facts side by side, with Verify and Reject in the same dialog
const fxMatch = s => s.amount_mvr === s.balance ? tag(t("fx_match_full"), "ok") : s.amount_mvr < s.balance ? tag(t("fx_match_part"), "warn") : tag(t("fx_match_over"), "bad");
DO.fxCheck = async d => {
  const s = (S.fxSlipList || []).find(x => x.id === +d.id); if (!s) return;
  const def = Math.min(s.amount_mvr, s.balance) || s.amount_mvr;
  const extra = `<div class="fx-check"><p><b>${esc(s.student_name)}</b> · ${ltr(s.invoice_number)} · ${esc(s.course_name)} ${esc(s.batch_code)}</p>
    <table><tbody><tr><th>${t("fx_amount_sent")}</th><td>${mvr(s.amount_mvr)} ${fxMatch(s)}</td></tr><tr><th>${t("fx_due")}</th><td>${mvr(s.amount_due_mvr)}</td></tr>
    <tr><th>${t("fx_paid_so_far")}</th><td>${mvr(s.paid_mvr)}</td></tr><tr><th>${t("fx_balance")}</th><td>${mvr(s.balance)}</td></tr>
    <tr><th>${t("fx_transfer_date")}</th><td>${ltr(s.transfer_date)}</td></tr>${s.reference ? `<tr><th>${t("fx_reference")}</th><td>${ltr(s.reference)}</td></tr>` : ""}</tbody></table>
    ${s.duplicates.length ? `<div class="msg err">${t("fx_dup_warn")} ${s.duplicates.map(x => ltr(x.invoice_number) + " " + esc(x.student_name)).join(", ")}</div>` : ""}
    <label>${t("fx_amount_received")}<input name="amount" type="number" min="1" step="1" inputmode="numeric" value="${def}"></label>
    <p><button type="button" class="btn sm danger" data-act="reject">${t("reject")}</button></p></div>`;
  const v = await fetchFile(`/slips/${s.id}/file`, {name: s.file_name || "slip", dialog: {title: t("fx_check_slip") + " · " + s.student_name, extra, okText: t("fx_verify"),
    collect: f => { const a = f.elements.amount.value.trim(); if (!(+a > 0)) { f.elements.amount.setAttribute("aria-invalid", "true"); throw new Error(t("fx_amount_needed")); } return {amount: a}; },
    init: (dl, id, finish) => { dl.querySelector('[data-act="reject"]').onclick = () => finish("reject"); }}});
  if (v === "reject") return DO.fxReject({id: s.id});
  if (v && v.amount) return fxDoVerify(s.id, v.amount, !!s.duplicate_verified);
  return false;
};
DO.fxGen = async () => {
  const r = await api("/invoices/generate", "POST", {month: val("fxg_m"), from_month: val("fxg_f") || undefined});
  S.fxGenResult = r.details.filter(x => x.reason !== "already_invoiced");   // shown under the button: who was skipped and why
  flash(`${t("fx_created")}: ${r.created} · ${t("fx_skipped")}: ${r.skipped_total}`, true);
};
DO.fxInvPdf = async d => { await download(`/invoices/${d.id}/invoice.pdf`, `${d.no}.pdf`); return false; };
const fxSkipText = r => ({fee_zero: t("fx_skip_fee_zero"), inactive_student: t("fx_skip_inactive_student"), not_enrolled_yet: t("fx_skip_not_enrolled_yet"),
  first_month_skipped: t("fx_skip_first_month_skipped"), already_invoiced: t("fx_skip_already_invoiced"), not_active: t("fx_skip_not_active")})[r] || r;
const fxSkipList = () => (S.fxGenResult || []).length ? `<div class="msg err"><b>${t("fx_skip_title")}</b><ul>${S.fxGenResult.map(x => `<li>${x.period ? ltr(x.period) + " · " : ""}${esc(x.student)} · ${esc(x.course)} ${esc(x.batch)}: ${esc(fxSkipText(x.reason))}</li>`).join("")}</ul></div>` : "";
// Session 4: one form instead of two prompts and the old "10%" convention
DO.fxDisc = async d => {
  const v = await ui.form(t("fx_discount") + (d.no ? " · " + d.no : ""), [
    {id: "kind", label: t("fx_kind"), type: "select", options: [["fixed", t("fx_disc_fixed")], ["percent", t("fx_disc_percent")]], value: "fixed"},
    {id: "value", label: t("fx_value"), type: "number", required: true, min: 1, step: 1, inputmode: "numeric"},
    {id: "reason", label: t("fx_prompt_reason"), type: "textarea", required: true, maxlength: 300}],
    {okText: t("fx_discount"), validate: x => x.kind === "percent" && +x.value > 100 ? t("fx_disc_over_100") : ""});
  if (!v) return false;
  await api(`/invoices/${d.id}/discount`, "POST", {kind: v.kind, value: v.value, reason: v.reason}); flash(t("saved"), true);
};
// v0.8.37: one reason for all the ticked invoices; each goes through the same route as its own button
DO.fxBulkWaive = async () => { const n = bulkSel("inv").length; const r = await fxAsk(t("fx_waive") + " · " + n, {okText: t("fx_waive")}); if (!r) return false; await bulkRun("inv", id => api(`/invoices/${id}/waive`, "POST", {reason: r})); };
DO.fxBulkVoid = async () => { const n = bulkSel("inv").length; const r = await fxAsk(t("fx_void") + " · " + n, {danger: true, okText: t("fx_void")}); if (!r) return false; await bulkRun("inv", id => api(`/invoices/${id}/void`, "POST", {reason: r})); };
DO.fxVoid = async d => { const r = await fxAsk(t("fx_void"), {danger: true, okText: t("fx_void")}); if (!r) return false; await api(`/invoices/${d.id}/void`, "POST", {reason: r}); flash(t("saved"), true); };
DO.fxWaive = async d => { const r = await fxAsk(t("fx_waive"), {okText: t("fx_waive")}); if (!r) return false; await api(`/invoices/${d.id}/waive`, "POST", {reason: r}); flash(t("saved"), true); };
DO.fxReopen = async d => { const r = await fxAsk(t("fx_reopen"), {okText: t("fx_reopen")}); if (!r) return false; await api(`/invoices/${d.id}/reopen`, "POST", {reason: r}); flash(t("saved"), true); };
DO.fxRev = async d => { const r = await fxAsk(t("fx_reverse"), {danger: true, okText: t("fx_reverse")}); if (!r) return false; await api(`/payments/${d.id}/reverse`, "POST", {reason: r}); flash(t("saved"), true); };
// v0.8.43: the office marks invoices paid and keeps the slip the person sent (WhatsApp, Viber, in person) with the payment
const FX_SLIP_ACCEPT = ".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png";
const fxPaidFields = (one, bal) => [
  ...(one ? [{id: "amount", label: t("fx_amount_received"), type: "number", required: true, min: 1, max: bal, step: 1, inputmode: "numeric", value: bal}] : []),
  {id: "method", label: t("fx_method"), type: "select", options: ["bank_transfer", "cash", "other"].map(m => [m, t("fx_m_" + m)]), value: "bank_transfer"},
  {id: "paid_on", label: t("fx_paid_on"), type: "date", required: true, max: mvToday(), value: mvToday(), hint: t("fx_paid_on_hint")},
  {id: "reference", label: t("fx_reference"), maxlength: 80},
  {id: "note", label: t("fx_note"), maxlength: 300},
  {id: "file", label: t("fx_attach_slip"), type: "file", accept: FX_SLIP_ACCEPT, hint: t("fx_attach_slip_hint")},
  {id: "notify", label: t("fx_tell_student"), type: "checkbox", value: one}];
async function fxSendPaid(ids, v) {
  const fd = new FormData();
  fd.append("invoice_ids", ids.join(","));
  if (v.amount) fd.append("amount_mvr", v.amount);
  for (const k of ["method", "paid_on", "reference", "note"]) fd.append(k, v[k] || "");
  if (v.notify) fd.append("notify", "1");
  if (v.file) fd.append("file", v.file);
  const r = await apiForm("/payments/mark-paid", fd);
  const noSlip = !v.file && (v.method || "bank_transfer") !== "cash" ? " " + t("Recorded without a slip: it is listed under “Payments without a slip” in Record payment, where you can attach it later.") : "";   // v0.8.81
  return t("fx_marked_paid").replace("{n}", r.payments.length).replace("{m}", fmtNum(r.total_mvr)) + (r.warnings.length ? " " + r.warnings.join(" ") : "") + noSlip;   // the message to show
}
DO.fxPaid = async d => {
  const bal = +d.bal;
  const v = await ui.form(t("fx_mark_paid") + " · " + (d.no || ""), fxPaidFields(true, bal), {okText: t("fx_mark_paid"), hint: (d.name ? d.name + " · " : "") + t("fx_balance") + ": MVR " + fmtNum(bal)});
  if (!v) return false;
  flash(await fxSendPaid([d.id], v), true);
};
DO.fxBulkPaid = async () => {
  const ids = [...bulkSel("inv")], list = (S.fxInvList || []).filter(i => ids.includes(i.id));
  const total = list.reduce((a, i) => a + i.balance, 0);
  const v = await ui.form(t("fx_mark_paid") + " · " + ids.length, fxPaidFields(false), {okText: t("fx_mark_paid"),
    hint: t("fx_bulk_paid_hint").replace("{n}", ids.length).replace("{m}", fmtNum(total)) + " " + list.map(i => i.number + " " + i.student_name).join(", ")});
  if (!v) return false;
  const msg = await fxSendPaid(ids, v); S.bulk.inv = []; flash(msg, true);
};
// ---- v0.8.45: revenue types, manual invoices, editing an invoice ----
async function fxTypes(fresh) { if (fresh || !S.fxTypeList) S.fxTypeList = await api("/revenue-types"); return S.fxTypeList; }
function fxBatchOpts() {
  const s = $("#fxm_b"); if (!s) return;
  const sid = +val("fxm_s"), mine = (S.fxEnr || []).filter(e => e.student_id === sid && ["active", "completed", "dropped"].includes(e.status));
  s.innerHTML = `<option value="">${esc(t("fx_no_batch"))}</option>` + mine.map(e => `<option value="${e.batch_id}">${esc(e.course_name + " " + e.batch_code)}</option>`).join("");
}
async function fxManualSend() {
  const fd = new FormData(), w = val("fxm_w");
  if (w === "student") { if (!val("fxm_s")) throw new Error(t("fx_choose_student")); fd.append("student_id", val("fxm_s")); if (val("fxm_b")) fd.append("batch_id", val("fxm_b")); }
  else { if (!val("fxm_cn")) throw new Error(t("fx_type_customer")); fd.append("customer_name", val("fxm_cn")); fd.append("customer_phone", val("fxm_cp")); }
  fd.append("revenue_type_id", val("fxm_t")); fd.append("amount_mvr", wholeNum("fxm_a", "fx_amount_mvr", {min: 1, empty: false}));
  for (const [k, id] of [["description", "fxm_d"], ["invoice_date", "fxm_id"], ["due_date", "fxm_dd"], ["note", "fxm_n"]]) fd.append(k, val(id));
  if ($("#fxm_p").checked) {
    fd.append("paid", "1"); fd.append("paid_amount_mvr", val("fxm_pa")); fd.append("method", val("fxm_pm")); fd.append("paid_on", val("fxm_pd")); fd.append("reference", val("fxm_pr"));
    if ($("#fxm_pt").checked) fd.append("notify", "1");
    if ($("#fxm_f").files[0]) fd.append("file", $("#fxm_f").files[0]);
  }
  const r = await apiForm("/invoices/manual", fd), i = r.invoice;
  return t("fx_invoice_made").replace("{no}", i.number).replace("{name}", i.student_name) + (r.payments.length ? " " + t("fx_marked_paid").replace("{n}", 1).replace("{m}", fmtNum(r.payments[0].amount_mvr)) : "") + (r.warnings.length ? " " + r.warnings.join(" ") : "");
}
DO.fxRtRename = async d => {
  const v = await ui.ask(t("fx_rename") + ": " + d.name, {label: t("fx_type_name"), value: d.name, required: true}); if (v === null) return false;
  await api("/revenue-types/" + d.id, "PATCH", {name: v}); S.fxTypeList = null; flash(t("saved"), true);
};
DO.fxRtCode = async d => {   // v0.8.64: the registry's Revenue Code (1001, 1002, ...)
  const v = await ui.ask(t("Code") + ": " + d.name, {label: t("Revenue Code in the registry"), value: d.code, maxlength: 12, hint: t("Like 1001. Used by the registry import and the income statement. Empty = no code.")});
  if (v === null || v === d.code) return false;
  await api("/revenue-types/" + d.id, "PATCH", {ledger_code: v}); S.fxTypeList = null; flash(t("saved"), true);
};
// v0.8.64: import the academy's Revenue Registry (the whole workbook or the template)
function fxRegImport() {
  const o = S.regRev = S.regRev || {walkin: false, add: true};
  const extra = `<div class="rowflex row"><label class="inl"><input type="checkbox" id="rr_walkin" ${o.walkin ? "checked" : ""}> ${esc(t("Student ID not in the portal: record it under their name"))}</label>`
    + `<label class="inl"><input type="checkbox" id="rr_add" ${o.add ? "checked" : ""}> ${esc(t("Add new codes (a new Revenue Code becomes a revenue type)"))}</label></div>`;
  mount(() => { for (const [id, k] of [["rr_walkin", "walkin"], ["rr_add", "add"]]) { const el = $("#" + id); if (el) el.onchange = () => { S.regRev = {...S.regRev, [k]: el.checked}; IMPS.revenue.query = fxRegQuery(); }; } });
  return impBox("revenue", t("Import the revenue registry (Excel)"), {query: fxRegQuery(), extra,
    hint: t("Upload the academy's registry workbook as it is, or the template (its Revenue Registry sheet). Check file first: nothing is saved. A payment already in the portal is skipped; a monthly or registration fee with an open invoice is paid on that invoice; anything else becomes a paid invoice with a receipt.")});
}
const fxRegQuery = () => { const o = S.regRev || {}; return `unknown=${o.walkin ? "walkin" : "refuse"}&add_codes=${o.add === false ? 0 : 1}`; };
DO.fxRtToggle = async d => { await api("/revenue-types/" + d.id, "PATCH", {is_active: d.on === "1"}); S.fxTypeList = null; flash(t("saved"), true); };
document.addEventListener("submit", async e => {
  if (e.target.id !== "fxrt") return; e.preventDefault();
  try { await api("/revenue-types", "POST", {name: val("fxrt_n"), ledger_code: val("fxrt_c")}); S.fxTypeList = null; flash(t("saved"), true); render(); } catch (x) { flash(x.message, false); }
});
DO.fxEdit = async d => {
  const i = (S.fxInvList || []).find(x => x.id === +d.id) || await api("/invoices/" + d.id), types = await fxTypes();
  const opts = types.filter(r => r.is_active || r.id === i.revenue_type).map(r => [String(r.id), r.name]);
  const v = await ui.form(t("edit") + " · " + i.number, [
    {id: "amount", label: t("fx_amount_mvr"), type: "number", required: true, min: 1, step: 1, inputmode: "numeric", value: i.amount_mvr, hint: i.discount_mvr ? t("fx_edit_disc_hint").replace("{m}", fmtNum(i.discount_mvr)) : t("fx_edit_amount_hint").replace("{m}", fmtNum(i.paid_mvr))},
    {id: "reason", label: t("fx_edit_reason"), hint: t("fx_edit_reason_hint")},
    {id: "type", label: t("fx_revenue_type"), type: "select", options: opts, value: String(i.revenue_type)},
    {id: "desc", label: t("fx_description"), required: true, value: i.description},
    {id: "due", label: t("fx_due_on"), type: "date", required: true, value: i.due_date},
    ...(i.walk_in ? [{id: "cn", label: t("fx_customer_name"), required: true, value: i.student_name}, {id: "cp", label: t("phone"), value: i.student_phone || ""}] : [])],
    {okText: t("save"), hint: i.student_name + " · " + t("fx_balance") + ": MVR " + fmtNum(i.balance), validate: v => +v.amount !== i.amount_mvr && !v.reason ? t("fx_edit_reason_needed") : null});
  if (!v) return false;
  const b = {revenue_type_id: v.type, description: v.desc, due_date: v.due};
  if (+v.amount !== i.amount_mvr) { b.amount_mvr = v.amount; b.reason = v.reason; }
  if (i.walk_in) { b.customer_name = v.cn; b.customer_phone = v.cp; }
  const r = await api("/invoices/" + i.id, "PATCH", b); flash(r.changed ? t("saved") : t("fx_nothing_changed"), true);
};
DO.fxEnd = async d => { await api("/discounts/" + d.id, "DELETE"); flash(t("saved"), true); };
DO.fxFamDel = async d => { await api(`/families/${d.fid}/members/${d.sid}`, "DELETE"); flash(t("saved"), true); };
DO.fxRemind = async d => {   // open the chat first (popup blockers need it inside the click), then record that it was sent
  if (d.url) window.open(d.url, "_blank", "noopener");
  await api(`/invoices/${d.id}/reminders`, "POST", {channel: d.ch, to: d.to}); flash(t("fx_reminder_logged"), true);
};
// v0.8.36: step through everyone not reminded today, oldest first; WhatsApp to the student (or the guardian when only that number is there)
DO.fxNext = async () => {
  const i = (S.fxOverdue || []).filter(x => !x.reminded_today && Object.keys(x.links).length).sort((a, b) => b.days_overdue - a.days_overdue)[0];
  if (!i) return;
  const who = i.links.student ? "student" : Object.keys(i.links)[0];
  return DO.fxRemind({id: i.id, ch: "whatsapp", to: who, url: i.links[who].whatsapp});
};
// v0.8.48: open WhatsApp with the person's message (inside the click, for pop-up blockers), then record it on each of their invoices
const fxRemFind = d => (S.fxRem || []).find(x => x.key === d.k && x.kind === d.kind);
DO.fxRem = async d => {
  const x = fxRemFind(d); if (!x) return;
  const l = x.links[d.to]; if (l) window.open(l.whatsapp, "_blank", "noopener");
  await api("/fees/reminders/sent", "POST", {key: x.key, kind: x.kind, to: d.to, channel: "whatsapp"}); flash(t("fx_reminder_logged"), true);
};
DO.fxRemNext = async d => {
  const x = (S.fxRem || []).find(y => y.kind === d.kind && !y.reminded_today && Object.keys(y.links).length);
  if (!x) return;
  return DO.fxRem({k: x.key, kind: x.kind, to: x.links.student ? "student" : Object.keys(x.links)[0]});
};
DO.fxRemMsg = async d => { const x = fxRemFind(d); if (x) await ui.show(x.name, `<p style="white-space:pre-wrap">${esc(x.message)}</p>`); return false; };
// v0.8.72: the grid's query. span "all" (the default) = every month that has a batch invoice, months made ahead included.
const fxGridQ = f => new URLSearchParams(Object.entries({end: f.period, months: f.period ? 1 : (f.span || "all"), batch_id: f.batch === "none" ? "" : f.batch, q: f.q}).filter(([, v]) => v)).toString();
const fxSpan = () => { const v = $("#fxrf_s") ? val("fxrf_s") : String((S.fxRec || {}).span || "all"); return v === "all" ? "all" : +v || "all"; };
// v0.8.53: the fee status grid (fxRecPick: a month not in the form's list widens the filters first, then picks it). Each cell = one student's fee for one month, coloured AND labelled (never colour alone).
const FXG = {paid: ["g-paid", "✓", "Paid"], waived: ["g-waived", "–", "Waived"], slip: ["g-slip", "◷", "Slip sent"], partial: ["g-part", "½", "Part paid"],
  unpaid: ["g-unpaid", "○", "Not paid"], overdue: ["g-over", "!", "Overdue"]};
function fxGrid(g) {
  if (!g.batches.length) return `<p>${esc(t("No fees for these months."))}</p>`;
  const legend = `<p class="hint m0">${Object.values(FXG).map(([c, i, l]) => `<span class="gc ${c}" aria-hidden="true">${i}</span> ${esc(t(l))}`).join(" &nbsp; ")} &nbsp; <sup class="gns" aria-hidden="true">📎</sup> ${esc(t("Paid, slip not uploaded"))}</p><p class="hint">${esc(t("Tap a red or yellow month to fill in the payment form below."))}</p>`;
  let colName = m => fxMon(m);   // v0.8.75: a month, or the Registration fee column (set per batch below)
  const cell = (x, m) => {
    if (!x) return `<td class="c"><span class="gc g-none" title="${esc(t(/^\d{4}-\d{2}$/.test(m) ? "No fee this month" : "No fee of this type"))}">·</span></td>`;
    const [cls, ic, lab] = FXG[x.status], pay = ["unpaid", "overdue", "partial"].includes(x.status);
    const tip = `${colName(m)}${x.n > 1 ? ` (${x.n})` : ""} · ${t(lab)} · MVR ${x.due}` + (x.paid ? ` · ${t("Paid")} ${x.paid}` : "") + (x.paid_on ? ` (${x.paid_on})` : "") + (x.balance ? ` · ${t("to pay")} ${x.balance}` : "")
      + (x.noslip && x.paid > 0 ? ` · ${t("Slip not uploaded")}` : "");
    const ns = x.noslip && x.paid > 0;   // v0.8.81: paid (in part or full) without a slip
    const inner = `<span aria-hidden="true">${ic}</span> ${pay ? x.balance.toLocaleString("en") : x.status === "paid" ? x.paid.toLocaleString("en") : ""}${ns ? `<sup class="gns" aria-hidden="true">📎</sup>` : ""}`;
    return `<td class="c">${pay ? `<button type="button" class="gc ${cls}" data-do="fxRecPick" data-id="${x.id}" title="${esc(tip)}" aria-label="${esc(tip)}">${inner}</button>` : `<span class="gc ${cls}" title="${esc(tip)}" aria-label="${esc(tip)}">${inner}</span>`}</td>`;
  };
  return legend + g.batches.map(b => {
    const sm = g.months.includes(fxMonth()) ? fxMonth() : g.months[g.months.length - 1], cur = b.months[sm];   // v0.8.72: this month when it is shown, not a month billed ahead
    const owing = b.students.filter(p => Object.values(p.cells).some(x => x.balance > 0)).length, late = b.students.filter(p => p.months_late).length;
    const ex = b.extras || [], cols = g.months.concat(ex.map(e => e.key)), nm = Object.fromEntries(ex.map(e => [e.key, t(e.label)]));
    colName = m => nm[m] || fxMon(m);
    return `<details class="sub" ${g.batches.length === 1 ? "open" : ""}><summary><b>${esc(b.name)}</b> <span class="hint">· ${b.students.length} ${esc(t(b.students.length === 1 ? "student" : "students"))}`
      + ` · ${esc(fxMon(sm))}: ${esc(t("Collected"))} ${mvr(cur.collected.toLocaleString("en"))} / ${mvr(cur.due.toLocaleString("en"))}${owing ? ` · ${owing} ${esc(t("still owe"))}` : ""}${late ? ` · <span class="bad">${late} ${esc(t("late"))}</span>` : ""}</span></summary>`
      + `<div class="scrollx"><table class="fg nostack"><thead><tr><th>${esc(t("Student"))}</th>${cols.map(m => `<th class="c${nm[m] ? " gx" : ""}">${esc(colName(m))}</th>`).join("")}</tr></thead><tbody>`
      + b.students.map(p => `<tr><th scope="row">${esc(p.name)}${p.student_code ? `<br><span class="hint">${esc(p.student_code)}</span>` : ""}${fxLate(p)}`
        + (p.student_id ? `<br><button type="button" class="linkbtn hint" data-do="fxNote" data-s="${p.student_id}" data-b="${b.batch_id}" data-n="${esc(p.name)}" data-v="${esc(p.note || "")}" title="${esc(p.note_by ? t("Comment by {n}").replace("{n}", p.note_by) + " · " + String(p.note_at || "").slice(0, 10) : t("Add a comment"))}">${p.note ? "✎ " + esc(p.note) : "+ " + esc(t("Comment"))}</button>` : "") + `</th>${cols.map(m => cell(p.cells[m], m)).join("")}</tr>`).join("")
      + `</tbody><tfoot><tr><th>${esc(t("Paid / not paid"))}</th>${cols.map(m => { const n = (b.counts || {})[m] || {paid: 0, not_paid: 0}; return `<td class="c">${n.paid} / <span class="${n.not_paid ? "bad" : ""}">${n.not_paid}</span></td>`; }).join("")}</tr><tr><th>${esc(t("Collected"))}</th>${cols.map(m => `<td class="c">${b.months[m].collected.toLocaleString("en")}</td>`).join("")}</tr>`
      + `<tr><th>${esc(t("To pay"))}</th>${cols.map(m => `<td class="c${b.months[m].outstanding ? " bad" : ""}">${b.months[m].outstanding.toLocaleString("en")}</td>`).join("")}</tr></tfoot></table></div></details>`;
  }).join("");
}
// v0.8.64: how far behind a student is in this batch (all overdue months, not only those shown), like the registry's "Need reminder 2nd month"
const fxLate = p => p.months_late ? `<br><span class="tag ${p.months_late > 1 ? "bad" : "warn"}" title="${esc(t("Overdue since {m}: MVR {a}").replace("{m}", fxMon(p.late_since)).replace("{a}", fmtNum(p.owed_late)))}">${esc(p.months_late === 1 ? t("1 month late") : t("{n} months late").replace("{n}", p.months_late))}</span>` : "";
DO.fxNote = async d => {
  const v = await ui.ask(t("Comment") + " · " + d.n, {label: t("Comment"), value: d.v || "", maxlength: 200, okText: t("save"), hint: t("For the office only. Leave empty to remove it.")});
  if (v === null || v === d.v) return false;
  await api("/fees/notes", "PUT", {student_id: +d.s, batch_id: +d.b, note: v}); flash(t("saved"), true);
};
DO.fxGridXlsx = async () => {   // v0.8.64: the grid as Excel, one sheet per batch (the registry's payment history sheets)
  const f = S.fxRec || {}, q = fxGridQ(f);
  await fetchFile("/fees/status-grid.xlsx" + (q ? "?" + q : ""), {name: "payment-history.xlsx"}); return false;
};
DO.fxRecPick = d => {
  if (!$(`#fxp_i option[value="${+d.id}"]`)) { S.fxRecPick = +d.id; S.fxRec = {...(S.fxRec || {}), period: "", q: ""}; return; }
  S.fxRecPick = +d.id; const fi = $("#fxp_i"); if (fi) { fi.value = d.id; const x = (S.fxRecInv || []).find(i => i.id === +d.id); if (x && $("#fxp_a")) $("#fxp_a").value = x.balance; $("#fxp_h").scrollIntoView({behavior: "smooth", block: "start"}); $("#fxp_a") && $("#fxp_a").focus({preventScroll: true}); } return false; };
DO.fxGridPdf = async () => {   // v0.8.54: the grid as shown (same batch, months and name)
  const f = S.fxRec || {}, q = fxGridQ(f);
  await fetchFile("/fees/status-grid.pdf" + (q ? "?" + q : ""), {name: "fee-status.pdf"}); return false;
};
// v0.8.81: payments recorded without a slip. Listed until a slip is attached or the office says none is needed. One slip can be attached
// to several ticked payments (one transfer for several months). Bank transfers and "other" by default; cash only when ticked.
function fxNsPanel(d, f) {
  const n = d.total, list = d.payments;
  const row = p => `<div class="cl"><label class="inl nsck"><input type="checkbox" class="nschk" value="${p.id}" aria-label="${esc(t("Tick") + " " + p.student_name + " " + p.receipt_no)}"></label>`
    + `<div><b>${esc(p.student_name || "")}</b>${p.student_code ? ` <span class="hint">${esc(p.student_code)}</span>` : ""} · ${mvr(fmtNum(p.amount_mvr))} · ${esc(t("fx_m_" + p.method))}`
    + `<br><span class="chip">${esc(t("For"))} ${esc(p.period ? fxMon(p.period) : (p.description || t("Other")))}</span> ${p.course_name ? `<span class="hint">${esc(p.course_name)} ${esc(p.batch_code || "")}</span>` : ""}`
    + `<br><span class="hint">${esc(t("Paid on"))} ${ltr(p.paid_on)} · ${ltr(p.receipt_no)}${p.reference ? " · " + esc(t("fx_reference")) + " " + esc(p.reference) : ""}${p.recorded_by_name ? " · " + esc(t("recorded by")) + " " + esc(p.recorded_by_name) : ""}</span></div>`
    + `<div class="seg"><button type="button" class="btn sm" data-do="fxSlipLater" data-id="${p.id}" data-n="${esc(p.student_name)}" data-a="${p.amount_mvr}" data-r="${esc(p.receipt_no)}">${esc(t("Attach slip"))}</button>`
    + `<button type="button" class="btn sm alt" data-do="fxNoSlip" data-id="${p.id}" data-n="${esc(p.student_name)}" data-r="${esc(p.receipt_no)}">${esc(t("No slip needed"))}</button></div></div>`;
  return `<details class="sub nsl" id="fx_ns" ${n ? "open" : ""}><summary><b>📎 ${esc(t("Payments without a slip"))}</b> ${n ? tag(String(n), "warn") : tag("0", "ok")}`
    + `<span class="hint"> · ${esc(t(n ? "marked paid, but no payment slip was uploaded" : "every payment has its slip"))}</span></summary>`
    + `<p class="hint">${esc(t("Attach the slip when you get it, or choose “No slip needed” (paid by cheque, slip lost) to take it off this list. Tick several to attach one slip that covered them all."))}${f.batch || f.q ? " " + esc(t("Filtered as above.")) : ""}</p>`
    + `<p class="rowflex"><label class="inl"><input type="checkbox" id="fxns_cash" ${S.fxNs.cash ? "checked" : ""}> ${esc(t("Include cash payments"))}${!S.fxNs.cash && d.cash_without_slip ? ` <span class="hint">(${d.cash_without_slip})</span>` : ""}</label>`
    + (n > 1 ? `<button type="button" class="btn sm alt" id="fxns_bulk" data-do="fxSlipLaterBulk" disabled>${esc(t("Attach one slip to the ticked payments"))}</button>` : "") + `</p>`
    + (list.map(row).join("") || `<p class="msg ok m0">${esc(t("Nothing missing."))}</p>`) + (n >= 500 ? `<p class="hint">${esc(t("Showing the latest 500."))}</p>` : "") + `</details>`;
}
function fxNsWire() {
  const c = $("#fxns_cash"); if (c) c.onchange = () => { S.fxNs.cash = c.checked; render(); };
  const upd = () => { const b = $("#fxns_bulk"); if (b) { const k = document.querySelectorAll(".nschk:checked").length; b.disabled = k < 2; b.textContent = t("Attach one slip to the ticked payments") + (k ? ` (${k})` : ""); } };
  document.querySelectorAll(".nschk").forEach(x => x.onchange = upd); upd();
}
async function fxAttachSlip(ids, title, hint) {
  const v = await ui.form(title, [{id: "file", label: t("Payment slip (PDF, JPG or PNG)"), type: "file", accept: FX_SLIP_ACCEPT, required: true}], {okText: t("Attach slip"), hint});
  if (!v || !v.file) return false;
  const fd = new FormData(); fd.append("payment_ids", ids.join(",")); fd.append("file", v.file);
  const r = await apiForm("/payments/slip", fd);
  flash(t("Slip attached to {n} payment(s).").replace("{n}", r.attached.length) + (r.warnings.length ? " " + r.warnings.join(" ") : ""), !r.warnings.length);
}
DO.fxSlipLater = d => fxAttachSlip([+d.id], t("Attach slip") + " · " + (d.r || ""), `${d.n || ""} · MVR ${fmtNum(+d.a || 0)}`);
DO.fxSlipLaterBulk = () => {
  const ids = [...document.querySelectorAll(".nschk:checked")].map(x => +x.value); if (!ids.length) return false;
  return fxAttachSlip(ids, t("Attach one slip") + " · " + ids.length, t("The same slip is attached to each ticked payment (one transfer that covered them all)."));
};
DO.fxNoSlip = async d => {
  const v = await ui.ask(t("No slip needed") + " · " + (d.r || ""), {label: t("Why is there no slip?"), required: true, maxlength: 200, okText: t("save"), hint: (d.n || "") + " · " + t("for example: paid by cheque, slip lost")});
  if (v == null) return false; await api(`/payments/${d.id}/no-slip`, "POST", {reason: v}); flash(t("Taken off the list."), true);
};
DO.fxNoSlipUndo = async d => { await api(`/payments/${d.id}/no-slip`, "POST", {undo: true}); flash(t("Back on the list of payments without a slip."), true); };

// v0.8.67: money received now for other fee months (months with no invoice yet too), and moving a payment to the month it was for
function fxPmPanel(studs, d) {
  const pm = S.fxPm || {}, list = (studs || []).filter(s => s.is_active !== 0).sort((a, b) => (a.full_name || "").localeCompare(b.full_name || ""));
  const head = `<h3 id="pm_h">${esc(t("Pay for months"))}</h3><p class="hint">${esc(t("For money paid now for other months: tick the months it was for. A month with no invoice yet gets one, then each ticked month is paid in full, with the date it was really paid."))}</p>`
    + `<div class="rowflex row"><label>${esc(t("Student"))}<select id="pm_s"><option value="">${esc(t("Choose a student"))}</option>${list.map(s => `<option value="${s.id}" ${String(pm.sid) === String(s.id) ? "selected" : ""}>${esc(s.full_name)}</option>`).join("")}</select></label></div>`;
  if (!pm.sid) return `<div class="sub pm">${head}</div>`;
  if (!d || !d.enrolments.length) return `<div class="sub pm">${head}<p class="hint">${esc(t("This student has no course or batch with a monthly fee."))}</p></div>`;
  const e = d.enrolments.find(x => String(x.enrollment_id) === String(pm.eid)) || d.enrolments[0];
  const word = {paid: t("Paid"), waived: t("Waived"), open: t("To pay"), none: t("No invoice yet")};
  const box = m => { const dis = m.state === "paid" || m.state === "waived" || m.after_end;   // v0.8.82: no fee after the batch's last class
    return `<label class="pmm ${m.state}${m.future ? " fut" : ""}${m.after_end ? " end" : ""}"><input type="checkbox" class="pmchk" value="${esc(m.month)}" data-b="${m.balance}" ${dis ? "disabled" : ""}${(pm.ticked || []).includes(m.month) && !dis ? " checked" : ""}>`
      + `<b>${esc(fxMon(m.month))}</b><span>${esc(m.after_end ? t("After the last class") : word[m.state])}${dis ? "" : " · " + mvr(m.balance)}</span></label>`; };
  return `<div class="sub pm">${head}${d.enrolments.length > 1 ? `<div class="rowflex row"><label>${esc(t("Course and batch"))}<select id="pm_e">${d.enrolments.map(x => `<option value="${x.enrollment_id}" ${x === e ? "selected" : ""}>${esc(x.course + " · " + x.batch)}</option>`).join("")}</select></label></div>` : `<p><b>${esc(e.course + " · " + e.batch)}</b> <span class="hint">${esc(t("started {m}").replace("{m}", fxMon(e.start_month)))}</span></p>`}`
    + `<form id="pm_f" data-e="${e.enrollment_id}"><fieldset class="pmg"><legend>${esc(t("Months this payment was for"))}</legend>${e.months.slice().reverse().map(box).join("")}</fieldset>`
    + `<p class="pmt">${esc(t("Total"))}: <b id="pm_tot">MVR 0</b> <span class="hint" id="pm_n"></span></p><div class="row">`
    + `${field("pm_m", t("fx_method"), "", ["cash", "bank_transfer", "other"].map(m => [m, t("fx_m_" + m)]))}<label>${t("Date paid")}<input id="pm_d" type="date" max="${mvToday()}" value="${mvToday()}"></label>`
    + `<label>${t("fx_reference")}<input id="pm_r"></label><label>${t("fx_note")}<input id="pm_n2"></label><label>${t("fx_attach_slip")}<input id="pm_file" type="file" accept="${FX_SLIP_ACCEPT}"></label>`
    + `<label class="inl"><input id="pm_t" type="checkbox"> ${esc(t("Tell the student"))}</label><button class="btn">${esc(t("Record payment for these months"))}</button></div></form></div>`;
}
function fxPmWire(d) {
  const s = $("#pm_s"); if (s) s.onchange = () => { S.fxPm = {sid: s.value}; render(); };
  const e = $("#pm_e"); if (e) e.onchange = () => { S.fxPm = {...S.fxPm, eid: e.value, ticked: []}; render(); };
  const f = $("#pm_f"); if (!f) return;
  const sum = () => { const ch = [...f.querySelectorAll(".pmchk:checked")]; $("#pm_tot").textContent = "MVR " + fmtNum(ch.reduce((a, x) => a + +x.dataset.b, 0));
    $("#pm_n").textContent = ch.length ? `(${ch.length} ${t(ch.length === 1 ? "month" : "months")})` : ""; S.fxPm = {...S.fxPm, ticked: ch.map(x => x.value)}; };
  f.querySelectorAll(".pmchk").forEach(x => x.onchange = sum); sum();
  f.onsubmit = async ev => {
    ev.preventDefault();
    const months = [...f.querySelectorAll(".pmchk:checked")].map(x => x.value);
    if (!months.length) { flash(t("Tick the months this payment was for"), false); return; }
    const fd = new FormData();
    fd.append("enrollment_id", f.dataset.e); fd.append("months", months.join(","));
    fd.append("method", val("pm_m")); fd.append("paid_on", val("pm_d")); fd.append("reference", val("pm_r")); fd.append("note", val("pm_n2"));
    if ($("#pm_t").checked) fd.append("notify", "1");
    if ($("#pm_file").files[0]) fd.append("file", $("#pm_file").files[0]);
    try {
      const r = await apiForm("/fees/pay-months", fd);
      S.fxPm = {sid: S.fxPm.sid, eid: S.fxPm.eid};
      flash(t("Recorded MVR {m} for {n}").replace("{m}", fmtNum(r.total_mvr)).replace("{n}", months.map(fxMon).join(", ")) + (r.warnings.length ? " " + r.warnings.join(" ") : ""), true); render();
    } catch (x) { flash(x.message, false); }
  };
}
DO.fxMove = async d => {
  const v = await ui.form(t("Move to another month") + " · " + d.n, [
    {id: "month", label: t("The fee month it was really for"), type: "month", required: true, value: ""},
    {id: "reason", label: t("Reason"), required: true, maxlength: 200, value: t("Paid in {m} for another month").replace("{m}", fxMon(d.m))}],
    {okText: t("Move"), hint: t("MVR {a} now on {m}. The receipt number and the date paid stay the same; the month it moves from is owed again (void it if the student did not attend).").replace("{a}", fmtNum(+d.a)).replace("{m}", fxMon(d.m))});
  if (!v) return false;
  const r = await api(`/payments/${d.id}/move`, "POST", v);
  flash(t("Moved from {a} to {b}").replace("{a}", fxMon(r.from_month)).replace("{b}", fxMon(r.to_month)), true);
};
DO.fxRecClear = () => { S.fxRec = {batch: "", q: "", period: "", span: (S.fxRec || {}).span || "all"}; };
DO.fxEmail = async d => { await api(`/invoices/${d.id}/reminders/email`, "POST", {}); flash(t("fx_email_sent"), true); };
DO.fxPrCsv = async () => { const q = fxPrQuery(); await download("/fees/payment-report.csv?" + q, `payments-${fxPrName()}.csv`); return false; };
DO.fxPrXlsx = async () => { const q = fxPrQuery(); await download("/fees/payment-report.xlsx?" + q, `payments-${fxPrName()}.xlsx`); return false; };
DO.fxPrOne = d => { S.fxf = {...(S.fxf || {}), prmode: "month", prm: d.m}; };   // a month of the range, on its own
DO.fxPrHist = d => { S.fxf = {...(S.fxf || {}), hist: +d.id}; };
DO.fxPrBack = () => { S.fxf = {...(S.fxf || {}), hist: null}; };
DO.fxXlsx = async () => { const m = val("fxr_m") || fxMonth(); await download("/fees/report.xlsx?month=" + m, `fees-${m}.xlsx`); return false; };   // v0.8.38
DO.fxPdf = async () => { const m = val("fxr_m") || fxMonth(); await fetchFile("/fees/report.pdf?month=" + m, {name: `fees-${m}.pdf`}); return false; };   // v0.8.48
DO.fxPrPdf = async () => { await fetchFile("/fees/payment-report.pdf?" + fxPrQuery(), {name: `payments-${fxPrName()}.pdf`}); return false; };
DO.fxRemPdf = async () => { await fetchFile("/fees/reminders.pdf", {name: "fees-due.pdf"}); return false; };
DO.fxCsv = async () => { const m = val("fxr_m") || fxMonth(); await download("/fees/report.csv?month=" + m, `fees-${m}.csv`); return false; };

// v0.8.48: small bar charts drawn with plain HTML (no chart library). Each bar has a tooltip and the numbers are in the table next to it.
const FX_C = {paid: "#2a78d6", owe: "#eb6834"};
const fxLegend = () => `<p class="hint m0"><span class="lg" style="background:${FX_C.paid}"></span> ${esc(t("fx_collected"))} &nbsp; <span class="lg" style="background:${FX_C.owe}"></span> ${esc(t("fx_outstanding"))}</p>`;
const fxTip = (name, a, b) => `${name}: ${t("fx_collected")} MVR ${a.toLocaleString("en")} · ${t("fx_outstanding")} MVR ${b.toLocaleString("en")}`;
function fxHBars(list) {   // [label, collected, still to pay]
  if (!list.length) return `<p>${t("empty")}</p>`;
  const max = Math.max(1, ...list.map(([, a, b]) => a + b));
  return `<div class="hbars" role="img" aria-label="${esc(t("By batch"))}">${list.map(([l, a, b]) => `<div class="hb" title="${esc(fxTip(l, a, b))}"><span class="hbl">${esc(l)}</span><span class="hbt">`
    + `${a ? `<i style="width:${(100 * a / max).toFixed(2)}%;background:${FX_C.paid}"></i>` : ""}${b ? `<i style="width:${(100 * b / max).toFixed(2)}%;background:${FX_C.owe}"></i>` : ""}</span>`
    + `<span class="hbv"><bdi dir="ltr">${(a + b).toLocaleString("en")}</bdi></span></div>`).join("")}</div>`;
}
function fxCols(list, label) {   // [month, collected, still to pay]; v0.8.66: label for screen readers
  const max = Math.max(1, ...list.map(([, a, b]) => a + b));
  const mon = p => { const [y, m] = p.split("-"); return new Date(Date.UTC(+y, +m - 1, 1)).toLocaleString("en", {month: "short", timeZone: "UTC"}) + " " + y.slice(2); };
  return `<div class="cols" role="img" aria-label="${esc(label || t("Last 6 months"))}">${list.map(([p, a, b]) => `<div class="col" title="${esc(fxTip(mon(p), a, b))}"><span class="colt">`
    + `${b ? `<i style="height:${(100 * b / max).toFixed(2)}%;background:${FX_C.owe}"></i>` : ""}${a ? `<i style="height:${(100 * a / max).toFixed(2)}%;background:${FX_C.paid}"></i>` : ""}</span>`
    + `<span class="hint">${esc(mon(p))}</span></div>`).join("")}</div>`;
}
const FX_OPEN = i => ["unpaid", "slip_submitted"].includes(i.status);
// v0.8.55: an invoice is in a batch by its own batch; one with no batch (hand-made) goes by the student's batches; "Not in a batch" = no batch on the invoice
const fxBk = (key, i) => fxBk1(key, i) && bfRec(key, i.student_id);
const fxBk1 = (key, i) => { const v = bfVal(key); if (!v || v === "sort") return true; if (v === "none") return !i.batch_id; return i.batch_id ? String(i.batch_id) === v : bfOf(i.student_id).map(String).includes(v); };
const invRow = i => `<div class="cl ${i.status === "void" ? "off" : ""}"><div>${FX_OPEN(i) ? bulkBox("inv", i.id, i.number + " " + i.student_name) + " " : ""}<b>${esc(i.student_name)}</b> ${fxBadge(i)}${rmTag("invoice", i.id)}${i.walk_in ? " " + tag(t("fx_not_in_portal")) : ""}<br><span class="hint">${ltr(i.number)} · ${i.course_name ? esc(i.course_name) + " " + esc(i.batch_code || "") : esc(i.description)} · ${esc(i.revenue_type_name || "")} · ${t("fx_due_on")} ${ltr(i.due_date)}</span><br>${mvr(i.amount_due_mvr)} · ${t("fx_balance")}: ${mvr(i.balance)}${i.status_reason ? `<br><span class="hint">${esc(i.status_reason)}</span>` : ""}</div>
  <div class="seg"><button class="btn sm" data-do="fxInvPdf" data-id="${i.id}" data-no="${esc(i.number)}">${t("fx_invoice_pdf")}</button>${i.status !== "void" ? `<button class="btn sm alt" data-do="fxEdit" data-id="${i.id}">${t("edit")}</button>` : ""}${["unpaid", "slip_submitted"].includes(i.status) && i.balance > 0 ? `<button class="btn sm" data-do="fxPaid" data-id="${i.id}" data-no="${esc(i.number)}" data-name="${esc(i.student_name)}" data-bal="${i.balance}">${t("fx_mark_paid")}</button>` : ""}${["unpaid", "slip_submitted"].includes(i.status) ? `<button class="btn sm" data-do="fxDisc" data-id="${i.id}" data-no="${esc(i.number)}">${t("fx_discount")}</button><button class="btn sm" data-do="fxWaive" data-id="${i.id}">${t("fx_waive")}</button><button class="btn sm" data-do="fxVoid" data-id="${i.id}">${t("fx_void")}</button>` : ""}${["void", "waived"].includes(i.status) ? `<button class="btn sm" data-do="fxReopen" data-id="${i.id}">${t("fx_reopen")}</button>` : ""}</div></div>`;

const FX = {
  async slips() {
    const [l0] = await Promise.all([api("/slips?status=pending"), bmLoad()]);   // v0.8.55: + Batch filter
    const l = bfSort("slips", l0.filter(x => bfKeep("slips", x.student_id) && bfRec("slips", x.student_id)), x => x.student_id, x => x.student_name); S.fxSlipList = l;
    const hl = S.fxhl; if (hl) mount(() => { const c = document.querySelector(`[data-inv="${hl}"]`); S.fxhl = null; if (c) { c.scrollIntoView({block: "center"}); c.focus({preventScroll: true}); } });
    return `<div class="panel"><h2>${t("fx_tab_slips")}</h2><div class="listbar">${bfBar("slips")}</div>${l.length ? l.map(s => `<div class="sub${hl === s.invoice_id ? " next" : ""}" data-inv="${s.invoice_id}" tabindex="-1"><b>${esc(s.student_name)}</b> · ${ltr(s.invoice_number)} · ${esc(s.course_name)} ${esc(s.batch_code)}<br>
      ${t("fx_amount_sent")}: ${mvr(s.amount_mvr)} · ${t("fx_balance")}: ${mvr(s.balance)} · ${t("fx_transfer_date")}: ${ltr(s.transfer_date)}${s.reference ? ` · ${t("fx_reference")}: ${ltr(s.reference)}` : ""}
      ${s.duplicates.length ? `<div class="msg err">${t("fx_dup_warn")} ${s.duplicates.map(x => ltr(x.invoice_number) + " " + esc(x.student_name)).join(", ")}</div>` : ""}
      <div class="rowflex row"><button class="btn sm" data-do="fxCheck" data-id="${s.id}">${t("fx_check_slip")}</button><button class="btn sm alt" data-do="fxView" data-id="${s.id}" data-name="${esc(s.file_name)}">${t("fx_view_slip")}</button>
      <label style="flex:0 1 150px">${t("fx_amount_received")}<input id="fxv_${s.id}" type="number" min="1" step="1" inputmode="numeric" value="${Math.min(s.amount_mvr, s.balance) || s.amount_mvr}"></label>
      <button class="btn" data-do="fxVerify" data-id="${s.id}" data-dup="${s.duplicate_verified ? 1 : 0}">${t("fx_verify")}</button><button class="btn alt" data-do="fxReject" data-id="${s.id}">${t("reject")}</button></div></div>`).join("") : `<p>${t("fx_no_slips")}</p>`}</div>`;
  },
  async invoices() {
    const f = S.fxf || {}, q = new URLSearchParams();
    if (f.month) q.set("month", f.month); if (f.status) q.set("status", f.status); if (f.q) q.set("q", f.q); if (f.rt) q.set("revenue_type", f.rt);
    const [l0, types] = await Promise.all([api("/invoices?" + q), fxTypes(), bmLoad()]);
    const l = bfSort("inv", l0.filter(i => fxBk("inv", i)), i => i.student_id, i => i.student_name, i => i.batch_id); S.fxInvList = l;   // v0.8.55
    mount(() => { const ff = $("#fxff"); if (ff) { $("#fxf_s").value = f.status || ""; $("#fxf_t").value = f.rt || ""; ff.onsubmit = e => { e.preventDefault(); fxSet("month", val("fxf_m")); fxSet("status", val("fxf_s")); fxSet("q", val("fxf_q")); fxSet("rt", val("fxf_t")); render(); }; } });
    return `<div class="panel"><h2>${t("fx_generate")}</h2><div class="rowflex row"><label>${t("fx_from_month")}<input id="fxg_f" type="month"></label><label>${t("fx_month")}<input id="fxg_m" type="month" value="${fxMonth()}"></label><button class="btn alt" data-do="fxGen">${t("fx_generate")}</button></div><p class="hint">${t("fx_generate_hint")} ${t("fx_from_month_hint")}</p>${fxSkipList()}</div>
      <div class="panel"><form id="fxff" class="row"><label>${t("fx_month")}<input id="fxf_m" type="month" value="${esc(f.month || "")}"></label>
      <label>${t("status")}<select id="fxf_s"><option value="">${t("fx_all_but_void")}</option><option value="all">${t("fx_all_with_void")}</option>${["unpaid", "slip_submitted", "overdue", "paid", "waived", "void"].map(s => `<option value="${s}">${t("fx_st_" + s)}</option>`).join("")}</select></label>
      <label>${t("fx_revenue_type")}<select id="fxf_t"><option value="">${t("all")}</option>${types.map(r => `<option value="${r.id}">${esc(r.name)}</option>`).join("")}</select></label>
      ${bfBar("inv")}<label>${t("fx_search")}<input id="fxf_q" value="${esc(f.q || "")}"></label><button class="btn">${t("fx_filter")}</button></form><p>${xlBtns("/invoices/export", q.toString(), "invoices")}</p></div>
      <div class="panel">${bulkBar("inv", [["fxBulkPaid", "fx_mark_paid"], ["fxBulkWaive", "fx_waive"], ["fxBulkVoid", "fx_void", true]], l.filter(FX_OPEN).map(i => i.id))}${bulkAll("inv", l.filter(FX_OPEN).map(i => i.id))}${l.length ? l.map(invRow).join("") : `<p>${t("empty")}</p>`}</div>`;
  },
  // v0.8.45: an invoice made by hand: a student (optionally tied to one of their batches) or someone not in the portal; can be paid in the same step
  async manual() {
    const [types, studs, enr] = await Promise.all([fxTypes(true), api("/users?role=student"), api("/enrollments")]);
    const act = types.filter(r => r.is_active);
    S.fxEnr = enr;
    mount(() => {
      const who = () => { const w = val("fxm_w"); $("#fxm_sbox").hidden = w !== "student"; $("#fxm_cbox").hidden = w !== "customer"; fxBatchOpts(); };
      const paid = () => { $("#fxm_pbox").hidden = !$("#fxm_p").checked; };
      if ($("#fxm_w")) { $("#fxm_w").onchange = who; $("#fxm_s").onchange = fxBatchOpts; $("#fxm_p").onchange = paid; who(); paid(); }
      onSubmit("fxm", fxManualSend);
    });
    const typeRow = r => `<div class="cl${r.is_active ? "" : " off"}"><div>${r.ledger_code ? `<span class="chip">${esc(r.ledger_code)}</span> ` : ""}<b>${esc(r.name)}</b> ${r.built_in ? tag(t("fx_built_in")) : ""} ${r.is_active ? "" : tag(t("inactive"), "warn")}<br><span class="hint">${t("fx_n_invoices").replace("{n}", r.invoices)}</span></div>
      <div class="seg"><button class="btn sm alt" data-do="fxRtRename" data-id="${r.id}" data-name="${esc(r.name)}">${t("fx_rename")}</button><button class="btn sm alt" data-do="fxRtCode" data-id="${r.id}" data-name="${esc(r.name)}" data-code="${esc(r.ledger_code || "")}">${t("Code")}</button>${r.built_in ? "" : `<button class="btn sm" data-do="fxRtToggle" data-id="${r.id}" data-on="${r.is_active ? 0 : 1}">${r.is_active ? t("fx_turn_off") : t("fx_turn_on")}</button>`}</div></div>`;
    return `<div class="panel"><h2>${t("fx_tab_manual")}</h2><p class="hint">${t("fx_manual_hint")}</p><form id="fxm" class="row">
      <label>${t("fx_bill_to")}<select id="fxm_w"><option value="student">${t("fx_bill_student")}</option><option value="customer">${t("fx_bill_customer")}</option></select></label>
      <div id="fxm_sbox" class="rowflex full">${pickField("fxm_s", "student", [["", "-"], ...studs.filter(u => u.is_active !== 0).map(u => [u.id, u.full_name + (u.login_id ? " (" + u.login_id + ")" : "")])], "")}
        <label>${t("fx_link_batch")}<select id="fxm_b"></select><span class="hint">${t("fx_link_batch_hint")}</span></label></div>
      <div id="fxm_cbox" class="rowflex full" hidden><label>${t("fx_customer_name")}<input id="fxm_cn" maxlength="100"></label><label>${t("phone")}<input id="fxm_cp" maxlength="30" inputmode="tel"></label></div>
      <label>${t("fx_revenue_type")}<select id="fxm_t">${act.map(r => `<option value="${r.id}">${esc(r.name)}</option>`).join("")}</select></label>
      <label>${t("fx_description")}<input id="fxm_d" maxlength="200" placeholder="${esc(t("fx_description_ph"))}"></label>
      <label>${t("fx_amount_mvr")}<input id="fxm_a" type="number" min="1" step="1" inputmode="numeric" required></label>
      <label>${t("fx_invoice_date")}<input id="fxm_id" type="date" value="${mvToday()}"><span class="hint">${t("fx_invoice_date_hint")}</span></label>
      <label>${t("fx_due_date_opt")}<input id="fxm_dd" type="date"></label>
      <label>${t("fx_note")}<input id="fxm_n" maxlength="300"></label>
      <label class="inl full"><input id="fxm_p" type="checkbox"> ${t("fx_already_paid")}</label>
      <div id="fxm_pbox" class="rowflex full" hidden>
        <label>${t("fx_amount_paid_opt")}<input id="fxm_pa" type="number" min="1" step="1" inputmode="numeric"><span class="hint">${t("fx_amount_paid_hint")}</span></label>
        ${field("fxm_pm", t("fx_method"), "", ["bank_transfer", "cash", "other"].map(m => [m, t("fx_m_" + m)]))}
        <label>${t("fx_paid_on")}<input id="fxm_pd" type="date" max="${mvToday()}" value="${mvToday()}"></label><label>${t("fx_reference")}<input id="fxm_pr" maxlength="80"></label>
        <label>${t("fx_attach_slip")}<input id="fxm_f" type="file" accept="${FX_SLIP_ACCEPT}"><span class="hint">${t("fx_attach_slip_hint")}</span></label>
        <label class="inl"><input id="fxm_pt" type="checkbox"> ${t("fx_tell_student")}</label></div>
      <button class="btn alt">${t("fx_create_invoice")}</button></form></div>
      <div class="panel"><h2>${t("fx_revenue_types")}</h2><p class="hint">${t("fx_revenue_types_hint")}</p>${types.map(typeRow).join("")}
      <form id="fxrt" class="row"><label>${t("fx_new_type")}<input id="fxrt_n" maxlength="60" required></label><label>${t("Code (optional)")}<input id="fxrt_c" maxlength="12" placeholder="1004"></label><button class="btn alt">${t("add")}</button></form></div>`
      + fxRegImport();
  },
  // v0.8.52: open fees batch by batch (tap a month to fill the form), and payments that say which month they paid for
  async record() {
    const f = S.fxRec = S.fxRec || {batch: "", q: "", period: "", span: "all"};   // v0.8.72: all months with invoices by default
    const qs = new URLSearchParams(Object.entries({batch_id: f.batch, period: f.period, q: f.q}).filter(([, v]) => v)).toString();
    const gq = fxGridQ(f);
    const pm = S.fxPm = S.fxPm || {sid: ""};
    const ns = S.fxNs = S.fxNs || {cash: false};   // v0.8.81: payments without a slip
    const nsq = new URLSearchParams(Object.entries({batch_id: f.batch, q: f.q, include_cash: ns.cash ? "1" : ""}).filter(([, v]) => v)).toString();
    const [inv, pays, bl, grid, studs, pmd, nsl] = await Promise.all([api("/invoices?status=open"), api("/payments" + (qs ? "?" + qs : "")), api("/batches").catch(() => []),
      f.batch === "none" ? {months: [], batches: []} : api("/fees/status-grid?" + gq).catch(() => ({months: [], batches: []})),
      api("/users?role=student").catch(() => []), pm.sid ? api("/fees/pay-months?student_id=" + pm.sid).catch(() => null) : null,
      api("/payments/missing-slips" + (nsq ? "?" + nsq : "")).catch(() => ({payments: [], total: 0, cash_without_slip: 0}))]);
    const key = i => i.batch_id ? String(i.batch_id) : "none";
    const shown = inv.filter(i => (!f.batch || key(i) === f.batch) && (!f.period || i.period === f.period) && (!f.q || (i.student_name || "").toLowerCase().includes(f.q.toLowerCase())));
    S.fxRecInv = inv;
    mount(() => {
      onSubmit("fxp", () => fxSendPaid([val("fxp_i")], {amount: wholeNum("fxp_a", "fx_amount_received", {min: 1, empty: false}), method: val("fxp_m"), paid_on: val("fxp_d"), reference: val("fxp_r"), note: val("fxp_n"), file: $("#fxp_f").files[0] || null, notify: $("#fxp_t").checked}));
      const fi = $("#fxp_i"); if (fi && S.fxRecPick && shown.some(i => i.id === S.fxRecPick)) { fi.value = S.fxRecPick; const x = inv.find(i => i.id === S.fxRecPick); if (x && $("#fxp_a")) $("#fxp_a").value = x.balance; }
      document.querySelectorAll(".fg").forEach(tb => { const box = tb.parentElement; box.scrollLeft = box.scrollWidth; });   // the latest month in view
      document.querySelectorAll("details.sub").forEach(d => d.addEventListener("toggle", () => d.querySelectorAll(".fg").forEach(tb => { tb.parentElement.scrollLeft = tb.parentElement.scrollWidth; })));
      const rf = $("#fxrf"); if (rf) rf.onsubmit = e => { e.preventDefault(); S.fxRec = {batch: val("fxrf_b"), period: val("fxrf_m"), q: val("fxrf_q"), span: fxSpan()}; render(); };
      const rd = () => ({batch: val("fxrf_b"), period: val("fxrf_m"), q: val("fxrf_q"), span: fxSpan()});
      for (const id of ["fxrf_b", "fxrf_m", "fxrf_s"]) { const el = $("#" + id); if (el) el.onchange = () => { S.fxRec = rd(); render(); }; }
      if (fi) fi.onchange = () => { const x = inv.find(i => i.id === +fi.value); if (x && $("#fxp_a")) $("#fxp_a").value = x.balance; };
      fxPmWire(pmd);
      fxNsWire();
    });
    // filters: batch, fee month, name (they narrow both the open fees and the payments below)
    const batches = [...new Map(inv.filter(i => i.batch_id).map(i => [String(i.batch_id), `${i.course_name || ""} ${i.batch_code || ""}`.trim()])).entries()];
    for (const b of bl || []) if (!batches.some(([k]) => k === String(b.id))) batches.push([String(b.id), `${b.course_name || ""} ${b.code || ""}`.trim()]);
    batches.sort((a, b) => a[1].localeCompare(b[1]));
    const months = [...new Set(inv.map(i => i.period).concat(pays.map(p => p.period), grid.available || []))].filter(Boolean).sort().reverse();   // v0.8.72: every month with an invoice
    const filt = `<form id="fxrf" class="row"><label>${esc(t("Batch"))}<select id="fxrf_b"><option value="">${esc(t("All batches"))}</option>${batches.map(([k, n]) => `<option value="${esc(k)}" ${f.batch === k ? "selected" : ""}>${esc(n)}</option>`).join("")}<option value="none" ${f.batch === "none" ? "selected" : ""}>${esc(t("No batch (other invoices)"))}</option></select></label>`
      + `<label>${esc(t("Fee month"))}<select id="fxrf_m"><option value="">${esc(t("All months"))}</option>${months.map(m => `<option value="${esc(m)}" ${f.period === m ? "selected" : ""}>${esc(fxMon(m))}</option>`).join("")}</select></label>`
      + (f.period ? "" : `<label>${esc(t("Show"))}<select id="fxrf_s"><option value="all" ${(f.span || "all") === "all" ? "selected" : ""}>${esc(t("All months with invoices"))}</option>${[3, 6, 12].map(n => `<option value="${n}" ${f.span === n ? "selected" : ""}>${esc(t("Last {n} months").replace("{n}", n))}</option>`).join("")}</select></label>`)
      + `<label>${esc(t("Student"))}<input id="fxrf_q" value="${esc(f.q)}" placeholder="${esc(t("Name"))}"></label><button class="btn alt">${esc(t("Show"))}</button>${f.batch || f.period || f.q ? `<button type="button" class="btn" data-do="fxRecClear">${esc(t("Clear"))}</button>` : ""}</form>`;
    // open fees grouped by batch, then by student; each month is a button that fills the form
    const groups = new Map();
    for (const i of shown) {
      const g = groups.get(key(i)) || {name: i.batch_id ? `${i.course_name || ""} ${i.batch_code || ""}`.trim() : t("No batch (other invoices)"), people: new Map(), total: 0};
      const pk = i.student_id || "w" + i.student_name;
      const pe = g.people.get(pk) || {name: i.student_name, items: []};
      pe.items.push(i); g.people.set(pk, pe); g.total += i.balance; groups.set(key(i), g);
    }
    const grp = [...groups.entries()].filter(([k]) => k === "none");   // v0.8.53: batches are shown in the fee status grid; this list keeps invoices with no batch
    const open = grp.map(([k, g]) => `<details class="sub" ${grp.length === 1 || f.batch ? "open" : ""}><summary><b>${esc(g.name)}</b> <span class="hint">· ${g.people.size} ${esc(t(g.people.size === 1 ? "student" : "students"))} · ${mvr(g.total.toLocaleString("en"))} ${esc(t("to pay"))}</span></summary>`
      + [...g.people.values()].sort((a, b) => a.name.localeCompare(b.name)).map(pe => `<div class="cl"><span>${esc(pe.name)}</span><span class="seg">${pe.items.sort((a, b) => a.period.localeCompare(b.period)).map(i => `<button type="button" class="btn sm ${i.status === "slip_submitted" ? "alt" : ""}" data-do="fxRecPick" data-id="${i.id}" title="${esc(i.number)}">${esc(fxMon(i.period))} · ${mvr(i.balance)}${i.status === "slip_submitted" ? " · " + esc(t("Slip sent")) : ""}</button>`).join("")}</span></div>`).join("")
      + `</details>`).join("");
    return `<div class="panel"><h2>${t("fx_tab_record")}</h2>${filt}${fxNsPanel(nsl, f)}
      <h3>${esc(t("Fee status by batch"))}</h3><p class="seg"><button type="button" class="btn sm alt" data-do="fxGridPdf">${esc(t("Download PDF"))}</button><button type="button" class="btn sm alt" data-do="fxGridXlsx">${esc(t("Download Excel"))}</button></p>${fxGrid(grid)}${open ? `<h3>${esc(t("Other invoices"))}</h3>${open}` : ""}${!inv.length ? `<p class="msg ok">${t("fx_nothing_open")}</p>` : ""}
      ${fxPmPanel(studs, pmd)}
      <h3 id="fxp_h">${esc(t("Record a payment"))}</h3>${shown.length ? `<form id="fxp" class="row">${field("fxp_i", t("fx_invoice"), "", shown.map(i => [i.id, `${fxMon(i.period)} · ${i.student_name} · ${i.course_name ? i.course_name + " " + (i.batch_code || "") : (i.description || "")} · MVR ${i.balance}`]))}
      <label>${t("fx_amount_received")}<input id="fxp_a" type="number" min="1" step="1" inputmode="numeric" required></label>${field("fxp_m", t("fx_method"), "", ["cash", "bank_transfer", "other"].map(m => [m, t("fx_m_" + m)]))}
      <label>${t("date")}<input id="fxp_d" type="date" max="${mvToday()}" value="${mvToday()}"></label><label>${t("fx_reference")}<input id="fxp_r"></label><label>${t("fx_note")}<input id="fxp_n"></label><label>${t("fx_attach_slip")}<input id="fxp_f" type="file" accept="${FX_SLIP_ACCEPT}"><span class="hint">${t("fx_attach_slip_hint")}</span></label><label class="inl"><input id="fxp_t" type="checkbox" checked> ${t("fx_tell_student")}</label><button class="btn alt">${t("fx_record")}</button></form>` : `<p>${t("empty")}</p>`}</div>
      <div class="panel"><h2>${t("fx_payments")}</h2><p class="hint">${esc(t("Each payment shows the fee month it paid for, and the day it was paid."))}${f.batch || f.period || f.q ? " " + esc(t("Filtered as above.")) : ""}</p>${pays.slice(0, 100).map(p => `<div class="cl ${p.reversed_at ? "off" : ""}"><div><b>${esc(p.student_name)}</b>${rmTag("payment", p.id)} · ${mvr(p.amount_mvr)} · ${t("fx_m_" + p.method)}<br><span class="chip">${esc(t("For"))} ${esc(fxMon(p.period))}</span> ${p.course_name ? `<span class="hint">${esc(p.course_name)} ${esc(p.batch_code || "")}</span>` : ""}<br><span class="hint">${esc(t("Paid on"))} ${ltr(p.paid_on)} · ${ltr(p.receipt_no)} · ${ltr(p.invoice_number)}${p.reversed_at ? " · " + esc(p.reverse_reason || "") : ""}</span></div>
      ${!p.reversed_at && p.needs_slip ? `<br>${tag(t("Slip not uploaded"), "warn")}` : !p.reversed_at && p.no_slip_at ? `<br><span class="chip">${esc(t("No slip needed"))}: ${esc(p.no_slip_reason || "")}</span> <button type="button" class="linkbtn hint" data-do="fxNoSlipUndo" data-id="${p.id}">${esc(t("Undo"))}</button>` : ""}
      <div class="seg">${p.reversed_at ? tag(t("fx_reversed"), "bad") : `${p.slip_id ? `<button class="btn sm alt" data-do="fxView" data-id="${p.slip_id}" data-name="${esc(p.slip_file_name || "slip")}">${t("fx_view_slip")}</button>` : p.method !== "gateway" ? `<button class="btn sm" data-do="fxSlipLater" data-id="${p.id}" data-n="${esc(p.student_name)}" data-a="${p.amount_mvr}" data-r="${esc(p.receipt_no)}">${esc(t("Attach slip"))}</button>` : ""}<button class="btn sm" data-do="fxRcpt" data-id="${p.id}" data-no="${esc(p.receipt_no)}">${t("fx_receipt")}</button>${p.invoice_kind === "monthly" && p.enrollment_id ? `<button class="btn sm alt" data-do="fxMove" data-id="${p.id}" data-m="${esc(p.period)}" data-n="${esc(p.student_name)}" data-a="${p.amount_mvr}">${esc(t("Move to another month"))}</button>` : ""}<button class="btn sm" data-do="fxRev" data-id="${p.id}">${t("fx_reverse")}</button>`}</div></div>`).join("") || `<p>${t("empty")}</p>`}</div>`;
  },
  async discounts() {
    const [ds, fams, en, st] = await Promise.all([api("/discounts"), api("/families"), api("/enrollments"), api("/users?role=student")]);
    const kinds = [["fixed", "MVR"], ["percent", "%"]];
    mount(() => {
      onSubmit("fxd", () => api("/discounts", "POST", {enrollment_id: val("fxd_e"), kind: val("fxd_k"), value: val("fxd_v"), reason: val("fxd_r")}));
      onSubmit("fxfam", () => api("/families", "POST", {name: val("fxfam_n"), concession_kind: val("fxfam_k"), concession_value: val("fxfam_v") || 0, concession_reason: val("fxfam_r")}));
      onSubmit("fxm", () => api(`/families/${val("fxm_f")}/members`, "POST", {student_id: val("fxm_s")}));
    });
    const dsHtml = ds.length ? ds.map(d => `<div class="cl"><div><b>${esc(d.student_name)}</b> · ${esc(d.course_name)} ${esc(d.batch_code)}<br>${d.kind === "percent" ? ltr(d.value + "%") : mvr(d.value)} · ${esc(d.reason)}</div><button class="btn sm" data-do="fxEnd" data-id="${d.id}">${t("fx_end")}</button></div>`).join("") : `<p>${t("empty")}</p>`;
    const famHtml = fams.length ? fams.map(f => `<div class="sub"><b>${esc(f.name)}</b> · ${f.concession_kind ? (f.concession_kind === "percent" ? ltr(f.concession_value + "%") : mvr(f.concession_value)) : t("fx_none")}${f.concession_reason ? " · " + esc(f.concession_reason) : ""}
      ${f.members.map(m => `<div class="cl"><span>${esc(m.full_name)}</span><button class="btn sm" data-do="fxFamDel" data-fid="${f.id}" data-sid="${m.student_id}">${t("fx_remove")}</button></div>`).join("")}</div>`).join("") : `<p>${t("empty")}</p>`;
    return `<div class="panel"><h2>${t("fx_recurring")}</h2>${dsHtml}${form("fxd", field("fxd_e", t("fx_enrollment"), "", en.filter(e => e.status === "active").map(e => [e.id, `${e.student_name} · ${e.course_name} ${e.batch_code}`])) + field("fxd_k", t("fx_kind"), "", kinds) + `<label>${t("fx_value")}<input id="fxd_v" type="number" min="1" step="1" required></label>` + `<label>${t("fx_reason")}<input id="fxd_r" required></label>`, "add")}</div>
      <div class="panel"><h2>${t("fx_families")}</h2><p class="hint">${t("fx_family_hint")}</p>${famHtml}
      ${form("fxfam", `<label>${t("fx_family_name")}<input id="fxfam_n" required></label>` + field("fxfam_k", t("fx_kind"), "", kinds) + `<label>${t("fx_value")}<input id="fxfam_v" type="number" min="0" step="1"></label><label>${t("fx_reason")}<input id="fxfam_r"></label>`, "add")}
      ${fams.length && st.length ? form("fxm", field("fxm_f", t("fx_family_name"), "", fams.map(f => [f.id, f.name])) + field("fxm_s", "student", "", st.map(s => [s.id, s.full_name])), t("fx_add_member")) : ""}</div>`;
  },
  async overdue() {
    const [r] = await Promise.all([api("/fees/overdue"), bmLoad()]);
    const l = bfSort("over", r.items.filter(i => fxBk("over", i)), i => i.student_id, i => i.student_name, i => i.batch_id);   // v0.8.55
    const btn = (i, who, ch, url) => `<button class="btn sm" data-do="fxRemind" data-id="${i.id}" data-ch="${ch}" data-to="${who}" data-url="${esc(url)}">${ch === "whatsapp" ? t("fx_whatsapp") : t("fx_viber")}${who === "guardian" ? " · " + t("fx_guardian") : ""}</button>`;
    S.fxOverdue = l;
    const left = l.filter(i => !i.reminded_today && Object.keys(i.links).length).length;
    const next = l.length ? `<p class="rowflex">${left ? `<button class="btn" data-do="fxNext">${t("fx_remind_next")}</button>` : ""}<span class="hint">${left ? t("fx_remind_left").replace("{n}", left) : t("fx_remind_done")}</span></p>` : "";
    return `<div class="panel"><h2>${t("fx_tab_overdue")}</h2><div class="listbar">${bfBar("over")}</div>${next}${r.email_enabled ? "" : `<p class="hint">${t("fx_email_off")}</p>`}${l.length ? l.map(i => `<div class="sub"><b>${esc(i.student_name)}</b>${i.batch_code ? ` <span class="hint bft">${esc((i.course_name || "") + " " + i.batch_code)}</span>` : ""} · ${ltr(i.number)} · ${mvr(i.balance)}<br><span class="hint">${t("fx_overdue_by")} ${ltr(i.days_overdue)} · ${t("fx_due_on")} ${ltr(i.due_date)}</span>
      ${i.last_reminder ? `<div class="msg ${i.reminded_today ? "err" : "ok"}">${t("fx_last_reminder")}: ${esc(i.last_reminder.channel)} · ${ltr(i.last_reminder.sent_at.slice(0, 10))} · ${esc(i.last_reminder.by_name || "")}${i.reminded_today ? " · " + t("fx_reminded_today") : ""}</div>` : ""}
      <div class="seg"><button class="btn sm" data-do="fxPaid" data-id="${i.id}" data-no="${esc(i.number)}" data-name="${esc(i.student_name)}" data-bal="${i.balance}">${t("fx_mark_paid")}</button>${Object.entries(i.links).map(([who, k]) => btn(i, who, "whatsapp", k.whatsapp) + btn(i, who, "viber", k.viber)).join("") || `<span class="hint">${t("fx_no_phone")}</span>`}${r.email_enabled ? `<button class="btn sm" data-do="fxEmail" data-id="${i.id}">${t("fx_email")}</button>` : ""}</div></div>`).join("") : `<p>${t("fx_no_overdue")}</p>`}</div>`;
  },
  // v0.8.48: one reminder per person with the total and the months; overdue, and due in the next few days (WhatsApp opens with the message written)
  async reminders() {
    const [r] = await Promise.all([api("/fees/reminders"), bmLoad()]);
    for (const k of ["overdue", "due_soon"]) {   // v0.8.55: Batch filter (people not in the portal count as "Not in a batch")
      r[k] = bfSort("rem", r[k].filter(x => bfKeep("rem", x.student_id) && bfRec("rem", x.student_id)), x => x.student_id, x => x.name);
      r.totals[k] = {people: r[k].length, amount: r[k].reduce((a, x) => a + x.total, 0)};
    }
    S.fxRem = r.overdue.concat(r.due_soon);
    const wa = (x, who) => `<button class="btn sm" data-do="fxRem" data-k="${esc(x.key)}" data-kind="${x.kind}" data-to="${who}">${t("fx_whatsapp")}${who === "guardian" ? " · " + t("fx_guardian") : ""}</button>`;
    const card = x => `<div class="sub"><div class="cl"><div><b>${esc(x.name)}</b> ${x.walk_in ? tag(t("fx_not_in_portal")) : `<span class="hint">${esc(x.student_code || "")}</span>${bfTag(x.student_id)}`}<br>`
      + `${x.kind === "overdue" ? tag(t("fx_st_overdue"), "bad") + ` <span class="hint">${esc(t("oldest {n} days late").replace("{n}", x.days_overdue))}</span>` : tag(x.days_left ? t("due in {n} days").replace("{n}", x.days_left) : t("due today"), "warn") + ` <span class="hint">${t("fx_due_on")} ${ltr(x.first_due)}</span>`}</div><b>${mvr(x.total.toLocaleString("en"))}</b></div>`
      + `<p class="m0">${x.months.map(m => `<span class="chip">${esc(m)}</span>`).join(" ")}</p>`
      + `<div class="hint">${x.items.map(i => `${esc(i.month)} · ${esc(i.what)}: ${mvr(i.balance)}`).join("<br>")}</div>`
      + (x.slips_waiting ? `<div class="hint">${esc(t("{n} slip(s) waiting to be checked are not counted").replace("{n}", x.slips_waiting))}</div>` : "")
      + (x.last_reminder ? `<div class="msg ${x.reminded_today ? "err" : "ok"} mt1">${t("fx_last_reminder")}: ${esc(x.last_reminder.channel)} · ${ltr(String(x.last_reminder.sent_at).slice(0, 10))} · ${esc(x.last_reminder.by_name || "")}${x.reminded_today ? " · " + t("fx_reminded_today") : ""}</div>` : "")
      + `<div class="seg">${Object.keys(x.links).map(who => wa(x, who)).join("") || `<span class="hint">${t("fx_no_phone")}</span>`}<button class="btn sm alt" data-do="fxRemMsg" data-k="${esc(x.key)}" data-kind="${x.kind}">${esc(t("See message"))}</button></div></div>`;
    const sec = (kind, title, hint, list, tot) => {
      const left = list.filter(x => !x.reminded_today && Object.keys(x.links).length).length;
      return `<div class="panel"><h2>${esc(title)} <span class="hint">· ${tot.people} · ${mvr(tot.amount.toLocaleString("en"))}</span></h2><p class="hint">${esc(hint)}</p>`
        + (list.length ? `<p class="rowflex">${left ? `<button class="btn" data-do="fxRemNext" data-kind="${kind}">${t("fx_remind_next")}</button>` : ""}<span class="hint">${left ? t("fx_remind_left").replace("{n}", left) : t("fx_remind_done")}</span></p>` + list.map(card).join("") : `<p>${esc(t(kind === "overdue" ? "Nobody has overdue fees." : "Nothing falls due in these days."))}</p>`)
        + `</div>`;
    };
    const slips = r.slips_only.length ? `<div class="panel"><h2>${esc(t("Slips waiting"))}</h2><p class="hint">${esc(t("These people sent a slip; check it in Payment slips. They are not reminded."))}</p>${r.slips_only.map(x => `<div class="cl"><span>${esc(x.name)}</span><span class="hint">${x.slips_waiting}</span></div>`).join("")}</div>` : "";
    return `<div class="listbar">${bfBar("rem")}</div><p class="hint">${esc(t("rem_hint").replace("{n}", r.window_days))}</p><p><button type="button" class="btn sm alt" data-do="fxRemPdf">${t("Download PDF")}</button></p>`
      + sec("overdue", t("Overdue"), t("rem_overdue_hint"), r.overdue, r.totals.overdue)
      + sec("due_soon", t("Due in the next {n} days").replace("{n}", r.window_days), t("rem_soon_hint"), r.due_soon, r.totals.due_soon) + slips;
  },
  async payrep() {
    const f = S.fxf || {};
    if (f.hist) {
      const h = await api("/fees/student-history/" + f.hist);
      return `<div class="panel"><p><button class="btn sm alt" data-do="fxPrBack">${t("Back")}</button></p><h2>${esc(h.student.full_name)} <span class="hint">${esc(h.student.student_code || "")}</span></h2>
        <p>${t("Due")}: ${mvr(h.totals.due)} · ${t("fx_collected")}: ${mvr(h.totals.paid)} · ${t("fx_balance")}: ${mvr(h.totals.balance)}</p>
        ${h.invoices.map(i => `<div class="sub"><b>${ltr(i.period)}</b> · ${i.kind === "manual" || !i.course_name ? esc(i.description) : esc(i.course_name) + " " + esc(i.batch_code || "")} · ${esc(i.revenue_type_name || "")} · ${mvr(i.amount_due_mvr)} · ${t("fx_balance")}: ${mvr(i.balance_mvr)} ${tag(t("fx_st_" + i.status), i.status === "paid" ? "ok" : "warn")}
          ${i.payments.map(p => `<div class="hint">${ltr(p.paid_on)} · ${mvr(p.amount_mvr)} · ${esc(p.method)} · ${ltr(p.receipt_no)}${p.reversed_at ? " · " + t("Reversed") : ""}</div>`).join("") || `<div class="hint">${t("No payments yet")}</div>`}</div>`).join("") || `<p>${t("empty")}</p>`}</div>`;
    }
    const [r, courses, batches] = await Promise.all([api("/fees/payment-report?" + fxPrQuery()), api("/courses"), api("/batches")]);
    const T_ = r.totals, sel = (id, cur, opts) => `<select id="${id}"><option value="">${t("All")}</option>${opts.map(([v, l]) => `<option value="${esc(v)}" ${String(cur || "") === String(v) ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>`;
    const mode = f.prmode || "month", many = r.months.length > 1;
    const keep = () => ({prm: $("#fxp_m") ? val("fxp_m") || fxMonth() : f.prm, prf: $("#fxp_f") ? val("fxp_f") : f.prf, prt: $("#fxp_t") ? val("fxp_t") : f.prt,
                         prc: val("fxp_c"), prb: val("fxp_b"), prk: val("fxp_k"), prs: val("fxp_s")});
    mount(() => {
      const fm = $("#fxpr"); if (fm) fm.onsubmit = e => { e.preventDefault(); S.fxf = {...(S.fxf || {}), ...keep()}; render(); };
      const md = $("#fxp_mode"); if (md) md.onchange = () => { S.fxf = {...(S.fxf || {}), ...keep(), prmode: md.value}; render(); };
    });
    const when = mode === "range" ? `<label>${t("From")}<input id="fxp_f" type="month" value="${esc(r.from)}" required></label><label>${t("To")}<input id="fxp_t" type="month" value="${esc(r.to)}" required></label>`
      : mode === "all" ? "" : `<label>${t("fx_month")}<input id="fxp_m" type="month" value="${esc(r.month)}"></label>`;
    const MONS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], mlab = m => `${t(MONS[+m.slice(5) - 1])} ${m.slice(0, 4)}`;
    const bm = r.by_month || [], sum = k => bm.reduce((a, x) => a + (x[k] || 0), 0);
    const rangePanels = !many ? "" : `<div class="panel"><h2>${esc(t("Month by month"))}</h2><p class="hint">${esc(t("By fee month: the month each fee is for. Tap a month to see it on its own."))}${r.trimmed ? " " + esc(t("Only the last 36 months are shown.")) : ""}</p>${fxLegend()}${fxCols(bm.map(x => [x.month, x.paid, x.balance]), t("Collected and outstanding, month by month"))}
      <div class="scrollx mt1"><table class="nostack fxbm"><thead><tr><th>${t("fx_month")}</th><th>${t("Students")}</th><th>${t("Due")}</th><th>${t("Paid")}</th><th>${t("fx_balance")}</th><th>${t("Paid in full")}</th><th>${t("Not fully paid")}</th><th>${t("fx_other_invoices")}</th></tr></thead><tbody>`
      + bm.map(x => `<tr><td><button type="button" class="linkbtn" data-do="fxPrOne" data-m="${esc(x.month)}">${esc(mlab(x.month))}</button></td><td>${x.students}</td><td>${mvr(x.due)}</td><td>${mvr(x.paid)}</td><td>${x.balance ? `<b>${mvr(x.balance)}</b>` : mvr(0)}</td><td>${x.paid_count}</td><td>${x.unpaid_count + x.partial_count ? tag(String(x.unpaid_count + x.partial_count), "bad") : "0"}</td><td>${x.other_invoices ? `${mvr(x.other_paid)} / ${mvr(x.other_due)}` : "–"}</td></tr>`).join("")
      + `</tbody><tfoot><tr><th>${t("Total")}</th><td>${r.totals.students}</td><td>${mvr(sum("due"))}</td><td>${mvr(sum("paid"))}</td><td><b>${mvr(sum("balance"))}</b></td><td>${sum("paid_count")}</td><td>${sum("unpaid_count") + sum("partial_count")}</td><td>${mvr(sum("other_paid"))} / ${mvr(sum("other_due"))}</td></tr></tfoot></table></div></div>`
      + `<div class="panel"><h2>${esc(t("By student over these months"))}</h2>${(r.by_student || []).length ? `<div class="scrollx"><table><thead><tr><th>${t("Student")}</th><th>${t("Months")}</th><th>${t("Due")}</th><th>${t("Paid")}</th><th>${t("fx_balance")}</th><th>${t("Months not fully paid")}</th><th></th></tr></thead><tbody>`
      + r.by_student.map(x => `<tr><td>${esc(x.student_name)} ${x.walk_in ? tag(t("fx_not_in_portal")) : `<span class="hint">${esc(x.student_code || "")}</span>`}${x.courses.length ? `<br><span class="hint">${esc(x.courses.join(", "))}</span>` : ""}</td><td>${x.months}</td><td>${mvr(x.due)}</td><td>${mvr(x.paid)}</td><td>${x.balance ? `<b>${mvr(x.balance)}</b>` : mvr(0)}</td><td>${x.unpaid_months.map(m => ltr(m)).join(", ") || "–"}</td><td>${x.student_id ? `<button class="btn sm" data-do="fxPrHist" data-id="${x.student_id}">${t("History")}</button>` : ""}</td></tr>`).join("")
      + `</tbody></table></div>` : `<p>${t("empty")}</p>`}</div>`;
    return `<div class="panel"><form id="fxpr" class="rowflex row"><label>${t("Period")}<select id="fxp_mode">${[["month", t("One month")], ["range", t("From – to (range)")], ["all", t("All months")]].map(([v, l]) => `<option value="${v}" ${v === mode ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></label>${when}
      <label>${t("Course")}${sel("fxp_c", f.prc, courses.map(c => [c.id, c.name]))}</label><label>${t("Batch")}${sel("fxp_b", f.prb, batches.map(b => [b.id, (b.course_name || "") + " " + b.code]))}</label>
      <label>${t("Type")}${sel("fxp_k", f.prk, [["course", t("Course")], ["tuition", t("Tuition class")]])}</label>
      <label>${t("Status")}${sel("fxp_s", f.prs, [["paid", t("Paid")], ["partial", t("Partially Paid")], ["unpaid", t("Unpaid")], ["waived", t("Waived")], ["none", t("No invoice")]])}</label>
      <button class="btn">${t("fx_show")}</button><button type="button" class="btn alt" data-do="fxPrCsv">${t("fx_csv")}</button><button type="button" class="btn alt" data-do="fxPrXlsx">${t("Download Excel")}</button><button type="button" class="btn alt" data-do="fxPrPdf">${t("Download PDF")}</button></form></div>
      ${many ? `<p class="hint">${esc(t("Fee months {a} to {b}").replace("{a}", mlab(r.from)).replace("{b}", mlab(r.to)))} · ${r.months.length} ${esc(t("months"))}</p>` : ""}
      <div class="stats">${[[t("Students"), T_.students, 0], [t("Due"), T_.due, 1], [t("fx_collected"), T_.paid, 1], [t("fx_outstanding"), T_.balance, 1]].map(([k, v, m]) => `<div class="stat"><b>${m ? mvr(v) : v}</b>${k}</div>`).join("")}</div>
      ${rangePanels}
      <div class="panel">${many ? `<h2>${esc(t("Every fee, month by month"))} <span class="hint">(${r.rows.length})</span></h2>` : ""}${r.rows.length ? `<table><thead><tr><th>${t("Student")}</th><th>${t("Course")}</th><th>${t("Batch")}</th>${many ? `<th>${t("fx_month")}</th>` : ""}<th>${t("Fee")}</th><th>${t("Status")}</th><th>${t("Paid")}</th><th>${t("fx_balance")}</th><th>${t("Payment dates")}</th><th></th></tr></thead><tbody>${r.rows.map(x => `<tr><td>${esc(x.student_name)} <span class="hint">${esc(x.student_code || "")}</span></td><td>${esc(x.course_name)}</td><td>${esc(x.batch_code)}</td>${many ? `<td>${ltr(x.month)}</td>` : ""}<td>${mvr(x.monthly_fee_mvr)}</td><td>${fxPrTag(x)}</td><td>${mvr(x.paid_mvr)}</td><td>${mvr(x.balance_mvr)}</td><td>${x.payments.map(p => ltr(p.paid_on)).join(", ")}</td><td><button class="btn sm" data-do="fxPrHist" data-id="${x.student_id}">${t("History")}</button></td></tr>`).join("")}</tbody></table>` : `<p>${t("empty")}</p>`}</div>
      <div class="panel"><h2>${t("fx_other_invoices")}</h2><p class="hint">${many ? esc(t("Invoices made by hand in these months.")) : t("fx_other_invoices_hint")}</p>${(r.other_rows || []).length ? `<p>${t("Due")}: ${mvr(r.other_totals.due)} · ${t("fx_collected")}: ${mvr(r.other_totals.paid)} · ${t("fx_outstanding")}: ${mvr(r.other_totals.balance)}</p>
        <div class="scrollx"><table><thead><tr><th>${t("Student")}</th><th>${t("fx_revenue_type")}</th><th>${t("fx_description")}</th>${many ? `<th>${t("fx_month")}</th>` : ""}<th>${t("Due")}</th><th>${t("Status")}</th><th>${t("Paid")}</th><th>${t("fx_balance")}</th><th>${t("Payment dates")}</th><th></th></tr></thead><tbody>${r.other_rows.map(x => `<tr><td>${esc(x.student_name)} ${x.walk_in ? tag(t("fx_not_in_portal")) : `<span class="hint">${esc(x.student_code || "")}</span>`}</td><td>${esc(x.revenue_type_name)}</td><td>${esc(x.description)}${x.course_name ? `<br><span class="hint">${esc(x.course_name)} ${esc(x.batch_code || "")}</span>` : ""}</td>${many ? `<td>${ltr(x.month)}</td>` : ""}<td>${mvr(x.amount_due_mvr - x.waived_mvr)}</td><td>${fxPrTag(x)}</td><td>${mvr(x.paid_mvr)}</td><td>${mvr(x.balance_mvr)}</td><td>${x.payments.map(p => ltr(p.paid_on)).join(", ")}</td><td>${x.walk_in ? "" : `<button class="btn sm" data-do="fxPrHist" data-id="${x.student_id}">${t("History")}</button>`}</td></tr>`).join("")}</tbody></table></div>` : `<p>${t("empty")}</p>`}</div>`;
  },
  async report() {
    const m = (S.fxf || {}).rep || fxMonth();
    const r = await api("/fees/report?month=" + m), T_ = r.totals;
    const sc = r.status_counts || {}, bat = r.by_batch || [], tr = r.trend || [];
    // v0.8.48: batch by batch, with charts (blue = collected, orange = still to pay; the same colours as the PDF)
    const charts = `<div class="panel"><h2>${esc(t("By batch"))}</h2>${fxLegend()}${fxHBars(bat.map(b => [`${b.course_name} ${b.batch_code}`.trim(), b.collected, b.outstanding]))}
      <div class="scrollx mt1"><table><thead><tr><th>${t("Course")}</th><th>${t("Batch")}</th><th>${t("Teacher")}</th><th>${t("Students")}</th><th>${t("fx_invoiced")}</th><th>${t("fx_collected")}</th><th>${t("fx_outstanding")}</th><th>%</th><th>${t("Paid")}</th><th>${t("fx_st_overdue")}</th></tr></thead><tbody>${bat.map(b => `<tr><td>${esc(b.course_name)}</td><td>${esc(b.batch_code)}</td><td>${esc(b.teacher_name || "–")}</td><td>${b.students}</td><td>${mvr(b.invoiced)}</td><td>${mvr(b.collected)}</td><td>${mvr(b.outstanding)}</td><td><bdi dir="ltr">${b.rate}%</bdi></td><td>${b.paid}/${b.invoices}</td><td>${b.overdue ? tag(String(b.overdue), "bad") : "0"}</td></tr>`).join("") || `<tr><td colspan="10">${t("empty")}</td></tr>`}</tbody></table></div></div>
      <div class="panel"><h2>${esc(t("Last 6 months"))}</h2>${fxLegend()}${fxCols(tr.map(x => [x.month, x.collected, x.outstanding]))}</div>
      <div class="panel"><h2>${esc(t("Invoices this month"))}</h2><p>${tag(t("Paid") + " " + (sc.paid || 0), "ok")} ${tag(t("Partially Paid") + " " + (sc.partial || 0), "warn")} ${tag(t("Unpaid") + " " + (sc.unpaid || 0), "warn")} ${tag(t("fx_st_overdue") + " " + (sc.overdue || 0), "bad")}</p></div>`;
    mount(() => { const f = $("#fxr"); if (f) f.onsubmit = e => { e.preventDefault(); fxSet("rep", val("fxr_m") || fxMonth()); render(); }; });
    return `<div class="panel"><form id="fxr" class="row"><label>${t("fx_month")}<input id="fxr_m" type="month" value="${esc(m)}"></label><button class="btn">${t("fx_show")}</button><button type="button" class="btn alt" data-do="fxCsv">${t("fx_csv")}</button><button type="button" class="btn alt" data-do="fxXlsx">${t("Download Excel")}</button><button type="button" class="btn alt" data-do="fxPdf">${t("Download PDF")}</button></form></div>
      <div class="stats">${[[t("fx_invoiced"), T_.invoiced], [t("fx_collected"), T_.collected], [t("fx_outstanding"), T_.outstanding]].map(([k, v]) => `<div class="stat"><b>${mvr(v)}</b>${k}</div>`).join("")}<div class="stat"><b><bdi dir="ltr">${T_.rate || 0}%</bdi></b>${esc(t("Collection rate"))}</div><div class="stat"><b>${T_.overdue_count}</b>${t("fx_st_overdue")}</div></div>${charts}
      <div class="panel"><h2>${t("fx_by_course")}</h2>${r.by_course.map(c => `<div class="cl"><span>${esc(c.course_name)}</span><span>${mvr(c.collected)} / ${mvr(c.invoiced)}</span></div>`).join("") || `<p>${t("empty")}</p>`}</div>
      <div class="panel"><h2>${t("fx_by_type")}</h2>${(r.by_type || []).map(c => `<div class="cl"><span>${esc(c.revenue_type_name)}</span><span>${mvr(c.collected)} / ${mvr(c.invoiced)}</span></div>`).join("") || `<p>${t("empty")}</p>`}</div>
      <div class="panel"><h2>${t("fx_who_owes")}</h2>${r.owing.map(o => `<div class="cl"><div><b>${esc(o.student_name)}</b> ${o.overdue ? tag(t("fx_st_overdue"), "bad") : ""}${o.walk_in ? " " + tag(t("fx_not_in_portal")) : ""}<br><span class="hint">${ltr(o.number)} · ${o.course_name ? esc(o.course_name) + " " + esc(o.batch_code || "") : esc(o.description)} · ${esc(o.revenue_type_name || "")}</span></div>${mvr(o.balance)}</div>`).join("") || `<p>${t("fx_nobody_owes")}</p>`}</div>`;
  },
};
const FX_TABS = ["slips", "invoices", "manual", "record", "discounts", "overdue", "reminders", "report", "payrep"];

async function fxAdmin() {
  if (!S.fxCaughtUp) { S.fxCaughtUp = true; try { await api("/invoices/catch-up", "POST"); } catch (x) { /* not allowed or offline: the Fees screen still opens */ } }   // bills anyone enrolled since the last run
  const tab = S.fxt || "slips";
  const inner = await FX[tab]();
  return `<h1>${t("fees")}</h1>${tabs({id: "fees", items: FX_TABS.map(k => [k, t("fx_tab_" + k)]), current: tab, onSelect: fxSelect, label: t("fees")})}${inner}`;
}

views.fees = async () => {   // v0.8.77: rmLoad for the "Waiting for approval" tags; rmPanel on top
  if (S.user.role !== "admin") return fxStudent();
  await rmLoad();
  const [p, body] = await Promise.all([rmPanel(), fxAdmin()]);
  return p ? body.replace("</h1>", "</h1>" + p) : body;
};   // v0.8.77: rmLoad for the "Waiting for approval" tags
