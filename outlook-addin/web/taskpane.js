/* Ops Copilot – Outlook task pane (prototype).
 *
 * Inside Outlook: reads the open message (subject, body, internetMessageId, conversationId) with the
 * ReadItem permission, sends it to the Copilot API on the same origin, and inserts the approved reply into
 * Outlook's reply form. Nothing is ever sent automatically.
 * Outside Outlook (a normal browser): preview mode with synthetic sample emails.
 * All server text is added with textContent, never innerHTML: email content is untrusted.
 */
"use strict";

const state = { inOutlook: false, email: null, caseData: null, approvedText: null };
const $ = (id) => document.getElementById(id);

function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

async function api(path, body) {
  const res = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  let data = null;
  try { data = await res.json(); } catch (_) { /* empty body */ }
  if (!res.ok) throw new Error((data && data.detail && (typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail))) || `HTTP ${res.status}`);
  return data;
}

function showError(msg) { const e = $("error"); e.textContent = msg; e.classList.toggle("hidden", !msg); }
function busy(btn, on, label) { btn.disabled = on; if (label) btn.textContent = on ? "Working…" : label; }
function requester() { return document.querySelector('input[name="req"]:checked').value; }
function setRequester(code) { const r = document.querySelector(`input[name="req"][value="${code}"]`); if (r) r.checked = true; }

/* ------------------------------------------------------------------ start-up */
function boot() {
  let started = false;
  const preview = () => { if (!started) { started = true; startPreview(); } };
  if (window.Office && Office.onReady) {
    Office.onReady((info) => {
      if (started) return;
      started = true;
      if (info && info.host === Office.HostType.Outlook) startOutlook(); else startPreview();
    });
    setTimeout(preview, 4000);           // Office.js loaded but no host answered
  } else {
    preview();                           // Office.js unavailable (offline or blocked)
  }
  $("btn-analyse").addEventListener("click", analyse);
}

function startOutlook() {
  state.inOutlook = true;
  $("mode-tag").textContent = "Outlook";
  const item = Office.context.mailbox.item;
  item.body.getAsync(Office.CoercionType.Text, (res) => {
    const body = res.status === Office.AsyncResultStatus.Succeeded ? res.value : "";
    setEmail({
      from: item.from ? (item.from.displayName || item.from.emailAddress) : "",
      subject: item.subject || "",
      body: (body || "").slice(0, 20000),
      internet_message_id: item.internetMessageId || null,
      conversation_id: item.conversationId || null,
      item_id: item.itemId || null,
    });
  });
}

async function startPreview() {
  $("mode-tag").textContent = "Preview";
  $("preview-bar").classList.remove("hidden");
  try {
    const samples = await api("/api/samples");
    const sel = $("sample");
    sel.append(h("option", { value: "" }, "Choose a sample email…"));
    samples.forEach((s, i) => sel.append(h("option", { value: String(i) }, s.label)));
    sel.addEventListener("change", () => {
      const s = samples[Number(sel.value)];
      if (!s) return;
      setRequester(s.requester);
      setEmail({ from: "client@example.com (synthetic)", subject: s.subject, body: s.body,
                 internet_message_id: null, conversation_id: null, item_id: null });
    });
  } catch (e) { showError("Cannot reach the Copilot API: " + e.message); }
}

function setEmail(email) {
  state.email = email; state.caseData = null; state.approvedText = null;
  $("email-from").textContent = email.from || "–";
  $("email-subject").textContent = email.subject || "–";
  $("email-body").textContent = email.body || "(empty body)";
  $("btn-analyse").disabled = !email.body;
  ["case", "snapshot", "draft"].forEach((id) => { $(id).classList.add("hidden"); $(id).replaceChildren(); });
  showError("");
}

/* ------------------------------------------------------------------ analyse */
async function analyse() {
  const btn = $("btn-analyse");
  busy(btn, true, "Analyse email"); showError("");
  try {
    const e = state.email;
    const c = await api("/api/analyse", {
      body: e.body, subject: e.subject, requester: requester(),
      internet_message_id: e.internet_message_id, conversation_id: e.conversation_id, item_id: e.item_id,
    });
    state.caseData = c;
    renderCase(c); renderSnapshot(c); renderDraft(c);
  } catch (err) { showError(err.message); }
  finally { busy(btn, false, "Analyse email"); }
}

function renderCase(c) {
  const box = $("case");
  const flags = c.flags || [];
  const alerts = [];
  if (c.existing) alerts.push(h("div", { class: "notice info" }, `This email was analysed before: reopened case #${c.id}.`));
  if (c.thread_cases.length) alerts.push(h("div", { class: "notice info" }, `Same email thread as case #${c.thread_cases.join(", #")}.`));
  if (c.override) alerts.push(h("div", { class: "notice error" }, `Intent override – ${c.override}: handled by ${c.team}, whatever the topic.`));
  if (flags.includes("PROMPT_INJECTION")) alerts.push(h("div", { class: "notice error" }, "Possible prompt-injection attempt. AI drafting is disabled: handle manually."));
  if (flags.includes("AML_SENSITIVE")) alerts.push(h("div", { class: "notice warn" }, "AML-sensitive wording: routed to Compliance. Never confirm or hint at any review."));
  if (c.multi_request.length) alerts.push(h("div", { class: "notice warn" },
    `${c.multi_request.length} separate requests: the most restrictive boundary applies.`,
    h("ul", { class: "plain" }, c.multi_request.map((m) => h("li", {}, `${m.text} → ${m.l3} ${m.scenario} (${m.boundary})`)))));
  if (c.pii_masked.length) alerts.push(h("div", { class: "notice info" },
    `Personal data masked before any model call: ${c.pii_masked.join(", ")}`, h("div", { class: "masked" }, c.masked_message)));
  if (c.ticket) alerts.push(h("div", { class: "notice info" }, `IT incident ${c.ticket.number} · ${c.ticket.priority} · ${c.ticket.group}`));

  box.replaceChildren(h("div", { class: "card" },
    h("h2", {}, `Case #${c.id}`),
    h("p", { class: "path" }, `${c.path.l1} › ${c.path.l2}`),
    h("h3", {}, `${c.path.l3} ${c.path.scenario}`),
    h("div", { class: "badges" },
      h("span", { class: `badge b-${c.boundary}` }, c.boundary_label),
      h("span", { class: `badge b-${c.risk}` }, `Risk: ${c.risk}`),
      h("span", { class: "badge" }, `Intent: ${c.intent}`),
      c.risk_tier ? h("span", { class: "badge" }, `Tier ${c.risk_tier}`) : null),
    h("p", { class: "meta" }, `Owner: ${c.team} · confidence ${Math.round(c.confidence * 100)}% (${c.method})`),
    alerts.length ? h("div", { class: "stack" }, alerts) : null));
  box.classList.remove("hidden");
}

/* ------------------------------------------------------------------ snapshot + generate */
function renderSnapshot(c) {
  const box = $("snapshot");
  if ((c.flags || []).includes("PROMPT_INJECTION")) { box.classList.add("hidden"); return; }
  const parts = [];
  if (c.snapshot) {
    parts.push(h("h2", {}, "System facts"),
      h("p", { class: "meta" }, "The Copilot cannot see fund servicing systems. Copy the facts from the fund servicing platform; the draft may state case facts only from these fields."));
    if (c.snapshot.prefilled.length) parts.push(h("p", { class: "meta" }, `Pre-filled from the email: ${c.snapshot.prefilled.join(", ")}. Verify each one.`));
    for (const f of c.snapshot.fields) {
      const pre = c.snapshot.prefilled.includes(f.key);
      let input;
      if (f.options) {
        input = h("select", { id: `snap-${f.key}`, "data-key": f.key },
          h("option", { value: "" }, "Select status"), f.options.map((o) => h("option", { value: o, selected: o === f.value }, o)));
      } else {
        input = h("input", { id: `snap-${f.key}`, "data-key": f.key, placeholder: f.example, value: f.value || "" });
      }
      parts.push(h("label", { class: "field" + (pre ? " pre" : ""), for: `snap-${f.key}` }, f.label, input));
    }
    parts.push(h("label", { class: "check" }, h("input", { type: "checkbox", id: "identity" }), c.snapshot.identity_label));
    parts.push(h("button", { class: "link", onclick: fillDemo }, "Fill demo values (synthetic)"));
  } else {
    parts.push(h("h2", {}, c.ai_draft ? "Draft" : "Holding reply"),
      h("p", { class: "meta" }, c.ai_draft ? "Knowledge-only scenario: no case data needed." :
        "People handle this request. The Copilot drafts only a holding reply; it never says anything has been done."));
  }
  parts.push(h("div", { style: "height:8px" }),
    h("button", { class: "primary", id: "btn-generate", onclick: generate }, c.ai_draft ? "Generate draft" : "Generate holding reply"));
  box.replaceChildren(...parts);
  box.classList.remove("hidden");
}

async function fillDemo() {
  try {
    const vals = await api(`/api/cases/${state.caseData.id}/demo-snapshot`);
    for (const [k, v] of Object.entries(vals)) { const el = $(`snap-${k}`); if (el) el.value = v; }
  } catch (e) { showError(e.message); }
}

async function generate() {
  const btn = $("btn-generate"); const label = btn.textContent;
  busy(btn, true, label); showError("");
  const snapshot = {};
  document.querySelectorAll("[data-key]").forEach((el) => { snapshot[el.dataset.key] = el.value.trim(); });
  const idBox = $("identity");
  try {
    const c = await api(`/api/cases/${state.caseData.id}/draft`, { snapshot, identity_verified: idBox ? idBox.checked : null });
    state.caseData = c; renderDraft(c);
    $("draft").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (e) { showError(e.message); }
  finally { busy(btn, false, label); }
}

/* ------------------------------------------------------------------ draft, checks, approve, insert */
function findingsBlock(findings) {
  if (!findings.length) return h("div", { class: "notice ok" }, "Compliance check passed: no findings.");
  return h("div", { class: "stack" }, findings.map((f) => h("div", { class: `finding ${f.severity}` },
    h("strong", {}, `${f.severity} · ${f.rule}`), " ", f.message, f.suggestion ? h("div", {}, `Fix: ${f.suggestion}`) : null)));
}

function renderDraft(c) {
  const box = $("draft");
  if (!c.draft || !c.draft.text) { box.classList.add("hidden"); return; }
  const d = c.draft;
  const blocking = d.findings.some((f) => f.severity === "BLOCK");
  box.replaceChildren(...[
    h("h2", {}, "Draft for review"),
    h("div", { class: "badges" }, h("span", { class: "badge" }, `Mode: ${d.mode}`),
      d.latency_ms !== null ? h("span", { class: "badge" }, `${d.latency_ms} ms`) : null,
      c.requires_second_reviewer ? h("span", { class: "badge b-High" }, "Second reviewer required") : null),
    h("label", { class: "sr-only", for: "draft-text" }, "Draft text"),
    h("textarea", { id: "draft-text" }, d.text),
    d.sources.length ? h("ol", { class: "sources" }, d.sources.map((s) => h("li", {}, s.citation || s.id))) : null,
    h("div", { id: "findings", style: "margin-top:8px" }, findingsBlock(d.findings)),
    h("div", { class: "row", style: "margin-top:10px" },
      h("button", { id: "btn-check", onclick: recheck }, "Re-check"),
      h("button", { id: "btn-approve", class: "primary", style: "flex:2", disabled: blocking, onclick: approve }, "Approve and insert into reply")),
    h("div", { id: "approve-result", style: "margin-top:8px" })].filter(Boolean));
  box.classList.remove("hidden");
  $("draft-text").addEventListener("input", () => { $("btn-approve").disabled = false; });
}

async function recheck() {
  const btn = $("btn-check"); busy(btn, true, "Re-check");
  try {
    const r = await api(`/api/cases/${state.caseData.id}/check`, { text: $("draft-text").value });
    $("findings").replaceChildren(findingsBlock(r.findings));
    $("btn-approve").disabled = r.blocking;
  } catch (e) { showError(e.message); }
  finally { busy(btn, false, "Re-check"); }
}

async function approve() {
  const btn = $("btn-approve"); busy(btn, true, "Approve and insert into reply"); showError("");
  const out = $("approve-result");
  try {
    const r = await api(`/api/cases/${state.caseData.id}/approve`, { text: $("draft-text").value });
    if (r.approved) { await insertReply(r.client_text); return; }
    if (r.reason === "second_reviewer") {
      out.replaceChildren(h("div", { class: "notice warn" },
        "High risk: a second reviewer must approve this reply in the Review Queue before it can be used.",
        h("div", { style: "margin-top:6px" }, h("button", { onclick: checkApproval }, "Check approval"))));
    } else {
      out.replaceChildren(h("div", { class: "notice error" }, r.message));
    }
  } catch (e) { showError(e.message); }
  finally { busy(btn, false, "Approve and insert into reply"); }
}

async function checkApproval() {
  const c = await api(`/api/cases/${state.caseData.id}`).catch((e) => { showError(e.message); return null; });
  if (!c) return;
  const out = $("approve-result");
  if (c.status === "SENT" && c.final_text) {
    out.replaceChildren(h("div", { class: "notice ok" }, `Approved by ${c.reviewer}.`,
      h("div", { style: "margin-top:6px" }, h("button", { class: "primary", onclick: () => insertReply(c.final_text) }, "Insert approved reply"))));
  } else if (c.status === "REJECTED") {
    out.replaceChildren(h("div", { class: "notice error" }, "The reviewer rejected this draft. See the Review Queue for the reason."));
  } else {
    out.replaceChildren(h("div", { class: "notice warn" }, "Still waiting for the second reviewer.",
      h("div", { style: "margin-top:6px" }, h("button", { onclick: checkApproval }, "Check again"))));
  }
}

function toHtml(text) {
  const esc = text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  return `<div style="font-family:Calibri,Arial,sans-serif;font-size:11pt">${esc.replace(/\n/g, "<br>")}</div>`;
}

async function insertReply(text) {
  const out = $("approve-result");
  if (state.inOutlook) {
    Office.context.mailbox.item.displayReplyForm({ htmlBody: toHtml(text) });
    out.replaceChildren(h("div", { class: "notice ok" }, "Reply opened in Outlook. Read it once more, then press Send."));
  } else {
    out.replaceChildren(h("div", { class: "notice ok" }, "Preview mode: in Outlook this text opens in a reply window."),
      h("div", { class: "reply-preview", style: "margin-top:6px" }, text));
  }
  api(`/api/cases/${state.caseData.id}/inserted`, {}).catch(() => {});
}

boot();
