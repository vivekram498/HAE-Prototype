/* Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype */
/* Knowledge graph tab: every knowledge base, intent, disclaimer, document and unit, and how they connect.
   A small force-directed layout in plain SVG (no libraries): pan, zoom, drag, search, filters and a details panel. */
"use strict";
var KG = { data: null, nodes: [], byId: {}, edges: [], adj: {}, sel: null, hover: null, hide: {}, hideRel: {}, labels: false,
  view: { x: 0, y: 0, k: 1 }, el: {}, running: false, tick: 0 };
var KG_KIND = {
  kb: { label: "Knowledge base", color: "#4f46e5", r: 16 },
  intent: { label: "Intent", color: "#0d9488", r: 10 },
  disclaimer: { label: "Must-read disclaimer", color: "#db2777", r: 10 },
  document: { label: "Source document", color: "#c2410c", r: 8 },
  unit: { label: "Knowledge unit", color: "#64748b", r: 5.5 }
};
var KG_STATUS = { serving: "#16a34a", scheduled: "#2563eb", "in review": "#f59e0b", held: "#94a3b8", "not indexed": "#cbd5e1",
  rejected: "#dc2626", retired: "#475569", "retire approved": "#475569" };
var KG_REL = {
  in_kb: { label: "in knowledge base", color: "#a5b4fc", len: 110 },
  has_intent: { label: "answers intent", color: "#99d5cf", len: 150 },
  from_document: { label: "part of document", color: "#fdba74", len: 34 },
  must_read: { label: "must be read with", color: "#db2777", len: 120 },
  translation_of: { label: "Spanish version of", color: "#2563eb", len: 50, dash: "6 4" },
  near_duplicate_of: { label: "near duplicate of", color: "#f59e0b", len: 70, dash: "4 4" },
  conflicts_with: { label: "conflicts with", color: "#dc2626", len: 70, dash: "2 3" },
  merged_into: { label: "merged into", color: "#64748b", len: 60, dash: "8 4" }
};
var SVGNS = "http://www.w3.org/2000/svg";

function renderGraph() {
  var el = $("#page-graph");
  if (KG.data && KG.data.nodes.length) { if (!el.dataset.ready) drawGraphPage(); return; }
  el.innerHTML = '<div class="row"><div class="spin dark"></div><span class="muted">Loading the knowledge graph from the storage layer…</span></div>';
  return api("/api/graph").then(function (g) { KG.data = g; prepGraph(); drawGraphPage(); })
    .catch(function (e) { el.innerHTML = '<div class="card">Could not load the graph: ' + esc(e.message) + "</div>"; });
}
function reloadGraph() { KG.data = null; KG.sel = null; $("#page-graph").dataset.ready = ""; renderGraph(); }

function prepGraph() {
  var g = KG.data;
  KG.nodes = g.nodes.map(function (n) { return Object.assign({}, n, { x: 0, y: 0, vx: 0, vy: 0, fixed: false }); });
  KG.byId = {}; KG.nodes.forEach(function (n) { KG.byId[n.id] = n; });
  KG.edges = g.edges.filter(function (e) { return KG.byId[e.src] && KG.byId[e.dst]; });
  KG.adj = {}; KG.nodes.forEach(function (n) { KG.adj[n.id] = []; });
  KG.edges.forEach(function (e) { KG.adj[e.src].push({ edge: e, other: e.dst, out: true }); KG.adj[e.dst].push({ edge: e, other: e.src, out: false }); });
  // start positions: knowledge bases near the centre, then intents, documents and units further out (the layout settles from there)
  var rings = { kb: 60, disclaimer: 200, intent: 260, document: 560, unit: 640 };
  var byKind = {}; KG.nodes.forEach(function (n) { (byKind[n.kind] = byKind[n.kind] || []).push(n); });
  Object.keys(byKind).forEach(function (k) {
    var list = byKind[k];
    list.forEach(function (n, i) { var a = 2 * Math.PI * i / list.length; n.x = Math.cos(a) * rings[k]; n.y = Math.sin(a) * rings[k] * 0.62; });
  });
  KG.nodes.forEach(function (n) {   // a unit starts beside its document
    if (n.kind !== "unit") return;
    var d = KG.byId["doc:" + n.id.split("#")[0]];
    if (d) { n.x = d.x + (Math.random() - 0.5) * 40; n.y = d.y + (Math.random() - 0.5) * 40; }
  });
}

function drawGraphPage() {
  var el = $("#page-graph"), c = KG.data.counts;
  el.dataset.ready = 1;
  var kinds = Object.keys(KG_KIND).map(function (k) {
    return '<button class="kgchip' + (KG.hide[k] ? " off" : "") + '" data-kind="' + k + '"><i style="background:' + KG_KIND[k].color + '"></i>' + esc(KG_KIND[k].label) + '<span class="n">' + (c.nodes[k] || 0) + "</span></button>";
  }).join("");
  var rels = Object.keys(KG_REL).filter(function (r) { return c.edges[r]; }).map(function (r) {
    return '<button class="kgchip' + (KG.hideRel[r] ? " off" : "") + '" data-rel="' + r + '"><b style="border-color:' + KG_REL[r].color + (KG_REL[r].dash ? ";border-top-style:dashed" : "") + '"></b>' + esc(KG_REL[r].label) + '<span class="n">' + c.edges[r] + "</span></button>";
  }).join("");
  var statuses = Object.keys(c.units).map(function (s) { return '<span class="kgstat"><i style="background:' + (KG_STATUS[s] || "#94a3b8") + '"></i>' + esc(s) + " " + c.units[s] + "</span>"; }).join("");
  el.innerHTML = '<div class="pagehead"><div><h1>Knowledge graph</h1><p>How every piece of knowledge connects: knowledge bases hold intents, units answer intents and come from source documents, intents require must-read disclaimers, and the pipeline records Spanish pairs, duplicates, merges and conflicts. Built by the agents into the storage layer; the Answer Engine uses it for disclaimers and context.</p></div>' +
    '<button class="btn sm right" id="kg-reload">↻ Reload</button></div>' +
    '<div class="card kgbar"><div class="row"><input id="kg-q" list="kg-list" placeholder="Find a node: intent, document or unit heading" style="flex:1;min-width:260px"><datalist id="kg-list"></datalist>' +
    '<label class="check small"><input type="checkbox" id="kg-alllabels"' + (KG.labels ? " checked" : "") + '> All labels</label>' +
    '<button class="btn sm" id="kg-fit">Fit</button><button class="btn sm" id="kg-zin">+</button><button class="btn sm" id="kg-zout">−</button><button class="btn sm" id="kg-relayout">Re-arrange</button></div>' +
    '<div class="row" style="margin-top:10px"><span class="tiny muted">Nodes</span>' + kinds + '</div><div class="row" style="margin-top:8px"><span class="tiny muted">Links</span>' + rels + "</div>" +
    '<div class="row" style="margin-top:8px"><span class="tiny muted">Units by status (fill colour)</span>' + statuses + "</div></div>" +
    '<div class="kgwrap"><div class="card kgcanvas"><svg id="kg" aria-label="Knowledge graph"><g id="kg-vp"><g id="kg-edges"></g><g id="kg-nodes"></g><g id="kg-labels"></g></g></svg>' +
    '<div class="kghint tiny muted">Drag to pan · scroll to zoom · drag a node to move it · click a node for details</div><div class="kgtip" id="kg-tip" hidden></div></div>' +
    '<div class="card kgside" id="kg-side"></div></div>';
  $("#kg-list").innerHTML = KG.nodes.map(function (n) { return '<option value="' + esc(n.label) + '">' + esc(KG_KIND[n.kind].label) + "</option>"; }).join("");
  buildSvg(); wireGraph(); drawSide();
  fitView(); KG.fitWhenDone = true; startSim(320);
}

function buildSvg() {
  var ge = $("#kg-edges"), gn = $("#kg-nodes"), gl = $("#kg-labels");
  ge.innerHTML = ""; gn.innerHTML = ""; gl.innerHTML = "";
  KG.edges.forEach(function (e) {
    var l = document.createElementNS(SVGNS, "line"), r = KG_REL[e.rel] || { color: "#cbd5e1" };
    l.setAttribute("stroke", r.color); l.setAttribute("stroke-width", e.rel === "from_document" || e.rel === "has_intent" || e.rel === "in_kb" ? 1 : 2);
    if (r.dash) l.setAttribute("stroke-dasharray", r.dash);
    e.el = l; ge.appendChild(l);
  });
  KG.nodes.forEach(function (n) {
    var k = KG_KIND[n.kind], shape;
    if (n.kind === "document") { shape = document.createElementNS(SVGNS, "rect"); shape.setAttribute("width", k.r * 2); shape.setAttribute("height", k.r * 2); shape.setAttribute("rx", 3); }
    else if (n.kind === "disclaimer") { shape = document.createElementNS(SVGNS, "rect"); shape.setAttribute("width", k.r * 1.7); shape.setAttribute("height", k.r * 1.7); }
    else { shape = document.createElementNS(SVGNS, "circle"); shape.setAttribute("r", k.r); }
    shape.setAttribute("fill", n.kind === "unit" ? (KG_STATUS[n.status] || "#94a3b8") : k.color);
    shape.setAttribute("stroke", "#ffffff"); shape.setAttribute("stroke-width", n.kind === "unit" ? 1 : 2);
    shape.setAttribute("class", "kgnode"); shape.dataset.id = n.id;
    n.el = shape; gn.appendChild(shape);
    var t = document.createElementNS(SVGNS, "text");
    t.textContent = shortLabel(n); t.setAttribute("class", "kglabel kg-" + n.kind);
    n.lab = t; gl.appendChild(t);
  });
}
function shortLabel(n) { var s = n.label || n.id; return s.length > 38 ? s.slice(0, 36) + "…" : s; }

// ---------------------------------------------------------------- layout (force-directed, settles then stops)
function startSim(ticks) {
  KG.tick = ticks; if (KG.running) return; KG.running = true;
  (function frame() {
    for (var i = 0; i < 3 && KG.tick > 0; i++, KG.tick--) step(Math.max(0.02, KG.tick / 320));
    paint();
    if (KG.tick > 0 && $("#kg")) requestAnimationFrame(frame);
    else { KG.running = false; if (KG.fitWhenDone) { KG.fitWhenDone = false; fitView(); } }
  })();
}
function step(alpha) {
  var ns = KG.nodes.filter(visibleNode), i, j, a, b, dx, dy, d2, d, f;
  for (i = 0; i < ns.length; i++) {
    a = ns[i];
    for (j = i + 1; j < ns.length; j++) {
      b = ns[j]; dx = a.x - b.x; dy = a.y - b.y; d2 = dx * dx + dy * dy + 0.01;
      if (d2 > 250000) continue;
      f = (a.kind === "unit" && b.kind === "unit" ? 260 : 1500) / d2 * alpha;
      d = Math.sqrt(d2); dx /= d; dy /= d;
      a.vx += dx * f; a.vy += dy * f; b.vx -= dx * f; b.vy -= dy * f;
    }
  }
  KG.edges.forEach(function (e) {
    if (!visibleEdge(e)) return;
    var s = KG.byId[e.src], t = KG.byId[e.dst], rest = (KG_REL[e.rel] || { len: 80 }).len;
    dx = t.x - s.x; dy = t.y - s.y; d = Math.sqrt(dx * dx + dy * dy) || 1;
    f = (d - rest) * 0.07 * alpha; dx /= d; dy /= d;
    s.vx += dx * f; s.vy += dy * f; t.vx -= dx * f; t.vy -= dy * f;
  });
  ns.forEach(function (n) {
    n.vx -= n.x * 0.01 * alpha; n.vy -= n.y * 0.016 * alpha;   // a gentle pull to the centre (wider than tall)
    if (n.fixed) { n.vx = 0; n.vy = 0; return; }
    n.vx *= 0.82; n.vy *= 0.82; n.x += Math.max(-30, Math.min(30, n.vx)); n.y += Math.max(-30, Math.min(30, n.vy));
  });
}

// ---------------------------------------------------------------- drawing
function visibleNode(n) { return !KG.hide[n.kind]; }
function visibleEdge(e) { return !KG.hideRel[e.rel] && visibleNode(KG.byId[e.src]) && visibleNode(KG.byId[e.dst]); }
function focusSet() {
  var id = KG.hover || KG.sel; if (!id) return null;
  var s = {}; s[id] = 1; (KG.adj[id] || []).forEach(function (a) { if (visibleEdge(a.edge)) s[a.other] = 1; }); return s;
}
function paint() {
  if (!$("#kg-vp")) return;
  var v = KG.view, f = focusSet();
  $("#kg-vp").setAttribute("transform", "translate(" + v.x + "," + v.y + ") scale(" + v.k + ")");
  KG.edges.forEach(function (e) {
    var s = KG.byId[e.src], t = KG.byId[e.dst], show = visibleEdge(e);
    e.el.style.display = show ? "" : "none"; if (!show) return;
    e.el.setAttribute("x1", s.x); e.el.setAttribute("y1", s.y); e.el.setAttribute("x2", t.x); e.el.setAttribute("y2", t.y);
    e.el.setAttribute("opacity", f ? (f[e.src] && f[e.dst] && (e.src === (KG.hover || KG.sel) || e.dst === (KG.hover || KG.sel)) ? 1 : 0.07) : 0.55);
  });
  KG.nodes.forEach(function (n) {
    var show = visibleNode(n), r = KG_KIND[n.kind].r;
    n.el.style.display = show ? "" : "none"; n.lab.style.display = "none"; if (!show) return;
    if (n.el.tagName === "rect") {
      var w = parseFloat(n.el.getAttribute("width"));
      n.el.setAttribute("x", n.x - w / 2); n.el.setAttribute("y", n.y - w / 2);
      if (n.kind === "disclaimer") n.el.setAttribute("transform", "rotate(45 " + n.x + " " + n.y + ")");
    } else { n.el.setAttribute("cx", n.x); n.el.setAttribute("cy", n.y); }
    var on = !f || f[n.id];
    n.el.setAttribute("opacity", on ? 1 : 0.15);
    n.el.setAttribute("stroke", n.id === KG.sel ? "#0f172a" : "#ffffff"); n.el.setAttribute("stroke-width", n.id === KG.sel ? 3 : (n.kind === "unit" ? 1 : 2));
    var labelIt = KG.labels || n.kind === "kb" || n.kind === "intent" || n.kind === "disclaimer" || (f && f[n.id]);
    if (labelIt && on) {
      n.lab.style.display = ""; n.lab.setAttribute("x", n.x + r + 4); n.lab.setAttribute("y", n.y + 4);
      n.lab.style.fontSize = (n.kind === "kb" ? 14 : 12) / KG.view.k + "px";     // same on-screen size at any zoom
      n.lab.style.strokeWidth = 3 / KG.view.k + "px";
      n.lab.setAttribute("x", n.x + (r + 4) / Math.min(1, KG.view.k));
    }
  });
}
function fitView() {
  var svg = $("#kg"); if (!svg) return;
  var ns = KG.nodes.filter(visibleNode); if (!ns.length) return;
  var minx = Infinity, miny = Infinity, maxx = -Infinity, maxy = -Infinity;
  ns.forEach(function (n) { minx = Math.min(minx, n.x); maxx = Math.max(maxx, n.x); miny = Math.min(miny, n.y); maxy = Math.max(maxy, n.y); });
  var W = svg.clientWidth || 900, H = svg.clientHeight || 600, k = Math.min(W / (maxx - minx + 160), H / (maxy - miny + 120), 2.5);
  KG.view = { k: k, x: W / 2 - k * (minx + maxx) / 2, y: H / 2 - k * (miny + maxy) / 2 };
  paint();
}
function zoomAt(px, py, factor) {
  var v = KG.view, k = Math.max(0.15, Math.min(6, v.k * factor));
  v.x = px - (px - v.x) * (k / v.k); v.y = py - (py - v.y) * (k / v.k); v.k = k; paint();
}
function centerOn(n) {
  var svg = $("#kg"), W = svg.clientWidth, H = svg.clientHeight;
  KG.view.k = Math.max(KG.view.k, 1.4); KG.view.x = W / 2 - KG.view.k * n.x; KG.view.y = H / 2 - KG.view.k * n.y; paint();
}

// ---------------------------------------------------------------- interaction
function wireGraph() {
  var svg = $("#kg"), drag = null, pan = null;
  function pt(ev) { var r = svg.getBoundingClientRect(); return { x: ev.clientX - r.left, y: ev.clientY - r.top }; }
  function world(p) { return { x: (p.x - KG.view.x) / KG.view.k, y: (p.y - KG.view.y) / KG.view.k }; }
  svg.addEventListener("mousedown", function (ev) {
    var id = ev.target.dataset && ev.target.dataset.id, p = pt(ev);
    if (id) { drag = { n: KG.byId[id], moved: false }; drag.n.fixed = true; }
    else pan = { x: p.x, y: p.y, vx: KG.view.x, vy: KG.view.y, moved: false };
    ev.preventDefault();
  });
  window.addEventListener("mousemove", function (ev) {
    if (!$("#kg")) return;
    var p = pt(ev);
    if (drag) { var w = world(p); drag.n.x = w.x; drag.n.y = w.y; drag.moved = true; paint(); return; }
    if (pan) { KG.view.x = pan.vx + p.x - pan.x; KG.view.y = pan.vy + p.y - pan.y; pan.moved = true; paint(); return; }
    var id = ev.target.dataset && ev.target.dataset.id, tip = $("#kg-tip");
    if (id !== KG.hover) { KG.hover = id || null; paint(); }
    if (id && tip) { var n = KG.byId[id]; tip.hidden = false; tip.style.left = (p.x + 14) + "px"; tip.style.top = (p.y + 10) + "px";
      tip.innerHTML = "<b>" + esc(n.label) + '</b><div class="tiny">' + esc(KG_KIND[n.kind].label) + (n.status ? " · " + esc(n.status) : "") + "</div>"; }
    else if (tip) tip.hidden = true;
  });
  window.addEventListener("mouseup", function (ev) {
    if (drag) { if (!drag.moved) select(drag.n.id); drag = null; }
    else if (pan) { if (!pan.moved && $("#kg") && ev.target === svg) select(null); pan = null; }
  });
  svg.addEventListener("wheel", function (ev) { ev.preventDefault(); var p = pt(ev); zoomAt(p.x, p.y, ev.deltaY < 0 ? 1.15 : 1 / 1.15); }, { passive: false });
  svg.addEventListener("mouseleave", function () { KG.hover = null; var t = $("#kg-tip"); if (t) t.hidden = true; paint(); });
  $("#kg-fit").onclick = fitView;
  $("#kg-zin").onclick = function () { zoomAt(svg.clientWidth / 2, svg.clientHeight / 2, 1.3); };
  $("#kg-zout").onclick = function () { zoomAt(svg.clientWidth / 2, svg.clientHeight / 2, 1 / 1.3); };
  $("#kg-relayout").onclick = function () { KG.nodes.forEach(function (n) { n.fixed = false; }); prepGraph2(); KG.fitWhenDone = true; startSim(320); };
  $("#kg-alllabels").onchange = function () { KG.labels = this.checked; paint(); };
  $("#kg-reload").onclick = reloadGraph;
  $("#kg-q").onchange = function () {
    var q = this.value.trim().toLowerCase(); if (!q) return;
    var n = KG.nodes.filter(function (x) { return (x.label || "").toLowerCase() === q; })[0] ||
            KG.nodes.filter(function (x) { return ((x.label || "") + " " + x.id).toLowerCase().indexOf(q) >= 0; })[0];
    if (!n) return toast("No node matches “" + this.value + "”", "bad");
    if (KG.hide[n.kind]) { KG.hide[n.kind] = false; $('[data-kind="' + n.kind + '"]').classList.remove("off"); }
    select(n.id); centerOn(n);
  };
  $$(".kgchip[data-kind]").forEach(function (b) { b.onclick = function () { KG.hide[b.dataset.kind] = !KG.hide[b.dataset.kind]; b.classList.toggle("off"); if (KG.sel && KG.hide[KG.byId[KG.sel].kind]) select(null); startSim(120); }; });
  $$(".kgchip[data-rel]").forEach(function (b) { b.onclick = function () { KG.hideRel[b.dataset.rel] = !KG.hideRel[b.dataset.rel]; b.classList.toggle("off"); startSim(120); }; });
}
function prepGraph2() { var keep = KG.data; prepGraph(); KG.data = keep; buildSvg(); }
function select(id) { KG.sel = id; paint(); drawSide(); }

// ---------------------------------------------------------------- details panel
function drawSide() {
  var el = $("#kg-side"); if (!el) return;
  if (!KG.sel) {
    var c = KG.data.counts;
    el.innerHTML = "<h3>What you’re looking at</h3><p class=\"small muted\">" + KG.nodes.length + " nodes and " + KG.edges.length + " links, from the storage layer’s graph. Click any node to see what it’s connected to.</p>" +
      '<div class="kv small" style="margin-top:8px">' + Object.keys(KG_KIND).map(function (k) { return "<div>" + esc(KG_KIND[k].label) + "s</div><div>" + (c.nodes[k] || 0) + "</div>"; }).join("") + "</div>" +
      '<h4 style="margin:14px 0 6px">Start with</h4><div class="chips">' + ["kb:pharmacy", "intent:RX.COST.TIER", "intent:BEN.OTC.INFO", "disclaimer:Pricing disclaimer"].filter(function (id) { return KG.byId[id]; })
        .map(function (id) { return '<button class="chip" data-kgsel="' + esc(id) + '">' + esc(KG.byId[id].label) + "</button>"; }).join("") + "</div>";
    wireSideLinks(); return;
  }
  var n = KG.byId[KG.sel], k = KG_KIND[n.kind];
  var facts = [];
  if (n.kind === "unit") facts = [["Status", '<span class="badge" style="background:' + (KG_STATUS[n.status] || "#94a3b8") + ';color:#fff">' + esc(n.status) + "</span>"], ["Document", esc(n.document)], ["Source", esc(n.source)],
    ["Intent", "<code>" + esc(n.intent || "–") + "</code>"], ["Type", esc(human(n.type || "–"))], ["Audience", esc(n.audience || "–")], ["Language", esc(n.lang || "–")], ["Freshness", esc(n.freshness || "–")]];
  else if (n.kind === "document") facts = [["Source", esc(n.source)], ["Owner", esc(n.owner || "–")], ["Item", "<code>" + esc(n.item_key) + "</code>"]];
  else if (n.kind === "intent") facts = [["Intent", "<code>" + esc(n.label) + "</code>"], ["Domain", esc(n.domain || "–")], ["Knowledge base", esc(n.kb || "–")]];
  else facts = [["Name", esc(n.label)]];
  var groups = {};
  (KG.adj[n.id] || []).forEach(function (a) {
    var key = (a.out ? "" : "← ") + (KG_REL[a.edge.rel] || { label: a.edge.rel }).label;
    (groups[key] = groups[key] || []).push(a);
  });
  el.innerHTML = '<div class="row"><span class="badge" style="background:' + k.color + ';color:#fff">' + esc(k.label) + '</span><button class="btn sm ghost right" data-kgsel="">✕</button></div>' +
    '<h3 style="margin:8px 0 10px">' + esc(n.label) + '</h3><div class="kv small">' + facts.map(function (f) { return "<div>" + f[0] + "</div><div>" + f[1] + "</div>"; }).join("") + "</div>" +
    (n.kind === "unit" ? '<div class="row" style="margin-top:10px"><button class="btn sm" data-ask="' + esc(n.label) + '" data-ask-ch="member_chat">Ask about this in member chat</button></div>' : "") +
    '<h4 style="margin:16px 0 6px">Connections (' + (KG.adj[n.id] || []).length + ")</h4>" +
    Object.keys(groups).sort().map(function (g) {
      return '<div class="kgrel"><div class="tiny muted">' + esc(g) + " · " + groups[g].length + "</div>" + groups[g].slice(0, 40).map(function (a) {
        var o = KG.byId[a.other], st = a.edge.props && a.edge.props.status ? " · " + human(a.edge.props.status) : "";
        return '<button class="kglink" data-kgsel="' + esc(o.id) + '"><i style="background:' + (o.kind === "unit" ? (KG_STATUS[o.status] || "#94a3b8") : KG_KIND[o.kind].color) + '"></i>' + esc(shortLabel(o)) + '<span class="tiny muted">' + esc(st) + "</span></button>";
      }).join("") + (groups[g].length > 40 ? '<div class="tiny muted">…and ' + (groups[g].length - 40) + " more</div>" : "") + "</div>";
    }).join("");
  wireSideLinks();
}
function wireSideLinks() {
  $$("#kg-side [data-kgsel]").forEach(function (b) {
    b.onclick = function () { var id = b.dataset.kgsel; if (!id) return select(null); var n = KG.byId[id]; if (KG.hide[n.kind]) { KG.hide[n.kind] = false; var c = $('[data-kind="' + n.kind + '"]'); if (c) c.classList.remove("off"); } select(id); centerOn(n); };
  });
}
