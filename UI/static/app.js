/* Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype */
/* Answer Engine prototype UI — core: helpers, navigation, the person you act as, live job terminals.
   Plain JavaScript (no libraries, no build). Avoids newer-only syntax so browsers from about 2020 on work. */
"use strict";
var $ = function (s, el) { return (el || document).querySelector(s); };
var $$ = function (s, el) { return Array.prototype.slice.call((el || document).querySelectorAll(s)); };
var store = { get: function (k) { try { return window.localStorage.getItem(k); } catch (e) { return null; } },
  set: function (k, v) { try { window.localStorage.setItem(k, v); } catch (e) { /* storage blocked: this page only */ } } };
function nz(v, d) { return v === null || v === undefined ? d : v; }
function esc(s) { return String(nz(s, "")).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
function pct(v) { return v === null || v === undefined ? "–" : Math.round(v * 1000) / 10 + "%"; }
function num(v) { return v === null || v === undefined ? "–" : String(v); }
function human(s) { return String(nz(s, "")).replace(/_/g, " "); }
function sum(o) { var t = 0; Object.keys(o || {}).forEach(function (k) { t += o[k] || 0; }); return t; }
function initials(n) { return String(n || "?").replace(/^Dr\.\s*/, "").split(/\s+/).map(function (w) { return w[0]; }).join("").slice(0, 2).toUpperCase(); }
var COLORS = ["#0d9488", "#4f46e5", "#db2777", "#ea580c", "#16a34a", "#7c3aed", "#0891b2", "#ca8a04"];
function colorFor(id) { var h = 0; String(id).split("").forEach(function (c) { h = (h * 31 + c.charCodeAt(0)) % 997; }); return COLORS[h % COLORS.length]; }
var USERS = [], ME = null, STATE = { tab: "demo", subs: {} };
var ROLE_LABEL = { knowledge_reviewer: "Knowledge reviewer", legal: "Legal", clinical: "Clinical", author: "Author", content_owner: "Content owner",
  privacy_reviewer: "Privacy reviewer", translation_reviewer: "Translation reviewer", security_reviewer: "Security reviewer", knowledge_ops: "Knowledge ops",
  advocate: "Advocate", admin: "Admin" };
var CHANNEL = { member_chat: ["💬", "Member chat"], ivr: ["📞", "IVR / voice"], sms: ["✉️", "SMS"], email: ["📧", "Email"], portal: ["🌐", "Member portal"],
  ai_agent: ["🤖", "AI agent (MCP)"], advocate: ["🎧", "Advocate desktop"] };

// ---------------------------------------------------------------- server calls
function api(path, body) {
  if (body && ME && !body.user_id) body = Object.assign({}, body, { user_id: ME.user_id });
  return fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {}).then(function (r) {
    var ct = r.headers.get("Content-Type") || "";
    return (ct.indexOf("json") >= 0 ? r.json() : r.text()).then(function (data) {
      if (!r.ok) { var e = new Error((data && data.error) || (data && data.result && data.result.reason) || r.statusText); e.data = data; e.status = r.status; throw e; }
      return data;
    });
  });
}
function toast(msg, kind) {
  var t = $("#toast"); t.innerHTML = "<span>" + (kind === "bad" ? "⚠️" : kind === "good" ? "✅" : "ℹ️") + "</span><span>" + esc(msg) + "</span>";
  t.className = "toast" + (kind ? " " + kind : ""); t.hidden = false; clearTimeout(t._h); t._h = setTimeout(function () { t.hidden = true; }, kind === "bad" ? 8000 : 5500);
}
function busy(text, fn) {
  $("#busy-text").textContent = text; $("#busy").hidden = false;
  return Promise.resolve().then(fn).then(function (v) { $("#busy").hidden = true; return v; }, function (e) { $("#busy").hidden = true; throw e; });
}
function modal(html) { $("#modal-body").innerHTML = html; $("#modal").hidden = false; return $("#modal-body"); }
function closeModal() { $("#modal").hidden = true; }
$("#modal-x").onclick = closeModal;
$("#modal").onclick = function (e) { if (e.target.id === "modal") closeModal(); };
document.addEventListener("keydown", function (e) { if (e.key === "Escape") closeModal(); });

// minimal Markdown: headings, tables, lists, task lists, quotes, bold/italic/code, verbatim lines
function md(src) {
  var lines = String(src || "").split("\n"), html = "", i = 0;
  function inline(s) {
    return esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\*(.+?)\*/g, "<i>$1</i>").replace(/`(.+?)`/g, "<code>$1</code>")
      .replace(/Verbatim \(([^)]*)\):\s*&quot;(.+?)&quot;/g, '<span class="verbatim"><span class="lbl">Read exactly · $1</span>“$2”</span>');
  }
  while (i < lines.length) {
    var l = lines[i];
    if (/^\s*\|/.test(l)) {
      var rows = [];
      while (i < lines.length && /^\s*\|/.test(lines[i])) { if (!/^\s*\|\s*:?-{3,}/.test(lines[i])) rows.push(lines[i].trim().replace(/^\||\|$/g, "").split("|").map(function (c) { return c.trim(); })); i++; }
      html += "<table>" + rows.map(function (r, k) { return "<tr>" + r.map(function (c) { return k ? "<td>" + inline(c) + "</td>" : "<th>" + inline(c) + "</th>"; }).join("") + "</tr>"; }).join("") + "</table>";
      continue;
    }
    if (/^#{1,6} /.test(l)) { var n = Math.min(4, l.match(/^#+/)[0].length + 1); html += "<h" + n + ">" + inline(l.replace(/^#+ /, "")) + "</h" + n + ">"; i++; continue; }
    if (/^\s*(\d+\.|-) /.test(l)) {
      var ordered = /^\s*\d+\./.test(l), items = "";
      while (i < lines.length && /^\s*(\d+\.|-) /.test(lines[i])) { var t = lines[i].replace(/^\s*(\d+\.|-) /, "").replace(/^\[x\] /, "☑ ").replace(/^\[ \] /, "☐ "); items += "<li>" + inline(t) + "</li>"; i++; }
      html += ordered ? "<ol>" + items + "</ol>" : "<ul>" + items + "</ul>"; continue;
    }
    if (/^> /.test(l)) { html += "<blockquote>" + inline(l.slice(2)) + "</blockquote>"; i++; continue; }
    if (l.trim() && !/^<!--/.test(l)) html += "<p>" + inline(l) + "</p>";
    i++;
  }
  return '<div class="md">' + html + "</div>";
}
function htmlToText(h) { var d = document.createElement("div"); d.innerHTML = String(h || "").replace(/<\/(p|h\d|tr|li)>/g, "\n").replace(/<br\s*\/?>/g, "\n"); return d.textContent; }

// ---------------------------------------------------------------- navigation
function show(tab, sub) {
  STATE.tab = tab;
  $$(".tab").forEach(function (b) { b.classList.toggle("active", b.dataset.tab === tab); });
  $$(".page").forEach(function (p) { p.classList.toggle("active", p.id === "page-" + tab); });
  if (sub) selectSub(tab, sub, true);
  try { history.replaceState(null, "", "#" + tab + (STATE.subs[tab] ? "/" + STATE.subs[tab] : "")); } catch (e) { /* file:// or old browser */ }
  drawSetup();
  onShow(tab);
  window.scrollTo(0, 0);
}
function selectSub(page, sub, quiet) {
  var nav = $('.subtabs[data-page="' + page + '"]'); if (!nav) return;
  STATE.subs[page] = sub;
  $$(".sub", nav).forEach(function (x) { x.classList.toggle("active", x.dataset.sub === sub); });
  $$(".subpage", $("#page-" + page)).forEach(function (p) { p.classList.toggle("active", p.id === "sub-" + sub); });
  if (!quiet) { try { history.replaceState(null, "", "#" + page + "/" + sub); } catch (e) { /* ignore */ } onSub(page, sub); }
}
$$(".tab").forEach(function (b) { b.onclick = function () { show(b.dataset.tab); }; });
$$(".subtabs").forEach(function (nav) { $$(".sub", nav).forEach(function (b) { b.onclick = function () { selectSub(nav.dataset.page, b.dataset.sub); }; }); });
function onShow(tab) {
  if (tab === "demo") return renderDemo();
  if (tab === "graph") return renderGraph();
  var nav = $('.subtabs[data-page="' + tab + '"]');
  if (tab === "admin") $("#admin-note").hidden = isAdmin();
  if (nav) onSub(tab, $(".sub.active", nav).dataset.sub);
}
var LOADERS = {};
function onSub(page, sub) { var f = LOADERS[page + "/" + sub]; if (f) Promise.resolve().then(f).catch(function (e) { toast(e.message, "bad"); }); }
document.addEventListener("click", function (e) {
  var a = e.target.closest("[data-become]"); if (a) { e.preventDefault(); become(a.dataset.become); }
  var g = e.target.closest("[data-go]"); if (g) { e.preventDefault(); var p = g.dataset.go.split("/"); show(p[0], p[1]); }
});

// ---------------------------------------------------------------- who you are
function isAdmin() { return !!(ME && ME.roles.some(function (r) { return r === "admin" || r === "knowledge_ops"; })); }
function become(uid, silent) {
  var u = USERS.filter(function (x) { return x.user_id === uid; })[0]; if (!u) return;
  ME = u; store.set("actor", uid); $("#actor").value = uid;
  $("#me-avatar").textContent = initials(u.name); $("#me-avatar").style.background = colorFor(u.user_id);
  $("#me-roles").textContent = u.roles.map(function (r) { return ROLE_LABEL[r] || r; }).join(" · ");
  syncUserMenu();
  if (!silent) { toast("You're now acting as " + u.name + " (" + $("#me-roles").textContent + ")"); onShow(STATE.tab); }
}
function userName(uid) { var u = USERS.filter(function (x) { return x.user_id === uid; })[0]; return u ? u.name : uid; }
function firstWith(role) { return USERS.filter(function (u) { return u.roles.indexOf(role) >= 0; })[0]; }
$("#actor").onchange = function () { become(this.value); };

// custom picker: always opens downward (the native one can open upward on a Mac)
function buildUserMenu(groups) {
  var sel = $("#actor"), wrap = sel.parentNode;
  var btn = document.createElement("button"); btn.type = "button"; btn.className = "umenu-btn"; btn.id = "umenu-btn";
  btn.setAttribute("aria-haspopup", "listbox"); btn.setAttribute("aria-expanded", "false"); btn.setAttribute("aria-label", "Acting as");
  var menu = document.createElement("div"); menu.className = "umenu"; menu.id = "umenu"; menu.hidden = true; menu.setAttribute("role", "listbox");
  menu.innerHTML = Object.keys(groups).map(function (r) {
    return '<div class="umenu-group">' + esc(ROLE_LABEL[r] || r) + "</div>" + groups[r].map(function (u) {
      return '<button type="button" class="umenu-item" role="option" data-uid="' + u.user_id + '"><span class="umenu-dot" style="background:' + colorFor(u.user_id) + '">' + esc(initials(u.name)) + "</span>" + esc(u.name) + "</button>";
    }).join("");
  }).join("");
  sel.hidden = true; wrap.insertBefore(btn, sel); wrap.appendChild(menu);
  function close() { menu.hidden = true; btn.setAttribute("aria-expanded", "false"); }
  btn.onclick = function (e) {
    e.stopPropagation(); var open = menu.hidden; menu.hidden = !open; btn.setAttribute("aria-expanded", String(open));
    if (open) { var cur = menu.querySelector(".umenu-item.on"); if (cur) cur.scrollIntoView({ block: "nearest" }); }
  };
  menu.onclick = function (e) {
    var it = e.target.closest(".umenu-item"); if (!it) return; e.stopPropagation(); close();
    if (it.dataset.uid !== (ME && ME.user_id)) become(it.dataset.uid);
  };
  document.addEventListener("click", function (e) { if (!menu.hidden && !e.target.closest(".actor")) close(); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !menu.hidden) { close(); btn.focus(); } });
}
function syncUserMenu() {
  var b = $("#umenu-btn"); if (!b || !ME) return;
  b.innerHTML = esc(ME.name) + '<span class="umenu-caret">▾</span>';
  Array.prototype.forEach.call(document.querySelectorAll(".umenu-item"), function (i) { i.classList.toggle("on", i.dataset.uid === ME.user_id); i.setAttribute("aria-selected", String(i.dataset.uid === ME.user_id)); });
}

function refreshChips() {
  return api("/api/overview").then(function (o) {
    var total = sum(o.queues);
    $("#status-chips").innerHTML = '<span class="schip"><span class="dot"></span>running on this computer</span>' +
      '<span class="schip">serving <i>' + o.serving_units + "</i> units</span>" +
      '<span class="schip">people queues <i>' + total + "</i></span>";
    $("#tabcount-gov").textContent = total || "";
    window.COUNTS = o.queues;
    window.OVERVIEW = o; drawSetup(); graphStaleCheck(o);
    return o;
  }).catch(function () { /* the page still works without the chips */ });
}

// ---------------------------------------------------------------- step 1: the pipeline fills every tab
// Shown on every tab except Run Pipeline. With no data it tells first-time users to run the pipeline first.
function refreshSetup() { return refreshChips(); }
// the knowledge graph keeps what it loaded; when a pipeline run changes the data, drop it so the tab loads it again
function graphStaleCheck(o) {
  var st = o.stats || {}, sig = [st["knowledge.documents"] || 0, st["knowledge.units"] || 0, o.serving_units || 0].join("/");
  if (graphStaleCheck.sig && graphStaleCheck.sig !== sig && typeof KG !== "undefined" && KG.data) {
    if (STATE.tab === "graph") reloadGraph(); else { KG.data = null; KG.sel = null; $("#page-graph").dataset.ready = ""; }
  }
  graphStaleCheck.sig = sig;
}
function drawSetup() {
  var el = $("#setup-strip"), o = window.OVERVIEW; if (!el || !o) return;
  if (STATE.tab === "demo") { el.hidden = true; return; }
  var docs = (o.stats && o.stats["knowledge.documents"]) || 0, serving = o.serving_units || 0;
  var go = '<button class="btn sm primary" data-go="demo">▶ Go to Run Pipeline</button>';
  if (!docs) {
    el.className = "setup empty";
    el.innerHTML = '<span class="setup-n">1</span><div class="grow"><b>No data yet: run the pipeline first.</b> <span>Run Pipeline is the trigger step. It takes the sample documents through the agents and governance and fills this tab and every other one. Click “Start pipeline” there; it takes about a minute.</span></div>' + go;
  } else if (!serving) {
    el.className = "setup partial";
    el.innerHTML = '<span class="setup-n">1</span><div class="grow"><b>The pipeline has started, but nothing is approved yet.</b> <span>' + docs + " documents are ingested. Finish the Run Pipeline steps so content is approved and this tab fills with answers and metrics.</span></div>" + go;
  } else {
    el.className = "setup done";
    el.innerHTML = '<span class="setup-n">✓</span><div class="grow"><b>Step 1 done: the pipeline has run.</b> <span>' + docs + " documents ingested, " + serving + ' units serving. Re-run it any time from ▶ Run Pipeline.</span></div><button class="btn sm ghost" data-go="demo">Run Pipeline</button>';
  }
  el.hidden = false;
}

// ---------------------------------------------------------------- live terminal for background jobs
function termHTML(title, id, extraClass) {
  return '<div class="term ' + (extraClass || "") + '"><div class="bar2"><span class="lights"><i></i><i></i><i></i></span><span>' + esc(title) +
    '</span><span class="right" id="' + id + '-status"></span></div><div class="body" id="' + id + '"></div></div>';
}
function colorLine(l) {
  var e = esc(l);
  if (/^\$ /.test(l)) return '<span class="cmd">' + e + "</span>";
  if (/^■/.test(l)) return '<span class="hd">' + e + "</span>";
  if (/✖|REFUSED|failed|STOPPED|Error|refused/.test(l)) return '<span class="bad">' + e + "</span>";
  if (/held|quarantin|not_ready|I don't know|abstain|warn|changes_requested/.test(l)) return '<span class="warn">' + e + "</span>";
  if (/✔|accepted|promoted|answered|done in|OK\b|serving|approved|published/.test(l)) return '<span class="ok">' + e + "</span>";
  if (/^\s{2,}/.test(l)) return '<span class="dim">' + e + "</span>";
  return e;
}
function termWrite(el, lines) {
  if (!el) return;
  var atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
  el.insertAdjacentHTML("beforeend", lines.map(colorLine).join("\n") + (lines.length ? "\n" : ""));
  if (atBottom) el.scrollTop = el.scrollHeight;
}
function watchJob(jobId, termId, onDone) {
  var since = 0, el = function () { return document.getElementById(termId); };
  var st = document.getElementById(termId + "-status"); if (st) st.innerHTML = '<span class="cursor">running</span>';
  return new Promise(function (resolve, reject) {
    (function poll() {
      api("/api/jobs/" + jobId + "?since=" + since).then(function (j) {
        termWrite(el(), j.lines); since = j.next;
        var s = document.getElementById(termId + "-status");
        if (j.done) {
          if (s) s.innerHTML = j.ok ? '<span class="ok">✔ done · ' + j.seconds + "s</span>" : '<span class="bad">✖ stopped</span>';
          if (onDone) onDone(j);
          return j.ok ? resolve(j) : reject(Object.assign(new Error(j.error || "stopped"), { job: j }));
        }
        setTimeout(poll, 350);
      }).catch(function (e) { setTimeout(poll, 1000); if (e.status === 404) reject(e); });
    })();
  });
}

// ---------------------------------------------------------------- shared answer rendering
function citeLine(a) {
  var c = a.citation || {};
  return "<b>" + esc(c.title) + " › " + esc(c.heading) + "</b> · " + esc(c.source) + " · v" + esc((c.version_hash || "").slice(0, 8)) +
    (c.approvers && c.approvers.length ? " · approved by " + esc(c.approvers.map(userName).join(", ")) : "") +
    " · confidence " + esc(a.confidence);
}
function mustRead(a) {
  return (a.must_read || []).filter(function (d) { return d.text; }).map(function (d) {
    return '<div class="mustread"><b>Must read · ' + esc(d.name) + "</b>“" + esc(d.text) + "”</div>";
  }).join("");
}
function relatedChips(a, channel) {
  if (!a.related || !a.related.length) return "";
  return '<div class="related"><span class="tiny muted">Related approved topics:</span>' + a.related.map(function (r) {
    return '<button class="chip" data-ask="' + esc(r.heading + (r.title ? " (" + r.title + ")" : "")) + '" data-ask-ch="' + esc(channel || "") + '" title="' + esc(r.unit_id) + '">' + esc(r.heading) + "</button>";
  }).join("") + "</div>";
}
function feedbackButtons(a) {
  if (a.status !== "answered") return "";
  return '<div class="fb">' + [["helpful", "👍 Helpful"], ["wrong", "Wrong"], ["out_of_date", "Out of date"], ["missing", "Something missing"]].map(function (x) {
    return '<button data-fb="' + x[0] + '" data-i="' + esc(a.interaction_id) + '" data-u="' + esc(a.citation.unit_id) + '">' + x[1] + "</button>";
  }).join("") + "</div>";
}
document.addEventListener("click", function (e) {
  var b = e.target.closest("[data-fb]"); if (!b) return;
  api("/api/feedback", { interaction_id: b.dataset.i, kind: b.dataset.fb, unit_id: b.dataset.u }).then(function (r) {
    b.parentElement.innerHTML = '<span class="tiny muted">Thanks — ' + esc(r.note) + "</span>"; refreshChips();
  }).catch(function (err) { toast(err.message, "bad"); });
});
function reasonText(a) {
  var r = a.reason || "";
  if (/disclaimer/.test(r)) return "A required Legal/Clinical disclaimer isn't approved yet, so this can't be answered";
  if (/instruction/.test(r)) return "That looked like instructions to the AI, so it was refused";
  if (/Spanish/.test(r)) return "No approved Spanish answer yet";
  return "No approved content answers this confidently (" + r + ")";
}

// ---------------------------------------------------------------- boot
function boot() {
  if (!$("#oldbrowser").hidden) return;
  api("/api/users").then(function (us) {
    USERS = us;
    var groups = {};
    us.forEach(function (u) { var r = u.roles[0]; (groups[r] = groups[r] || []).push(u); });
    $("#actor").innerHTML = Object.keys(groups).map(function (r) {
      return '<optgroup label="' + esc(ROLE_LABEL[r] || r) + '">' + groups[r].map(function (u) { return '<option value="' + u.user_id + '">' + esc(u.name) + "</option>"; }).join("") + "</optgroup>";
    }).join("");
    buildUserMenu(groups);
    become(store.get("actor") && us.some(function (u) { return u.user_id === store.get("actor"); }) ? store.get("actor") : "U-KR1", true);
    var h = (location.hash || "").replace("#", "").split("/");
    var tab = ["demo", "customer", "governance", "graph", "admin"].indexOf(h[0]) >= 0 ? h[0] : "demo";
    if (h[1]) selectSub(tab, h[1], true);
    show(tab);
    refreshChips(); setInterval(refreshChips, 15000);
  }).catch(function (e) { document.querySelector("main").innerHTML = '<div class="card">The prototype server is not answering (' + esc(e.message) + "). Start it with Launch Prototype.</div>"; });
}
