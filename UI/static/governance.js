/* Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype */
/* Governance tab: role queues with every human-in-the-loop action, review cases, tickets, advocate desktop, activity. */
"use strict";
var REASONS = ["wrong_fact", "out_of_date", "missing_spanish", "wording_not_approved", "wrong_audience", "wrong_plan", "duplicate", "not_needed", "other"];
var ROLE_HELP = {
  knowledge_reviewer: "First approval for every unit (maker-checker), near-duplicates from the dedupe agent, and feedback from the channels.",
  legal: "Verbatim and legal content after the reviewer approves (sign with re-authentication), and Spanish verbatim only Legal may supply.",
  clinical: "Clinical content after the reviewer approves (sign with re-authentication).",
  author: "Units the classifier wasn't sure about, and correction tickets to apply at the source.",
  content_owner: "Conflicts with the source of record, readiness failures (re-certify dates), retirements, knowledge gaps and tickets.",
  privacy_reviewer: "Documents the PHI agent held because it wasn't sure. Uncertain values are shown on screen only.",
  translation_reviewer: "English/Spanish pairs whose numbers don't match.",
  security_reviewer: "Documents quarantined at ingest because they contain instructions aimed at an AI.",
  knowledge_ops: "Escalated cases and blocked index releases.",
  advocate: "Questions the Answer Engine couldn't answer (\"I don't know\") handed to a person."
};
var KIND = { governance_gate: ["Review", "b-brand"], agent_hold: ["Pipeline hold", "b-warn"], task: ["Task", "b-vio"], quarantine: ["Quarantine", "b-bad"],
  feedback: ["Channel feedback", "b-info"], ticket: ["Ticket", "b-pink"], handoff: ["Hand-off", "b-warn"], info: ["Escalated", "b-bad"] };
var Q = { role: null, items: [], sel: null, tax: null };

function rolesOf(u) { return (u.roles || []).filter(function (r) { return r !== "admin"; }); }
function taxonomy() { return Q.tax ? Promise.resolve(Q.tax) : api("/api/taxonomy").then(function (t) { Q.tax = t; return t; }); }

// ---------------------------------------------------------------- my queue
LOADERS["governance/queue"] = function () {
  var el = $("#sub-queue");
  var roles = rolesOf(ME);
  if (roles.indexOf(Q.role) < 0) Q.role = roles[0] || null;
  if (!Q.role) {
    el.innerHTML = '<div class="card"><div class="empty"><div class="big">🗂️</div><b>' + esc(ME.name) + ' has no review queue.</b><p>Pick someone to work as:</p><div class="chips" style="justify-content:center">' +
      ["knowledge_reviewer", "legal", "clinical", "author", "content_owner", "privacy_reviewer", "advocate"].map(function (r) { var u = firstWith(r); return u ? '<button class="chip" data-become="' + u.user_id + '">' + esc(u.name) + " · " + esc(ROLE_LABEL[r]) + "</button>" : ""; }).join("") + "</div></div></div>";
    return;
  }
  el.innerHTML = '<div class="rolebar" id="rolebar"></div><div class="split"><div><div class="row" style="margin-bottom:8px"><span class="small muted" id="role-help"></span></div>' +
    '<div class="row" style="margin-bottom:8px"><label class="check small"><input type="checkbox" id="mine-only"> Assigned to me</label><button class="btn sm right" id="q-refresh">↻ Refresh</button><button class="btn sm" id="bulk" hidden>Approve all assigned to me</button></div>' +
    '<div class="qlist" id="qlist"></div></div><div class="card detail" id="qdetail"><div class="empty"><div class="big">👈</div>Pick an item to see its evidence and act on it.</div></div></div>';
  $("#q-refresh").onclick = loadQueue; $("#mine-only").onchange = drawQueue;
  $("#bulk").onclick = bulkApprove;
  return loadQueue();
};
function loadQueue() {
  return refreshChips().then(function () {
    var roles = rolesOf(ME), c = window.COUNTS || {};
    $("#rolebar").innerHTML = roles.map(function (r) { return '<button class="rolechip' + (r === Q.role ? " active" : "") + '" data-role="' + r + '">' + esc(ROLE_LABEL[r] || r) + '<span class="n">' + nz(c[r], 0) + "</span></button>"; }).join("");
    $$(".rolechip").forEach(function (b) { b.onclick = function () { Q.role = b.dataset.role; Q.sel = null; loadQueue(); }; });
    $("#role-help").textContent = ROLE_HELP[Q.role] || "";
    $("#count-queue").textContent = sum(roles.reduce(function (o, r) { o[r] = c[r]; return o; }, {})) || "";
    return api("/api/queue?role=" + Q.role + "&user=" + ME.user_id);
  }).then(function (items) { Q.items = items; drawQueue(); });
}
function drawQueue() {
  var items = Q.items.filter(function (i) { return !$("#mine-only").checked || i.mine; });
  $("#bulk").hidden = !(Q.role === "knowledge_reviewer" && Q.items.some(function (i) { return i.kind === "governance_gate" && i.mine; }));
  $("#qlist").innerHTML = items.length ? items.map(function (it) {
    var k = KIND[it.kind] || [it.kind, ""];
    return '<div class="qitem' + (Q.sel === it.id ? " sel" : "") + '" data-id="' + esc(it.id) + '"><div class="t1">' + esc(it.title) + '</div><div class="t2"><span class="badge ' + k[1] + '">' + k[0] + "</span>" +
      '<span>' + esc(it.reason) + "</span>" + (it.priority === "high" ? '<span class="badge b-bad">high</span>' : "") + (it.mine ? '<span class="badge b-ok">assigned to you</span>' : (it.assignee ? '<span class="tiny">→ ' + esc(userName(it.assignee)) + "</span>" : "")) +
      (it.due ? '<span class="tiny">due ' + esc(it.due) + "</span>" : "") + "</div></div>";
  }).join("") : '<div class="card"><div class="empty"><div class="big">🎉</div>Nothing waiting for ' + esc(ROLE_LABEL[Q.role]) + ".</div></div>";
  $$(".qitem").forEach(function (d) { d.onclick = function () { Q.sel = d.dataset.id; $$(".qitem").forEach(function (x) { x.classList.toggle("sel", x === d); }); openItem(Q.items.filter(function (i) { return i.id === Q.sel; })[0]); }; });
  if (Q.sel) { var it = Q.items.filter(function (i) { return i.id === Q.sel; })[0]; if (it) openItem(it); else $("#qdetail").innerHTML = '<div class="empty"><div class="big">✔</div>Done. Pick the next item.</div>'; }
}
function bulkApprove() {
  var mine = Q.items.filter(function (i) { return i.kind === "governance_gate" && i.mine; });
  if (!confirm("Approve all " + mine.length + " review(s) assigned to you?")) return;
  busy("Approving " + mine.length + "…", function () {
    return mine.reduce(function (p, it) { return p.then(function () { return api("/api/act", { item_id: it.id, decision: "approve", gate: it.gate }).catch(function () { }); }); }, Promise.resolve());
  }).then(function () { toast(mine.length + " approved and promoted to serving", "good"); loadQueue(); });
}

// ---------------------------------------------------------------- item detail
function openItem(it) {
  var d = $("#qdetail"); var k = KIND[it.kind] || [it.kind, ""];
  d.innerHTML = '<div class="dhead"><div class="grow"><div class="row" style="margin-bottom:6px"><span class="badge ' + k[1] + '">' + k[0] + '</span><span class="badge b-line">' + esc(it.source) + "</span>" +
    (it.priority === "high" ? '<span class="badge b-bad">high priority</span>' : "") + (it.due ? '<span class="tiny muted">due ' + esc(it.due) + "</span>" : "") + "</div><h2>" + esc(it.title) + '</h2><div class="small muted">' + esc(it.subject) + "</div></div></div>" +
    '<div id="dbody"><div class="row"><div class="spin dark"></div><span class="muted">Loading…</span></div></div><div id="dresult"></div><div class="actionbar" id="dactions"></div><div id="dpanel"></div>';
  drawActions(it);
  var load = it.kind === "governance_gate" || it.kind === "info" ? caseBody(it.id, it) : holdBody(it);
  Promise.resolve(load).catch(function (e) { $("#dbody").innerHTML = '<div class="note warn">' + esc(e.message) + "</div>"; });
}
function tabbed(tabs) {
  var keys = Object.keys(tabs);
  var html = '<div class="dtabs">' + keys.map(function (k, i) { return '<button class="dtab' + (i ? "" : " active") + '" data-dt="' + i + '">' + esc(k) + "</button>"; }).join("") + "</div>" +
    keys.map(function (k, i) { return '<div class="dpane" data-dp="' + i + '"' + (i ? " hidden" : "") + ">" + tabs[k] + "</div>"; }).join("");
  setTimeout(function () {
    $$(".dtab").forEach(function (b) { b.onclick = function () { $$(".dtab").forEach(function (x) { x.classList.toggle("active", x === b); }); $$(".dpane").forEach(function (p) { p.hidden = p.dataset.dp !== b.dataset.dt; }); }; });
  });
  return html;
}
function gatesHTML(c) {
  return '<div class="gates">' + c.gates.map(function (g) {
    return '<div class="gate ' + g.status + '"><span class="g">' + (g.status === "approved" ? "✓" : g.status === "pending" ? "…" : g.status === "waiting" ? "·" : "✕") + "</span><div><b>" + esc(ROLE_LABEL[g.gate] || g.gate) + '</b><div class="tiny muted">' +
      esc(human(g.status)) + (g.decided_by ? " · " + esc(userName(g.decided_by)) : g.assignee ? " · " + esc(userName(g.assignee)) : "") + (g.signature ? " · signed" : "") + "</div></div></div>";
  }).join('<span class="muted">→</span>') + "</div>";
}
function checksHTML(r) {
  var ch = (r && r.checks) || {};
  return '<div class="evidence">' + Object.keys(ch).map(function (k) {
    var v = ch[k], ok = v === true || (v && (v.ok === true || v.pass === true));
    return '<div class="ev"><span class="ic">' + (ok ? "✅" : "⚠️") + '</span><div class="grow"><b>' + esc(human(k)) + "</b>" + (v && typeof v === "object" && v.detail ? '<div class="small muted">' + esc(v.detail) + "</div>" : "") + "</div></div>";
  }).join("") + "</div>";
}
function caseBody(caseId, it) {
  return Promise.all([api("/api/case/" + caseId), api("/api/notes?item=" + encodeURIComponent(caseId))]).then(function (r) {
    var c = r[0], notes = r[1], p = c.package, t = p.tags || {}, ev = p.evidence || {}, rd = ev.readiness || {};
    var content = '<div class="note" style="margin-bottom:10px">' + esc(p.summary.text) + ' <span class="tiny">(' + esc(p.summary.label) + ")</span></div>" +
      '<div class="row small muted" style="margin-bottom:6px">' + esc(p.source.system) + " · " + esc(p.source.title) + " · owner " + esc(p.source.owner) + " · modified " + esc(p.source.modified) + "</div>" +
      '<div class="source-box">' + md(p.unit.text) + "</div>" +
      (p.diff && p.diff.length ? '<h4 style="margin:12px 0 6px">Change from the approved version</h4>' + p.diff.slice(2).map(function (l) { return '<div class="diffline ' + (l[0] === "+" ? "add" : l[0] === "-" ? "del" : "") + '">' + esc(l) + "</div>"; }).join("") : "") +
      (p.change && (p.change.added || p.change.removed) && (p.change.added.length || p.change.removed.length) ? '<div class="small" style="margin-top:8px">Numbers removed: <b>' + esc(p.change.removed.join(", ") || "–") + "</b> · added: <b>" + esc(p.change.added.join(", ") || "–") + "</b></div>" : "");
    var tags = '<div class="kv"><div>Type</div><div>' + esc(human(t.type)) + "</div><div>Intent</div><div><code>" + esc(t.intent) + "</code></div><div>Knowledge base</div><div>" + esc(t.kb) + "</div>" +
      "<div>Domain</div><div>" + esc(t.domain) + "</div><div>Audience</div><div>" + esc(t.audience) + "</div><div>Plans</div><div>" + esc((t.plans || []).join(", ")) + (t.plans_assumed ? ' <span class="badge b-warn">assumed</span>' : "") + "</div>" +
      "<div>States</div><div>" + esc((t.states || []).join(", ")) + "</div><div>Plan year</div><div>" + esc(t.plan_year || "–") + "</div>" +
      "<div>Confidence</div><div>" + esc(t.confidence) + (t.method ? ' <span class="tiny muted">lexicon ' + esc(t.method.lexicon) + " (" + esc(t.method.lexicon_score) + ") · kNN " + esc(t.method.knn) + " (" + esc(t.method.knn_score) + ")</span>" : "") + "</div>" +
      (t.corrected_by ? "<div>Corrected by</div><div>" + esc(userName(t.corrected_by)) + ' <span class="badge b-brand">person</span></div>' : "") + "</div>";
    var evidence = "<h4 style=\"margin-bottom:6px\">Readiness checks</h4>" + checksHTML(rd) +
      '<div class="kv" style="margin-top:10px"><div>Freshness</div><div>' + esc(rd.freshness) + " · review by " + esc(rd.review_by || "–") + "</div><div>Effective</div><div>" + esc(rd.effective || "now") + "</div>" +
      "<div>Duplicates</div><div>" + esc(ev.dedupe_status) + " · provenance " + esc((ev.provenance || []).join(", ")) + "</div>" +
      "<div>Spanish</div><div>" + (ev.parity ? (ev.parity.has_es ? "has Spanish" : "English only") + (ev.parity.verbatim ? " · verbatim" : "") : "–") + "</div>" +
      "<div>Retrieval</div><div>ranks #" + esc((p.retrieval_preview || {}).rank_of_this_unit) + ' for its own heading</div><div>Where used</div><div>' + esc(((p.where_used || {}).same_intent_units || []).length) + " unit(s) with the same intent · must-read: " + esc(((p.where_used || {}).must_read_disclaimers || []).join(", ") || "none") + "</div></div>";
    var hist = gatesHTML(c) + '<div class="timeline" style="margin-top:12px">' + (c.history.length ? c.history.map(function (h) {
      return '<div class="tl"><span class="muted">' + esc(h.ts) + "</span><span><b>" + esc(human(h.decision)) + "</b></span><span>" + esc(userName(h.user_id)) + " · " + esc(ROLE_LABEL[h.gate] || h.gate) + (h.reason_code ? " · " + esc(human(h.reason_code)) : "") + (h.signed ? " · ✍ signed" : "") + (h.comment ? '<div class="small muted">“' + esc(h.comment) + "”</div>" : "") + "</span></div>";
    }).join("") : '<div class="muted small">No decisions yet.</div>') + "</div>";
    var disc = notes.length ? notes.map(function (n) { return '<div class="tl"><span class="muted">' + esc(n.ts) + "</span><span><b>" + esc(n.name) + "</b></span><span>" + esc(n.text) + "</span></div>"; }).join("") : '<div class="muted small">No comments yet. Use “Comment” to leave one for the author and the next reviewer.</div>';
    $("#dbody").innerHTML = '<div class="row" style="margin-bottom:4px">' + gatesHTML(c) + "</div>" + tabbed({ "Content": content, "Tags": tags, "Evidence": evidence, "Gates & history": hist, ["Discussion (" + notes.length + ")"]: '<div class="timeline">' + disc + "</div>" });
    if (it) it._case = c;
  });
}
function holdBody(it) {
  var rows = '<div class="kv"><div>Why it\'s here</div><div>' + esc(it.reason) + "</div>" + (it.detail ? "<div>Detail</div><div>" + esc(it.detail) + "</div>" : "") +
    (it.since ? "<div>Since</div><div>" + esc(it.since) + "</div>" : "") + "<div>From</div><div>" + esc(it.source) + " agent</div></div>";
  var parts = [];
  if (it.kind === "ticket") {
    var tk = it.ticket || {};
    rows = '<div class="kv"><div>Ticket</div><div>' + esc(tk.ticket_id) + "</div><div>Requested change</div><div>" + esc(tk.requested_change || "–") + "</div><div>Requested by</div><div>" + esc(userName(tk.requested_by)) +
      "</div><div>Reason</div><div>" + esc(human(tk.reason_code)) + "</div><div>Opened</div><div>" + esc(tk.opened) + "</div></div>" + (it.suggested ? '<h4 style="margin:12px 0 6px">Suggested text</h4><div class="source-box">' + md(htmlToText(it.suggested)) + "</div>" : "");
  }
  if (it.kind === "handoff") {
    rows = '<div class="answercard idk"><div class="hd2">Member asked (personal details removed)</div><div style="font-size:15px">“' + esc(it.title) + '”</div><div class="small muted" style="margin-top:6px">Channel ' + esc(it.source) + " · " + esc(it.detail) + "</div>" +
      (it.related && it.related.length ? '<div class="related"><span class="tiny muted">Closest approved topics:</span>' + it.related.map(function (r) { return '<span class="badge b-line">' + esc(r.heading) + "</span>"; }).join("") + "</div>" : "") +
      '</div><p class="small" style="margin-top:10px">Answer the member using the <a href="#" data-go="governance/advocate">Advocate desktop</a>, then close the hand-off. If approved content is missing, report a knowledge gap: the content owner gets a ticket.</p>';
  }
  $("#dbody").innerHTML = rows + '<div id="dextra"></div>';
  if (it.review) parts.push(api("/api/phi_review").then(function (r) { $("#dextra").insertAdjacentHTML("beforeend", '<h4 style="margin:12px 0 6px">Values the scanner was unsure about (shown on screen only, never stored)</h4><pre class="json">' + esc(r.text) + "</pre>"); }));
  if (it.subject && it.subject.indexOf("#") > 0 && it.kind !== "handoff") parts.push(api("/api/unit?id=" + encodeURIComponent(it.subject)).then(function (u) { if (u.text) $("#dextra").insertAdjacentHTML("beforeend", '<h4 style="margin:12px 0 6px">The unit · ' + esc(u.heading) + '</h4><div class="source-box">' + md(u.text) + "</div>"); }).catch(function () { }));
  else if (it.editable && it.item_key) parts.push(api("/api/source?item_key=" + encodeURIComponent(it.item_key)).then(function (s) { $("#dextra").insertAdjacentHTML("beforeend", '<h4 style="margin:12px 0 6px">Source · ' + esc(s.title) + " (v" + esc(s.version) + ')</h4><div class="source-box">' + md(htmlToText(s.text)) + "</div>"); }).catch(function () { }));
  return Promise.all(parts);
}

// ---------------------------------------------------------------- actions
function drawActions(it) {
  var acts = it.actions || [];
  $("#dactions").innerHTML = acts.length ? acts.map(function (a, i) {
    return '<button class="btn ' + (a.primary || a.decision === "approve" ? "primary" : a.decision === "reject" ? "danger" : "") + '" data-a="' + i + '">' + esc(a.label) + "</button>";
  }).join("") : '<span class="small muted">For information: nothing to decide here.</span>';
  $$("#dactions [data-a]").forEach(function (b) { b.onclick = function () { actionPanel(it, acts[+b.dataset.a]); }; });
}
function reasonSelect(def) { return '<label class="field">Reason code<select id="f-reason">' + REASONS.map(function (r) { return '<option value="' + r + '"' + (r === def ? " selected" : "") + ">" + human(r) + "</option>"; }).join("") + "</select></label>"; }
function actionPanel(it, a) {
  var p = $("#dpanel"), d = a.decision, html = "", needs = a.needs || [];
  var sign = a.reauth;
  if (d === "approve") {
    html = sign ? '<h4>Sign as ' + esc(ROLE_LABEL[it.gate]) + '</h4><label class="check"><input type="checkbox" id="f-reauth"> I confirm my identity to sign (simulated re-authentication: in production this is a fresh sign-in)</label>'
      : "<h4>Approve</h4><p class=\"small muted\">The governance agent checks gate order and maker-checker, then the unit is promoted to serving (if every gate is done and its date has come).</p>";
  } else if (d === "request_changes" || d === "reject") {
    html = "<h4>" + esc(a.label) + "</h4>" + '<div class="form">' + reasonSelect(d === "reject" ? "not_needed" : "wrong_fact") + '<label class="field">What should change<textarea id="f-comment" placeholder="Be specific. No member details: the input guard refuses PHI."></textarea></label></div>';
  } else if (d === "edit" || d === "edit_source") {
    return editPanel(it, a);
  } else if (d === "merge") {
    html = '<h4>Merge into another unit</h4><p class="small muted">Closes this case as a duplicate and asks the author to fold any facts only this unit has into the one you pick.</p><div class="form"><label class="field">Merge into<select id="f-target"><option>Loading…</option></select></label><label class="field">Note (optional)<textarea id="f-comment"></textarea></label></div>';
    api("/api/similar?unit_id=" + encodeURIComponent(it.subject)).then(function (rows) {
      $("#f-target").innerHTML = rows.map(function (r) { return '<option value="' + esc(r.unit_id) + '">' + esc(r.heading) + " — " + esc(r.title) + " [" + esc(r.status) + ", " + esc(r.intent) + "]</option>"; }).join("") || "<option value=''>No similar units</option>";
    });
  } else if (d === "add_verbatim") {
    var isClin = ME.roles.indexOf("clinical") >= 0 && ME.roles.indexOf("legal") < 0;
    html = '<h4>Add verbatim text</h4><p class="small muted">Verbatim is read word for word on every channel. Only Legal (or Clinical, for clinical wording) supplies it; AI never writes or translates it. It goes to the author as a ticket to add at the source.</p>' +
      '<div class="form"><div class="two"><label class="field">Language<select id="f-lang"><option value="en"' + (a.lang === "es" ? "" : " selected") + '>English</option><option value="es"' + (a.lang === "es" ? " selected" : "") + '>Spanish</option></select></label>' +
      '<label class="field">Owner<select id="f-label"><option' + (isClin ? "" : " selected") + '>Legal</option><option' + (isClin ? " selected" : "") + ">Clinical</option></select></label></div>" +
      '<label class="field">Exact wording<textarea id="f-text" placeholder="The words the member must hear or read"></textarea></label></div>';
  } else if (d === "retag") {
    var t = it.tags || (it._case && it._case.package.tags) || {};
    html = '<h4>Correct tags</h4><p class="small muted">The classify agent records your correction and re-tags the unit; the case refreshes with the corrected tags. Audience can only narrow from what the source allows.</p><div class="form"><div class="two"><label class="field">Intent<select id="f-intent"><option>Loading…</option></select></label>' +
      '<label class="field">Audience<select id="f-aud">' + ["member", "advocate", "internal"].map(function (x) { return "<option" + (x === t.audience ? " selected" : "") + ">" + x + "</option>"; }).join("") + "</select></label></div>" +
      '<label class="field">Why (optional)<textarea id="f-comment" style="min-height:60px"></textarea></label></div>';
    taxonomy().then(function (tx) { $("#f-intent").innerHTML = tx.intents.map(function (i) { return '<option value="' + i.id + '"' + (i.id === t.intent ? " selected" : "") + ">" + i.id + " · " + esc(i.topic || "") + (i.subtopic ? " / " + esc(i.subtopic) : "") + "</option>"; }).join(""); });
  } else if (needs.indexOf("comment") >= 0) {
    html = "<h4>" + esc(a.label) + '</h4><div class="form">' + (d === "ticket" ? reasonSelect("wrong_fact") : "") + '<label class="field">' + (d === "comment" ? "Comment" : "Details") + '<textarea id="f-comment" placeholder="No member details: the input guard refuses PHI."></textarea></label></div>';
  } else {
    html = "<h4>" + esc(a.label) + '</h4><p class="small muted">' + esc(confirmText(d)) + "</p>";
  }
  p.innerHTML = '<div class="actpanel">' + html + '<div class="row" style="margin-top:10px"><button class="btn primary" id="f-go">' + esc(a.label) + '</button><button class="btn ghost" id="f-cancel">Cancel</button></div></div>';
  $("#f-cancel").onclick = function () { p.innerHTML = ""; };
  $("#f-go").onclick = function () {
    var body = { item_id: it.id, decision: d };
    if (it.gate) body.gate = it.gate;
    if ($("#f-reauth")) { if (!$("#f-reauth").checked) return toast("Confirm your identity to sign", "bad"); body.reauth = true; }
    if ($("#f-reason")) body.reason_code = $("#f-reason").value;
    if ($("#f-comment")) body.comment = $("#f-comment").value.trim();
    if ($("#f-target")) body.target = $("#f-target").value;
    if ($("#f-text")) { body.text = $("#f-text").value.trim(); body.lang = $("#f-lang").value; body.label = $("#f-label").value; }
    if ($("#f-intent")) { body.intent = $("#f-intent").value; body.audience = $("#f-aud").value; }
    if ((d === "request_changes" || d === "comment" || d === "knowledge_gap") && !body.comment) return toast("Write what should change", "bad");
    doAct(it, body);
  };
}
function confirmText(d) {
  return { escalate: "Adds Knowledge Ops to the case. The gate stays pending.", keep: "Both units stay; the pipeline carries them on.", merge: "The dedupe agent merges them.",
    drop: "This unit is dropped from the pipeline.", accept: "Accept the classifier's suggested tags.", recertify: "Re-certify the review date as the content owner.",
    mask: "Mask the uncertain values as PHI.", not_phi: "These values are not PHI.", accept_recall: "Accept the lower recall and release the index.",
    dismiss: "Mark this as reviewed.", ticket_done: "Close this ticket.", resolve_handoff: "You answered the member: close the hand-off." }[d] || "";
}
function doAct(it, body) {
  var needsPipeline = ["edit", "edit_source", "retag", "keep", "merge", "drop", "accept", "recertify", "mask", "not_phi", "accept_recall"].indexOf(body.decision) >= 0 || it.kind === "governance_gate";
  busy(needsPipeline ? "Working… the owning agent records it and the pipeline carries it on" : "Saving…", function () { return api("/api/act", body); }).then(function (r) {
    var res = r.result && typeof r.result === "object" ? r.result : null;
    toast(r.note || (res ? "Governance: " + res.status + (r.case_status ? " · case " + human(r.case_status) : "") : "Done"), "good");
    var out = [r.note, res ? "governance: " + res.status : null, r.case_status ? "case: " + r.case_status : null, r.promote, r.pipeline, typeof r.result === "string" ? r.result : null].filter(Boolean).join("\n");
    $("#dresult").innerHTML = out ? '<div style="margin-top:12px">' + termHTML("result", "act-out") + "</div>" : "";
    if (out) termWrite($("#act-out"), out.split("\n"));
    if (r.gates) nextHint(r.gates);
    $("#dpanel").innerHTML = "";
    setTimeout(loadQueue, 300);
  }).catch(function (e) {
    var res = e.data && e.data.result;
    toast((res && res.status === "refused" ? "Governance refused: " : "") + e.message, "bad");
  });
}
function nextHint(gates) {
  var next = gates.filter(function (g) { return g.status === "pending"; })[0];
  if (!next) return;
  var u = firstWith(next.gate); if (!u || ME.roles.indexOf(next.gate) >= 0) return;
  $("#dresult").insertAdjacentHTML("beforeend", '<div class="note" style="margin-top:10px">Next gate: <b>' + esc(ROLE_LABEL[next.gate]) + '</b>. <a href="#" data-become="' + u.user_id + '">Act as ' + esc(u.name) + "</a> to sign it.</div>");
}
function editPanel(it, a) {
  var p = $("#dpanel");
  var key = it.item_key || (it.ticket && it.ticket.item_key);
  p.innerHTML = '<div class="actpanel"><div class="row"><div class="spin dark"></div> Loading the source…</div></div>';
  var editable = it.editable !== false && key && /^(ServiceNow|Confluence):/.test(key);
  var load = editable ? api("/api/source?item_key=" + encodeURIComponent(key)) : api("/api/unit?id=" + encodeURIComponent(it.subject)).then(function (u) { return { text: u.text || "", title: key, version: "–", system: "SharePoint", format: "text" }; });
  load.then(function (s) {
    var text = s.text + (it.suggested ? "\n" + it.suggested : "");
    p.innerHTML = '<div class="actpanel"><h4>' + (editable ? "Edit at the source · " + esc(s.system) + " (simulated)" : "Suggest an edit (SharePoint files are edited in SharePoint)") + "</h4>" +
      '<p class="small muted">' + (editable ? "This writes the local Data Sources copy and bumps the version (" + esc(s.format) + ", v" + esc(s.version) + "). The pipeline picks it up and the new version is a new review case; because you edited it, someone else must approve it." : "Your text goes to the author as a ticket.") + "</p>" +
      (it.suggested ? '<div class="note" style="margin-bottom:8px">The ticket\'s suggested text is already added at the end.</div>' : "") +
      '<textarea class="code" id="f-src">' + esc(text) + '</textarea><div class="row" style="margin-top:10px"><button class="btn primary" id="f-save">' + (editable ? "Save new version" : "Send suggestion") + '</button><button class="btn ghost" id="f-cancel">Cancel</button><span class="tiny muted right">The input guard refuses PHI.</span></div></div>';
    $("#f-cancel").onclick = function () { p.innerHTML = ""; };
    $("#f-save").onclick = function () { doAct(it, { item_id: it.id, decision: a.decision, text: $("#f-src").value }); };
  }).catch(function (e) { p.innerHTML = '<div class="note warn">' + esc(e.message) + "</div>"; });
}

// ---------------------------------------------------------------- review cases
var CASES = { filter: "open" };
LOADERS["governance/cases"] = function () {
  var el = $("#sub-cases");
  return api("/api/cases").then(function (cases) {
    var by = {}; cases.forEach(function (c) { by[c.status] = (by[c.status] || 0) + 1; });
    var list = cases.filter(function (c) { return CASES.filter === "all" || c.status === CASES.filter; });
    el.innerHTML = '<div class="card"><div class="row" style="margin-bottom:12px">' + ["open", "changes_requested", "approved", "scheduled", "published", "rejected", "superseded", "all"].map(function (s) {
      return '<button class="rolechip' + (CASES.filter === s ? " active" : "") + '" data-f="' + s + '">' + human(s) + '<span class="n">' + (s === "all" ? cases.length : by[s] || 0) + "</span></button>"; }).join("") + "</div>" +
      '<div class="tablewrap"><table class="t"><tr><th>Case</th><th>Document › unit</th><th>Gates</th><th>Status</th><th>Publish</th></tr>' + list.map(function (c) {
        return '<tr class="click" data-case="' + c.case_id + '"><td class="mono">' + c.case_id + "</td><td><b>" + esc(c.title) + '</b><div class="small muted">' + esc(c.heading) + "</div></td><td>" +
          c.gates.map(function (g) { return '<span class="badge ' + (g.status === "approved" ? "b-ok" : g.status === "pending" ? "b-warn" : g.status === "waiting" ? "" : "b-bad") + '" title="' + esc(g.status) + '">' + esc(ROLE_LABEL[g.gate] || g.gate) + "</span>"; }).join(" ") +
          '</td><td><span class="badge ' + statusClass(c.status) + '">' + human(c.status) + "</span></td><td>" + esc(c.publish_on || "–") + "</td></tr>";
      }).join("") + "</table></div></div>";
    $$("[data-f]", el).forEach(function (b) { b.onclick = function () { CASES.filter = b.dataset.f; LOADERS["governance/cases"](); }; });
    $$("[data-case]", el).forEach(function (r) { r.onclick = function () { caseModal(r.dataset.case); }; });
  });
};
function statusClass(s) { return { open: "b-warn", escalated: "b-bad", changes_requested: "b-pink", approved: "b-ok", published: "b-ok", scheduled: "b-info", rejected: "b-bad", superseded: "", retired: "", retire_approved: "b-vio" }[s] || ""; }
function caseModal(id) {
  modal('<div id="qdetail"><div class="dhead"><h2 id="m-title">' + esc(id) + '</h2></div><div id="dbody"></div><div id="dresult"></div><div id="dactions"></div><div id="dpanel"></div></div>');
  caseBody(id).then(function () { api("/api/case/" + id).then(function (c) { $("#m-title").innerHTML = esc(c.title) + ' › ' + esc(c.heading) + ' <span class="badge ' + statusClass(c.status) + '">' + human(c.status) + "</span>"; }); })
    .catch(function (e) { $("#dbody").textContent = e.message; });
}

// ---------------------------------------------------------------- tickets
var TK = { filter: "open" };
LOADERS["governance/tickets"] = function () {
  var el = $("#sub-tickets");
  return api("/api/tickets").then(function (ts) {
    var by = {}; ts.forEach(function (t) { by[t.status] = (by[t.status] || 0) + 1; });
    $("#count-tickets").textContent = by.open || "";
    var list = ts.filter(function (t) { return TK.filter === "all" || t.status === TK.filter; }).reverse();
    el.innerHTML = '<div class="card"><div class="row" style="margin-bottom:12px">' + ["open", "applied", "done", "all"].map(function (s) {
      return '<button class="rolechip' + (TK.filter === s ? " active" : "") + '" data-f="' + s + '">' + human(s) + '<span class="n">' + (s === "all" ? ts.length : by[s] || 0) + "</span></button>"; }).join("") +
      '<span class="small muted right">Tickets are how changes reach the source: governance and the UI never edit content themselves.</span></div>' +
      (list.length ? '<div class="tablewrap"><table class="t"><tr><th>Ticket</th><th>Item</th><th>Requested change</th><th>Reason</th><th>From</th><th>For</th><th>Status</th><th>Opened</th></tr>' + list.map(function (t) {
        return '<tr class="click" data-t="' + t.ticket_id + '"><td class="mono">' + t.ticket_id + "</td><td><b>" + esc(t.item_key) + "</b>" + (t.unit_id ? '<div class="tiny muted">' + esc(t.unit_id) + "</div>" : "") + '</td><td class="small">' + esc(t.requested_change || "–") + (t.suggested_text ? ' <span class="badge b-pink">text supplied</span>' : "") +
          "</td><td>" + esc(human(t.reason_code)) + "</td><td>" + esc(userName(t.requested_by) || t.assignee || "governance") + "</td><td>" + esc(ROLE_LABEL[t.for_role] || "author / owner") + '</td><td><span class="badge ' + (t.status === "open" ? "b-warn" : t.status === "applied" ? "b-info" : "b-ok") + '">' + esc(t.status) + "</span></td><td class=\"small\">" + esc(t.opened) + "</td></tr>";
      }).join("") + "</table></div>" : '<div class="empty"><div class="big">🎫</div>No ' + (TK.filter === "all" ? "" : TK.filter + " ") + "tickets.</div>") + "</div>";
    $$("[data-f]", el).forEach(function (b) { b.onclick = function () { TK.filter = b.dataset.f; LOADERS["governance/tickets"](); }; });
    $$("[data-t]", el).forEach(function (r) { r.onclick = function () { ticketModal(ts.filter(function (t) { return t.ticket_id === r.dataset.t; })[0]); }; });
  });
};
function ticketModal(t) {
  var editable = /^(ServiceNow|Confluence):/.test(t.item_key);
  var can = ME.roles.indexOf("author") >= 0 || ME.roles.indexOf("content_owner") >= 0;
  var it = { id: "ticket|" + t.ticket_id, kind: "ticket", source: "ticket", title: t.item_key, subject: t.unit_id || t.item_key, item_key: t.item_key, editable: editable, ticket: t, suggested: t.suggested_text,
    reason: "ticket", actions: can && t.status === "open" ? (editable ? [{ decision: "edit_source", label: "Edit at source", editor: true }] : []).concat([{ decision: "ticket_done", label: "Mark done" }]) : [] };
  modal('<div id="qdetail"><div class="dhead"><div><span class="badge b-pink">Ticket</span><h2 style="margin-top:6px">' + esc(t.ticket_id) + " · " + esc(t.item_key) + '</h2></div></div><div id="dbody"></div><div id="dresult"></div><div class="actionbar" id="dactions"></div><div id="dpanel"></div>' +
    (!can && t.status === "open" ? '<div class="note" style="margin-top:10px">Authors and content owners work tickets. <a href="#" data-become="U-AU1">Act as Pat Rivera (author)</a>.</div>' : "") + "</div>");
  holdBody(it); drawActions(it);
}

// ---------------------------------------------------------------- advocate desktop
LOADERS["governance/advocate"] = function () {
  var el = $("#sub-advocate");
  el.innerHTML = '<div class="split3"><div class="card"><h3>Hand-off queue <span class="badge b-warn" id="ho-n"></span></h3><p class="small muted">Questions the Answer Engine said "I don\'t know" to, on any channel.</p><div class="qlist" id="ho-list"></div></div>' +
    '<div class="card"><h3>Find the approved answer</h3><form class="askbar" id="adv-form"><input id="adv-in" placeholder="Search approved knowledge (advocate view)"><button class="btn primary">Search</button></form><div id="adv-out"><div class="empty"><div class="big">🎧</div>Search, or pick a hand-off on the left.</div></div></div>' +
    '<div class="stack"><div class="card"><h3>Read exactly</h3><div id="adv-verb" class="small muted">Verbatim and must-read lines appear here.</div></div><div class="card"><h3>Citation</h3><div id="adv-cite" class="small muted">–</div></div></div></div>';
  $("#adv-form").onsubmit = function (e) { e.preventDefault(); advocateAsk($("#adv-in").value.trim()); };
  return loadHandoffs();
};
function loadHandoffs() {
  return api("/api/handoffs").then(function (hs) {
    var open = hs.filter(function (h) { return h.status === "open"; });
    $("#count-handoffs").textContent = open.length || ""; $("#ho-n").textContent = open.length + " open";
    $("#ho-list").innerHTML = hs.length ? hs.slice(0, 40).map(function (h) {
      return '<div class="qitem" data-h="' + h.handoff_id + '"><div class="t1">“' + esc(h.question_scrubbed) + '”</div><div class="t2"><span class="badge ' + (h.status === "open" ? "b-warn" : "b-ok") + '">' + esc(human(h.status)) + "</span><span>" + esc((CHANNEL[h.channel] || [""])[0] + " " + h.channel) + '</span><span class="tiny">' + esc(h.ts) + "</span></div>" +
        (h.status === "open" ? '<div class="row" style="margin-top:8px"><button class="btn sm primary" data-ho="resolve_handoff">Answered</button><button class="btn sm" data-ho="knowledge_gap">Report gap</button></div>' : "") + "</div>";
    }).join("") : '<div class="empty">No hand-offs yet. Ask something the engine can\'t answer in the Customer tab.</div>';
    $$("[data-h]").forEach(function (d) {
      d.onclick = function (e) {
        var h = hs.filter(function (x) { return x.handoff_id === d.dataset.h; })[0], b = e.target.closest("[data-ho]");
        if (b) {
          var body = { item_id: "handoff|" + h.handoff_id, decision: b.dataset.ho };
          if (b.dataset.ho === "knowledge_gap") { var c = prompt("What's missing? (no member details)", "No approved content answers this."); if (c === null) return; body.comment = c; }
          return api("/api/act", body).then(function (r) { toast(r.note, "good"); loadHandoffs(); refreshChips(); }).catch(function (er) { toast(er.message, "bad"); });
        }
        $("#adv-in").value = h.question_scrubbed; advocateAsk(h.question_scrubbed);
      };
    });
  });
}
function advocateAsk(q) {
  if (!q) return; $("#adv-in").value = q;
  return ask("advocate", q).then(function (a) {
    if (a.status !== "answered") {
      $("#adv-out").innerHTML = '<div class="answercard idk"><b>No approved answer.</b><div class="small">' + esc(reasonText(a)) + "</div>" + relatedChips(a, "advocate") + '<p class="small" style="margin-top:8px">Escalate to tier 2, or report a knowledge gap from the hand-off.</p></div>';
      $("#adv-verb").innerHTML = '<span class="muted">–</span>'; $("#adv-cite").textContent = "–"; return;
    }
    $("#adv-out").innerHTML = (a.effective_from ? '<span class="effective">Takes effect ' + esc(a.effective_from) + "</span>" : "") + "<h3>" + esc(a.citation.heading) + '</h3><div class="small muted" style="margin-bottom:8px">' + esc(a.citation.title) + "</div>" + md(a.answer) +
      (a.alternatives.length ? '<div class="small muted" style="margin-top:8px">Also relevant: ' + a.alternatives.map(function (x) { return esc(x.heading); }).join(" · ") + "</div>" : "") + feedbackButtons(a);
    var v = a.verbatim.map(function (t) { return '<div class="verbatim"><span class="lbl">Read exactly</span>“' + esc(t) + "”</div>"; }).join("") + (a.must_read || []).filter(function (d) { return d.text; }).map(function (d) { return '<div class="verbatim"><span class="lbl">Must read · ' + esc(d.name) + "</span>“" + esc(d.text) + "”</div>"; }).join("");
    $("#adv-verb").innerHTML = v || '<span class="muted">No verbatim lines for this answer.</span>';
    $("#adv-cite").innerHTML = '<div class="kv"><div>Unit</div><div><code>' + esc(a.citation.unit_id) + "</code></div><div>Version</div><div>" + esc((a.citation.version_hash || "").slice(0, 16)) + "</div><div>Intent</div><div>" + esc(a.citation.intent) +
      "</div><div>Approved by</div><div>" + esc((a.citation.approvers || []).map(userName).join(", ") || "–") + "</div><div>Confidence</div><div>" + esc(a.confidence) + "</div></div>";
  }).catch(function (e) { toast(e.message, "bad"); });
}
window.advocateAsk = advocateAsk;

// ---------------------------------------------------------------- activity
LOADERS["governance/activity"] = function () {
  var el = $("#sub-activity");
  return Promise.all([api("/api/activity"), api("/api/notes"), api("/api/tickets"), api("/api/handoffs")]).then(function (r) {
    var ev = [];
    r[0].decisions.forEach(function (d) { ev.push({ ts: d.ts, kind: d.status === "accepted" ? "Decision accepted" : "Decision refused", cls: d.status === "accepted" ? "b-ok" : "b-bad", text: (d.case_id || "") + (d.reason ? " · " + d.reason : "") }); });
    r[1].forEach(function (n) { ev.push({ ts: n.ts, kind: "Comment", cls: "b-info", text: n.name + ": " + n.text }); });
    r[2].forEach(function (t) { ev.push({ ts: t.opened, kind: "Ticket " + t.status, cls: "b-pink", text: t.ticket_id + " · " + t.item_key + " · " + (t.requested_change || "") }); });
    r[3].forEach(function (h) { ev.push({ ts: h.ts, kind: "Hand-off", cls: "b-warn", text: "“" + h.question_scrubbed + "” (" + h.channel + ")" }); });
    ev.sort(function (a, b) { return a.ts < b.ts ? 1 : -1; });
    el.innerHTML = '<div class="card"><h3>Recent activity</h3><div class="timeline">' + (ev.length ? ev.slice(0, 120).map(function (e) {
      return '<div class="tl"><span class="muted small">' + esc((e.ts || "").replace("T", " ").replace("Z", "")) + '</span><span><span class="badge ' + e.cls + '">' + esc(e.kind) + '</span></span><span class="small">' + esc(e.text) + "</span></div>";
    }).join("") : '<div class="empty">Nothing yet.</div>') + "</div></div>";
  });
};
