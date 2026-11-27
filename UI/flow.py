# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Where every raw file is in the pipeline: one row per source document, one cell per stage (standard library only).

Built from the storage layer's event bus (what each agent emitted for the item), the agents' current holds, the governance
cases and the serving index. Used by Admin › Pipeline and the Run Pipeline tab.
"""
import json

STAGES = [("ingest", "Ingest"), ("phi", "PHI scrub"), ("language", "Language"), ("dedupe", "Dedupe"), ("classify", "Classify"),
          ("readiness", "Readiness"), ("embed-index", "Index"), ("governance", "Review"), ("serving", "Serving")]
HOLD_AGENT = {"phi": "phi", "language": "language", "dedupe": "dedupe", "classify": "classify", "readiness": "readiness"}


def _events(storage):
    rows = storage.db["workflow.db"].q("SELECT seq, topic, producer, item_key, ts, payload FROM events ORDER BY seq")
    out = {}
    for r in rows:
        if not r["item_key"]:
            continue
        ev = json.loads(r["payload"])
        out.setdefault(r["item_key"], []).append({"seq": r["seq"], "topic": r["topic"], "producer": r["producer"], "ts": r["ts"], **ev})
    return out


def _cell(state, text):
    return {"state": state, "text": text}


def build(storage, cases, holds):
    """holds: {agent: {subject: hold}}; cases: governance cases dict. Returns {"stages": [...], "rows": [...], "totals": {...}}."""
    docs = {r["item_key"]: dict(r) for r in storage.db["knowledge.db"].q("SELECT item_key, source, title, owner FROM documents")}
    events = _events(storage)
    serving = {}
    for r in storage.db["retrieval.db"].q("SELECT item_key, COUNT(DISTINCT unit_id) n FROM vectors WHERE status='serving' GROUP BY item_key"):
        serving[r["item_key"]] = r["n"]
    held_by = {}
    for agent, hs in holds.items():
        for subject, h in hs.items():
            held_by.setdefault(h.get("item_key") or subject.split("#")[0], {}).setdefault(agent, []).append(h["reason"])
    case_by = {}
    for c in cases.values():
        case_by.setdefault(c["item_key"], []).append(c)
    rows = []
    for key in sorted(set(docs) | set(events)):
        evs = events.get(key, [])
        last = {}
        for e in evs:
            last.setdefault(e["producer"], []).append(e)
        d = docs.get(key, {})
        cells = {}
        stop = False

        def latest(prod, topics):
            hits = [e for e in last.get(prod, []) if e["topic"] in topics]
            return hits[-1] if hits else None
        ing = latest("ingest", ("doc.normalized", "doc.quarantined", "doc.retire_requested"))
        if not ing:
            cells["ingest"] = _cell("wait", "")
            stop = True
        elif ing["topic"] == "doc.quarantined":
            cells["ingest"] = _cell("stop", "quarantined: " + ing.get("reason", "").replace("_", " "))
            stop = True
        elif ing["topic"] == "doc.retire_requested":
            cells["ingest"] = _cell("warn", "retire requested")
            stop = True
        else:
            sig = ing.get("signals") or {}
            removed = sum(v for k, v in sig.items() if isinstance(v, int)) if isinstance(sig, dict) else 0
            cells["ingest"] = _cell("ok", f"{ing.get('sections', '?')} section(s)" + (f", {removed} noise removed" if removed else ""))
        flow_steps = [("phi", ("doc.scrubbed",), lambda e: (lambda n: f"{n} PHI masked" if n else "clean")(sum((e.get("phi_counts") or {}).values()))),
                      ("language", ("doc.language_checked",), lambda e: ", ".join(f"{k} {v}" for k, v in (e.get("languages") or {}).items())
                       + (f" · {e.get('parity_issues')} parity" if int(e.get("parity_issues") or 0) else "")),
                      ("dedupe", ("units.deduped",), lambda e: f"{e.get('units', 0)} unique" + (f", {e['merged']} merged" if int(e.get("merged") or 0) else "")),
                      ("classify", ("units.tagged",), lambda e: f"{e.get('units', 0)} tagged"),
                      ("readiness", ("units.ready",), lambda e: f"{e.get('ready', 0)} ready" + (f", {e['not_ready']} not" if int(e.get("not_ready") or 0) else "")),
                      ("embed-index", ("units.indexed_staging",), lambda e: f"{e.get('indexed', 0)} staged")]
        for prod, topics, text in flow_steps:
            if stop:
                cells[prod] = _cell("wait", "")
                continue
            e = latest(prod, topics)
            h = held_by.get(key, {}).get(HOLD_AGENT.get(prod, ""), [])
            if e and h:
                cells[prod] = _cell("hold", text(e) + f" · {len(h)} held")
            elif e:
                cells[prod] = _cell("ok", text(e))
            elif h:
                cells[prod] = _cell("hold", "held: " + h[0].replace("_", " "))
                stop = True
            else:
                cells[prod] = _cell("wait", "")
                stop = True
        cs = case_by.get(key, [])
        if stop and not cs:
            cells["governance"] = _cell("wait", "")
        elif not cs:
            idx = latest("embed-index", ("units.indexed_staging",))
            cells["governance"] = _cell("wait" if not idx or int(idx.get("indexed") or 0) == 0 else "hold", "nothing to review" if idx else "")
        else:
            by = {}
            for c in cs:
                if c["status"] == "superseded":
                    continue
                by[c["status"]] = by.get(c["status"], 0) + 1
            pend = by.get("open", 0) + by.get("escalated", 0)
            state = "hold" if pend or by.get("changes_requested") else "ok"
            cells["governance"] = _cell(state, ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in sorted(by.items())))
        n = serving.get(key, 0)
        sched = sum(1 for c in cs if c["status"] == "scheduled")
        cells["serving"] = _cell("ok" if n else ("warn" if sched else "wait"), f"{n} live" + (f", {sched} scheduled" if sched else "") if (n or sched) else "")
        rows.append({"item_key": key, "source": d.get("source") or key.split(":")[0], "title": d.get("title") or key.split(":", 1)[-1],
                     "owner": d.get("owner"), "cells": cells})
    totals = {s: {st: sum(1 for r in rows if r["cells"][s]["state"] == st) for st in ("ok", "hold", "stop", "warn", "wait")} for s, _ in STAGES}
    return {"stages": [{"id": s, "label": l} for s, l in STAGES], "rows": rows, "totals": totals}


def journey(storage, item_key, cases):
    """Every event for one document, oldest first, plus its governance history: the file's trip through the pipeline."""
    evs = _events(storage).get(item_key, [])
    out = []
    for e in evs:
        detail = {k: v for k, v in e.items() if k not in ("seq", "topic", "producer", "ts", "item_key", "pointer", "run_id", "source",
                                                         "source_item_id", "version_hash", "event", "pointer_raw", "pointer_normalized",
                                                         "pointer_scrubbed", "upstream_event_seq")}
        out.append({"seq": e["seq"], "ts": e["ts"], "producer": e["producer"], "event": e["topic"], "version": (e.get("version_hash") or "")[:10],
                    "detail": detail})
    for c in cases.values():
        if c["item_key"] != item_key:
            continue
        for h in c["history"]:
            out.append({"seq": None, "ts": h["ts"], "producer": "people", "event": f"decision: {h['decision']}", "version": c["version_hash"][:10],
                        "detail": {"case": c["case_id"], "gate": h["gate"], "by": h["user_id"], "reason_code": h.get("reason_code"),
                                   "signed": h.get("signed")}})
    out.sort(key=lambda e: e["ts"] or "")
    return out
