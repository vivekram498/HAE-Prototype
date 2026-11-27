/* Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype */
/* Run Pipeline tab: the whole prototype from an empty system to governed answers on every channel, step by step. */
"use strict";
var DEMO = { steps: [], status: {}, results: {}, cur: 0, auto: false, running: false, lines: {} };
(function () {   // a reload keeps what the pipeline run already showed (this browser tab only)
  try { var saved = JSON.parse(window.sessionStorage.getItem("demo") || "null"); if (saved) { DEMO.status = saved.status; DEMO.results = saved.results; DEMO.lines = saved.lines || {}; DEMO.cur = saved.cur || 0; } } catch (e) { /* ignore */ }
})();
function saveDemo() {
  try { window.sessionStorage.setItem("demo", JSON.stringify({ status: DEMO.status, results: DEMO.results, lines: DEMO.lines, cur: DEMO.cur })); } catch (e) { /* too big or blocked: fine */ }
}
var STAGE_COL = { ingest: "ingest", phi: "phi", language: "language", dedupe: "dedupe", classify: "classify", readiness: "readiness", index: "embed-index", governance: "governance", team: "serving" };
var WHO = { scratch: "Knowledge ops", ingest: "Ingest agent", phi: "PHI agent · privacy reviewer", language: "Language agent · Legal", dedupe: "Dedupe agent · reviewer",
  classify: "Classify agent · author", readiness: "Readiness agent · content owner", index: "Embed & index agent", governance: "Governance agent", before: "Member (chat)",
  approve: "Knowledge reviewer", team: "Content owner · author · reviewers · Legal · Clinical", channels: "Members on 7 channels", dontknow: "Member · advocate · content owner",
  loop: "Legal · author · reviewer", guardrails: "Governance agent · Answer Engine", dashboard: "Admin" };

function renderDemo() {
  var el = $("#page-demo");
  if (!DEMO.steps.length) {
    el.innerHTML = '<div class="row"><div class="spin dark"></div><span class="muted">Loading the pipeline…</span></div>';
    return api("/api/demo/steps").then(function (s) { DEMO.steps = s; renderDemo(); }).catch(function (e) { toast(e.message, "bad"); });
  }
  var done = DEMO.steps.filter(function (s) { return DEMO.status[s.id] === "done"; }).length;
  var chapters = [];
  DEMO.steps.forEach(function (s, i) { if (!chapters.length || chapters[chapters.length - 1].name !== s.chapter) chapters.push({ name: s.chapter, steps: [] }); chapters[chapters.length - 1].steps.push(i); });
  el.innerHTML = '<div class="hero-demo"><div class="kick">Step 1 · Run Pipeline · about a minute</div><h1>Start here: run the pipeline</h1>' +
    "<p>This is the trigger for everything else: it takes the raw ServiceNow, SharePoint and Confluence files through the agents and governance into answers, and fills the Customer, Governance, Knowledge graph and Admin tabs with data. Watch the real agents work, see people approve content under the governance rules, then ask questions on every channel. Nothing is staged: the terminal shows what each component prints.</p>" +
    '<div class="row"><button class="btn primary lg" id="d-play">' + (DEMO.auto ? "❚❚ Pause after this step" : done && done < DEMO.steps.length ? "▶ Continue pipeline progress" : done ? "▶ Run the pipeline again" : "▶ Watch pipeline progress") + '</button>' +
    '<button class="btn lg" id="d-next"' + (DEMO.running ? " disabled" : "") + ">Run next step</button><button class=\"btn lg\" id=\"d-restart\"" + (DEMO.running ? " disabled" : "") + ">⟲ Start over</button>" +
    '<span class="small" style="color:#8ea0bd;margin-left:6px">Step 1 clears every decision, ticket and serving unit, then it\'s all rebuilt live.</span></div>' +
    '<div class="progress"><i style="width:' + (100 * done / DEMO.steps.length) + '%"></i></div></div>' +
    '<div class="demo-grid" style="margin-top:16px"><div class="card stepper">' + chapters.map(function (c) {
      return '<div class="chapter">' + esc(c.name) + "</div>" + c.steps.map(function (i) {
        var s = DEMO.steps[i], st = DEMO.status[s.id] || "";
        return '<div class="step ' + st + (i === DEMO.cur ? " cur" : "") + '" data-step="' + i + '"><span class="num">' + (st === "done" ? "✓" : st === "failed" ? "!" : i + 1) + "</span><span>" + esc(s.title) + "</span></div>";
      }).join("");
    }).join("") + '</div><div class="stage" id="d-stage"></div></div>';
  $("#d-play").onclick = function () {
    if (DEMO.auto) { DEMO.auto = false; renderDemo(); return; }
    var all = DEMO.steps.every(function (s) { return DEMO.status[s.id] === "done"; });
    if (all) { DEMO.status = {}; DEMO.results = {}; }
    DEMO.auto = true; if (DEMO.running) { renderDemo(); return; } playFrom(all ? 0 : nextIndex());
  };
  $("#d-next").onclick = function () { DEMO.auto = false; playFrom(nextIndex()); };
  $("#d-restart").onclick = function () { DEMO.status = {}; DEMO.results = {}; DEMO.cur = 0; DEMO.auto = true; playFrom(0); };
  $$(".step").forEach(function (s) { s.onclick = function () { DEMO.cur = +s.dataset.step; renderDemo(); }; });
  drawStage();
}
function nextIndex() { for (var i = 0; i < DEMO.steps.length; i++) if (DEMO.status[DEMO.steps[i].id] !== "done") return i; return 0; }
function drawStage() {
  var s = DEMO.steps[DEMO.cur], st = DEMO.status[s.id] || "", res = DEMO.results[s.id];
  var prevDone = DEMO.cur === 0 || DEMO.status[DEMO.steps[DEMO.cur - 1].id] === "done";
  $("#d-stage").innerHTML = '<div class="card stepcard"><div class="row"><span class="badge b-brand">Step ' + (DEMO.cur + 1) + " of " + DEMO.steps.length + " · " + esc(s.chapter) + '</span><span class="who">👤 ' + esc(WHO[s.id] || "") + "</span>" +
    (st === "done" ? '<span class="badge b-ok right">✓ done</span>' : st === "running" ? '<span class="badge b-info right">running…</span>' : st === "failed" ? '<span class="badge b-bad right">stopped</span>' : "") + "</div>" +
    '<h2 style="margin:10px 0 6px">' + esc(s.title) + '</h2><p class="muted" style="max-width:900px">' + esc(s.narrative) + "</p>" +
    (st !== "running" ? '<div class="row" style="margin-top:10px"><button class="btn ' + (st === "done" ? "" : "primary") + '" id="d-run"' + (DEMO.running || !prevDone ? " disabled" : "") + ">" + (st === "done" ? "Run this step again" : "▶ Run this step") + "</button>" +
      (!prevDone ? '<span class="small muted">Run the steps before this one first (they build on each other).</span>' : "") +
      (st === "done" && DEMO.cur < DEMO.steps.length - 1 ? '<button class="btn primary" id="d-go-next">Next: ' + esc(DEMO.steps[DEMO.cur + 1].title) + " →</button>" : "") + "</div>" : "") +
    '</div><div id="d-result">' + (res ? resultHTML(s.id, res) : "") + "</div>" + termHTML("live output · " + s.title, "demo-term");
  if ($("#d-run")) $("#d-run").onclick = function () { DEMO.auto = false; playFrom(DEMO.cur, true); };
  if ($("#d-go-next")) $("#d-go-next").onclick = function () { DEMO.cur++; renderDemo(); };
  if (DEMO.lines && DEMO.lines[s.id]) termWrite($("#demo-term"), DEMO.lines[s.id]);
  wireResult(s.id, res);
  if (DEMO.cur === DEMO.steps.length - 1 && st === "done") $("#d-result").insertAdjacentHTML("beforeend", exploreHTML());
}
function playFrom(i, single) {
  if (DEMO.running) return;
  var s = DEMO.steps[i]; if (!s) { DEMO.auto = false; renderDemo(); return; }
  DEMO.cur = i; DEMO.running = true; DEMO.status[s.id] = "running"; DEMO.lines = DEMO.lines || {}; DEMO.lines[s.id] = [];
  renderDemo();
  api("/api/demo/run", { step: s.id }).then(function (r) {
    return watchJob(r.job_id, "demo-term").then(function (j) { DEMO.lines[s.id] = j.lines; return j; });
  }).then(function (j) {
    // watchJob only has the lines since the last poll; fetch the whole log once so revisiting the step shows it all
    return api("/api/jobs/" + j.job_id + "?since=0").then(function (full) { DEMO.lines[s.id] = full.lines; DEMO.results[s.id] = full.result; DEMO.status[s.id] = "done"; });
  }).catch(function (e) { DEMO.status[s.id] = "failed"; DEMO.auto = false; toast("Step stopped: " + e.message, "bad"); })
    .then(function () {
      DEMO.running = false; saveDemo(); refreshChips(); renderDemo();
      if (DEMO.auto && !single && DEMO.status[s.id] === "done" && i + 1 < DEMO.steps.length) setTimeout(function () { if (DEMO.auto && STATE.tab === "demo") playFrom(i + 1); }, 1600);
      else if (DEMO.auto && i + 1 >= DEMO.steps.length) { DEMO.auto = false; toast("Pipeline complete: every tab now has data. Explore Customer, Governance, Knowledge graph and Admin", "good"); refreshSetup(); }
    });
}

// ---------------------------------------------------------------- what each step shows
function answerCard(a, title) {
  if (!a) return "";
  if (a.status === "answered") {
    return '<div class="answercard"><div class="hd2">' + esc(title || (CHANNEL[a.channel] || ["", a.channel])[1]) + ' · <span style="color:#15803d">answered</span></div>' +
      (a.effective_from ? '<span class="effective">Takes effect ' + esc(a.effective_from) + "</span>" : "") + '<div style="white-space:pre-wrap">' + esc(a.render) + '</div><div class="cite">' + citeLine(a) + "</div></div>";
  }
  return '<div class="answercard idk"><div class="hd2">' + esc(title || (CHANNEL[a.channel] || ["", a.channel])[1]) + ' · <span style="color:#b45309">I don\'t know</span></div><div>' + esc(a.render) + '</div><div class="small muted" style="margin-top:6px">' + esc(reasonText(a)) + "</div>" +
    (a.related && a.related.length ? '<div class="related"><span class="tiny muted">Related approved topics:</span>' + a.related.map(function (r) { return '<span class="badge b-line">' + esc(r.heading) + "</span>"; }).join("") + "</div>" : "") +
    (a.handoff_id ? '<div class="handoff">🎧 Hand-off ' + esc(a.handoff_id) + " is in the advocate's queue</div>" : "") + "</div>";
}
function channelGrid(answers) {
  return '<div class="chgrid">' + Object.keys(answers).map(function (ch) {
    var a = answers[ch], c = CHANNEL[ch], code = ch === "ai_agent" || ch === "ivr";
    return '<div class="chcard"><div class="chn"><span class="ico">' + c[0] + "</span>" + esc(c[1]) + '<span class="right badge ' + (a.status === "answered" ? "b-ok" : "b-warn") + '">' + (a.status === "answered" ? "answered" : "I don't know") + "</span></div>" +
      (code ? "<pre>" + esc(a.render) + "</pre>" : '<div class="txt">' + esc(a.render) + "</div>") + (a.status === "answered" ? '<div class="tiny muted">' + esc(a.citation.unit_id) + " · v" + esc(a.citation.version_hash.slice(0, 8)) + "</div>" : "") + "</div>";
  }).join("") + "</div>";
}
function flowBlock(f, stepId) {
  return '<div class="term"><div class="bar2"><span class="lights"><i></i><i></i><i></i></span><span>where every raw file is now · ' + f.rows.length + ' files</span></div><div class="body" style="padding:8px 4px;max-height:420px">' + flowTable(f, STAGE_COL[stepId]) + '</div><div style="padding:0 14px 10px">' + FLOW_LEGEND + "</div></div>";
}
function resultHTML(id, r) {
  if (!r) return "";
  if (id === "scratch") {
    return '<div class="inv">' + Object.keys(r.inventory).map(function (sys) {
      var rows = r.inventory[sys], total = rows.reduce(function (t, x) { return t + x.files; }, 0);
      return '<div class="invcard"><h4>' + ({ ServiceNow: "🟢", SharePoint: "🔷", Confluence: "🟦" }[sys] || "") + " " + esc(sys) + ' <span class="badge b-line right">' + total + " files</span></h4>" + rows.map(function (x) {
        return '<div class="invrow"><span>' + esc(human(x.folder).replace(/-/g, " ")) + '</span><span class="tiny muted">' + Object.keys(x.types).map(function (t) { return t + " ×" + x.types[t]; }).join(" ") + "</span></div>";
      }).join("") + "</div>";
    }).join("") + "</div>";
  }
  if (r.flow && ["ingest", "phi", "language", "dedupe", "classify", "readiness", "index"].indexOf(id) >= 0) return flowBlock(r.flow, id);
  if (id === "governance") {
    return '<div class="grid g2"><div class="card"><h3>' + r.cases + ' review cases opened, by route</h3>' + bars(r.by_gates) + '</div><div class="card"><h3>Waiting for people, by role</h3>' +
      bars(Object.keys(r.queues).reduce(function (o, k) { if (r.queues[k]) o[k] = r.queues[k]; return o; }, {}), { label: function (k) { return ROLE_LABEL[k] || k; } }) + "</div></div>" + '<div style="margin-top:14px">' + flowBlock(r.flow, id) + "</div>";
  }
  if (id === "before") return answerCard(r.answer, "Member chat");
  if (id === "approve") return '<div class="consistent" style="margin-bottom:10px">✔ One approved unit, the same version on every channel</div>' + channelGrid(r.answers);
  if (id === "team") {
    return '<div class="kpis">' + kpi("Serving now", r.serving, "approved units live", "good") + kpi("Cases approved", r.seed.approved, "by reviewers, Legal and Clinical") + kpi("Left at reviewer", r.seed.held.knowledge_reviewer, "for you to try", "warn") +
      kpi("Left at Legal", r.seed.held.legal, "need a signature", "warn") + kpi("Left at Clinical", r.seed.held.clinical, "need a signature", "warn") + "</div>" + '<div style="margin-top:14px">' + flowBlock(r.flow, id) + "</div>";
  }
  if (id === "channels") {
    var qs = Object.keys(r.matrix), chs = Object.keys(CHANNEL);
    return '<div class="card"><div class="tablewrap"><table class="t"><tr><th>Question</th>' + chs.map(function (c) { return '<th title="' + esc(CHANNEL[c][1]) + '">' + CHANNEL[c][0] + " " + esc(CHANNEL[c][1].split(" ")[0]) + "</th>"; }).join("") + "</tr>" +
      qs.map(function (q, qi) {
        return "<tr><td><b>" + esc(q) + "</b></td>" + chs.map(function (c) { var a = r.matrix[q][c]; return '<td><button class="chip" data-cell="' + qi + "|" + c + '">' + (a.status === "answered" ? "✔ " + esc(a.citation.heading).slice(0, 18) : "— I don't know") + "</button></td>"; }).join("") + "</tr>";
      }).join("") + '</table></div><p class="small muted" style="margin-top:8px">Click any cell to see exactly what that channel received. Advocate-only content (refills) answers on the advocate desktop and hands off elsewhere.</p></div>';
  }
  if (id === "dontknow") {
    return '<div class="ba">' + answerCard(r.answer, "Member chat") + '<div class="answercard"><div class="hd2">What happened next</div><div class="timeline">' +
      '<div class="tl"><span>1</span><span><b>Hand-off</b></span><span>' + esc(r.handoff_id) + " went to the advocate queue with the scrubbed question.</span></div>" +
      '<div class="tl"><span>2</span><span><b>Advocate</b></span><span>Jamie Cruz answered the member and reported a knowledge gap.</span></div>' +
      '<div class="tl"><span>3</span><span><b>Content owner</b></span><span>Ticket ' + esc((r.tickets[0] || {}).ticket_id) + " is in the content owner's queue.</span></div></div>" +
      '<div class="row" style="margin-top:8px"><a class="btn sm" href="#" data-go="governance/advocate">Open the Advocate desktop</a><a class="btn sm" href="#" data-go="governance/tickets">See tickets</a></div></div></div>';
  }
  if (id === "loop") {
    return '<div class="ba"><div>' + answerCard(r.before, "Before · member chat") + '</div><div class="stack">' + answerCard(r.after.member_chat, "After · member chat") + answerCard(r.after.sms, "After · SMS") + "</div></div>" +
      '<div class="note" style="margin-top:12px">Tickets ' + esc(r.tickets.join(", ")) + " carried Legal's exact wording to the author. The new version went through the reviewer and Legal gates like any other change.</div>";
  }
  if (id === "guardrails") {
    return '<div class="checks">' + r.checks.map(function (c) { return '<div class="checkrow' + (c.ok ? "" : " no") + '"><span class="ic">' + (c.ok ? "✓" : "✕") + "</span><div><b>" + esc(c.check) + '</b><div class="small muted">' + esc(c.detail) + "</div></div></div>"; }).join("") + "</div>";
  }
  if (id === "dashboard") {
    var e = r.evaluation, m = r.metrics;
    return '<div class="kpis">' + kpi("Accuracy on answerable", pct(e.accuracy_on_answerable), e.answerable_from_serving + " covered questions", "good") + kpi("Correct “I don't know”", pct(e.correct_abstention_rate), "unanswerable set", "good") +
      kpi("Consistency", pct(e.cross_channel_consistency), "across channels", "good") + kpi("Serving", m.knowledge.serving_units, m.knowledge.scheduled_units + " scheduled") + kpi("Questions", m.answers.total, m.answers.handoffs_total + " handed to people") +
      kpi("Audit chain", m.audit.verified ? "✔" : "✖", m.audit.records + " records", m.audit.verified ? "good" : "bad") + '</div><div class="row" style="margin-top:12px"><a class="btn primary" href="#" data-go="admin/dashboard">Open the full dashboard →</a></div>';
  }
  return "";
}
function wireResult(id, r) {
  if (id === "channels" && r) {
    $$("[data-cell]").forEach(function (b) {
      b.onclick = function () { var p = b.dataset.cell.split("|"), q = Object.keys(r.matrix)[+p[0]], a = r.matrix[q][p[1]]; modal("<h3>" + esc(CHANNEL[p[1]][1]) + ' · “' + esc(q) + '”</h3><div style="margin-top:10px">' + answerCard(a) + "</div>"); };
    });
  }
}
function exploreHTML() {
  var rev = firstWith("knowledge_reviewer"), legal = firstWith("legal");
  return '<div class="card" style="margin-top:14px"><h3>Now try it yourself</h3><div class="grid g3">' +
    '<div><b>💬 Ask a question</b><p class="small muted">Member chat, voice, SMS, email, portal and AI agents, with sources and an honest “I don\'t know”.</p><a class="btn sm" href="#" data-go="customer/chat">Open Customer</a></div>' +
    '<div><b>✅ Work a queue</b><p class="small muted">Approve, request changes, edit, merge, add verbatim, correct tags. Try ' + esc(rev ? rev.name : "a reviewer") + " or " + esc(legal ? legal.name : "Legal") + '.</p><a class="btn sm" href="#" data-go="governance/queue">Open Governance</a></div>' +
    '<div><b>📊 See the numbers</b><p class="small muted">Dashboard, the pipeline flow per file, performance trade-offs and the CLI.</p><a class="btn sm" href="#" data-go="admin/pipeline">Open Admin</a></div></div></div>';
}
