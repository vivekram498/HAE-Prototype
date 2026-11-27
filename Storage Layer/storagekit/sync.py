# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Publish an agent's run into the storage layer, then project its results into the shared stores.

Each agent calls publish_run() at the end of a (non-dry) run. It is incremental: only events, tasks, audit records and reports
written since the last publish are sent. Object keys are the agent's workspace-relative paths, so the pointer in an event is
also the object key a downstream agent fetches from the object store.
"""
import glob
import json
import os

from .core import StorageError
from .embed import MODEL_ID


def _lines(path):
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def _read(path):
    with open(path, "rb") as f:
        return f.read()


def _put_file(s, ws, key, sent):
    """Put a workspace file under its relative path (and its .meta.json sibling), if this agent owns that zone."""
    if not isinstance(key, str) or key in sent:
        return False
    path = os.path.join(ws, key)
    if not os.path.isfile(path) or key.split("/", 1)[0] not in s.p["write_zones"]:
        return False
    data = _read(path)
    s.objects.put(key, data, "application/json" if key.endswith(".json") else "text/markdown" if key.endswith(".md") else None)
    sent.add(key)
    if key.endswith(".json") and not key.endswith(".meta.json"):
        try:
            doc = json.loads(data.decode("utf-8"))
        except ValueError:
            doc = {}
        for k, v in doc.items() if isinstance(doc, dict) else []:
            if k.startswith("pointer"):
                _put_file(s, ws, v, sent)
    base, _ = os.path.splitext(key)
    meta = base + ".meta.json"
    if os.path.isfile(os.path.join(ws, meta)):
        _put_file(s, ws, meta, sent)
    return True


def publish_run(s, agent, ws, agent_dir=None):
    off = s.memory.get("_sync_offsets", default={"events": 0, "tasks": 0, "audit": 0, "reports": []})
    sent, summary = set(), {"objects": 0, "events": 0, "tasks": 0, "audit": 0, "reports": 0}

    events = _lines(os.path.join(ws, "events", "outbox.jsonl"))
    for ev in events[off["events"]:]:
        for k, v in list(ev.items()):
            if k.startswith("pointer"):
                summary["objects"] += _put_file(s, ws, v, sent)
        s.bus.publish(ev)
        summary["events"] += 1
        project(s, agent, ws, ev, agent_dir)
    off["events"] = len(events)

    tasks = _lines(os.path.join(ws, "tasks", "human_tasks.jsonl"))
    for t in tasks[off["tasks"]:]:
        s.knowledge.open_task(t, agent)
        summary["tasks"] += 1
    off["tasks"] = len(tasks)

    audit = _lines(os.path.join(ws, "audit", "audit.jsonl"))
    for a in audit[off["audit"]:]:
        rec = {k: v for k, v in a.items() if k not in ("hash", "prev_hash", "actor", "action")}
        s.audit.append(a.get("actor", f"{agent}-agent"), a.get("action", "?"), rec, source_hash=a.get("hash"))
        summary["audit"] += 1
    off["audit"] = len(audit)

    for rp in sorted(glob.glob(os.path.join(ws, "reports", "run-*.json"))):
        name = os.path.basename(rp)
        if name not in off["reports"]:
            with open(rp, encoding="utf-8") as f:
                rep = json.load(f)
            s.logs.run_report(agent, rep.get("run_id"), rep)
            off["reports"].append(name)
            summary["reports"] += 1

    for sp in glob.glob(os.path.join(ws, "knowledge_store", "*.json")):
        with open(sp, encoding="utf-8") as f:
            s.memory.put("state/" + os.path.basename(sp), json.load(f))

    if agent_dir:
        for f in ["constitution.md", "skills.md", "guardrails.md"] + [os.path.basename(p) for p in glob.glob(os.path.join(agent_dir, "*.json"))
                                                                      if os.path.basename(p) != "config.json"]:
            p = os.path.join(agent_dir, f)
            if os.path.isfile(p):
                s.registry.register("policy" if f.endswith(".md") else "reference", f"{agent}/{f}", _read(p))
    s.memory.put("_sync_offsets", off)
    return summary


# ====================================================================== projections into the shared stores
def _ws_json(ws, key):
    p = os.path.join(ws, key or "")
    if key and os.path.isfile(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return None


def project(s, agent, ws, ev, agent_dir):
    fn = PROJECTORS.get(agent)
    if fn:
        fn(s, ws, ev, agent_dir)


def _ingest(s, ws, ev, _):
    key = ev["item_key"]
    if ev["event"] == "doc.normalized":
        doc = _ws_json(ws, ev.get("pointer_normalized")) or {}
        s.knowledge.upsert_document(key, source=ev["source"], source_item_id=ev["source_item_id"], title=doc.get("title"),
                                    owner=doc.get("owner"), stage="ingest", status="normalized", version_hash=ev.get("version_hash"),
                                    detail={"sections": ev.get("sections"), "signals": ev.get("signals")})
    else:
        s.knowledge.upsert_document(key, source=ev.get("source"), source_item_id=ev.get("source_item_id"), stage="ingest",
                                    status=ev["event"].split(".")[1] + (":" + ev["reason"] if ev.get("reason") else ""),
                                    version_hash=ev.get("version_hash"))


def _phi(s, ws, ev, _):
    status = {"doc.scrubbed": "scrubbed", "doc.held": "held", "doc.quarantined": "quarantined"}[ev["event"]]
    s.knowledge.upsert_document(ev["item_key"], stage="phi", status=status + (":" + ev["reason"] if ev.get("reason") else ""),
                                version_hash=ev.get("version_hash"), detail={"phi_counts": ev.get("phi_counts")})


def _language(s, ws, ev, _):
    if ev["event"] != "doc.language_checked":
        return
    doc = _ws_json(ws, ev.get("pointer")) or {}
    s.knowledge.upsert_document(ev["item_key"], stage="language", status="language_checked", version_hash=ev.get("version_hash"),
                                detail={"languages": ev.get("languages"), "parity": doc.get("parity"), "parity_issues": ev.get("parity_issues")})
    s.graph.clear_from(ev["item_key"] + "#", ["translation_of"])
    for sec in doc.get("sections", []):
        if sec.get("pair") and sec["lang"] == "es":
            s.graph.edge(f"{ev['item_key']}#{sec['id']}", "translation_of", f"{sec['pair']['item_key']}#{sec['pair']['section']}",
                         status=sec.get("pair_status"))


def _dedupe(s, ws, ev, _):
    if ev["event"] != "units.deduped":
        return
    doc = _ws_json(ws, ev.get("pointer")) or {}
    s.graph.clear_from(ev["item_key"] + "#", ["merged_into", "near_duplicate_of", "conflicts_with"])
    for u in doc.get("units", []):
        s.knowledge.upsert_unit(u["unit_id"], item_key=ev["item_key"], section=u["section"], heading=u["heading"], lang=u["lang"],
                                dedupe_status=u.get("status"), version_hash=ev.get("version_hash"))
        s.graph.node(u["unit_id"], "unit", item_key=ev["item_key"], heading=u["heading"])
        if u.get("merged_into"):
            s.graph.edge(u["unit_id"], "merged_into", u["merged_into"])
        if u.get("related"):
            s.graph.edge(u["unit_id"], "conflicts_with" if u.get("hold_reason") == "conflict_of_authority" else "near_duplicate_of", u["related"])


def _classify(s, ws, ev, agent_dir):
    if ev["event"] != "units.tagged":
        return
    doc = _ws_json(ws, ev.get("pointer")) or {}
    tax = {}
    if agent_dir and os.path.isfile(os.path.join(agent_dir, "taxonomy.json")):
        with open(os.path.join(agent_dir, "taxonomy.json"), encoding="utf-8") as f:
            tax = {i["id"]: i for i in json.load(f)["intents"]}
    s.graph.clear_from(ev["item_key"] + "#", ["has_intent", "from_document"])
    for u in doc.get("units", []):
        t = u["tags"]
        s.knowledge.upsert_unit(u["unit_id"], type=t["type"], intent=t["intent"], kb=t.get("kb"), domain=t["domain"], audience=t["audience"],
                                plans=t["plans"], states=t["states"], plan_year=t.get("plan_year"), version_hash=ev.get("version_hash"))
        s.graph.edge(u["unit_id"], "has_intent", "intent:" + t["intent"], confidence=t.get("confidence"))
        s.graph.edge(u["unit_id"], "from_document", "doc:" + ev["item_key"])
        i = tax.get(t["intent"], {})
        s.graph.node("intent:" + t["intent"], "intent", kb=i.get("kb"), domain=i.get("domain"))
        if i.get("kb"):
            s.graph.edge("intent:" + t["intent"], "in_kb", "kb:" + i["kb"])
        for m in i.get("must_read") or []:
            s.graph.edge("intent:" + t["intent"], "must_read", "disclaimer:" + m)


def _readiness(s, ws, ev, _):
    if ev["event"] != "units.ready":
        return
    doc = _ws_json(ws, ev.get("pointer")) or {}
    s.knowledge.upsert_document(ev["item_key"], stage="readiness", status=f"ready {ev.get('ready', 0)} / not ready {ev.get('not_ready', 0)}",
                                version_hash=ev.get("version_hash"))
    for u in doc.get("units", []):
        r = u["readiness"]
        s.knowledge.upsert_unit(u["unit_id"], freshness=r["freshness"], review_by=r["review_by"], effective=r["effective"], ready=int(r["ready"]),
                                failed=r["failed"], requires_legal_regate=int(r["requires_legal_regate"]), version_hash=ev.get("version_hash"))


def _index(s, ws, ev, _):
    if ev["event"] == "units.promoted":
        s.knowledge.upsert_unit(ev["subject"], serving=1, approval_status="published")
        return
    if ev["event"] == "units.retired":
        for u in s.knowledge.units(ev["item_key"]):
            s.knowledge.upsert_unit(u["unit_id"], serving=0, approval_status="retired")
        return
    if ev["event"] != "units.indexed_staging":
        return
    manifest = _ws_json(ws, ev.get("pointer")) or {}
    chunks = _ws_json(ws, "index/staging/chunks.json") or {}
    s.vectors.delete_item(ev["item_key"], keep_serving=True)   # what is serving stays until a newer version is approved
    s.keyword.delete_prefix(ev["item_key"] + "#")
    per_unit = {}
    for cid in manifest.get("chunks", []):
        c = chunks.get(cid)
        if not c:
            continue
        meta = {k: c[k] for k in ("item_key", "unit_id", "version_hash", "kb", "intent", "audience", "lang", "title", "heading", "header", "text",
                                  "type", "domain", "plans", "states", "plan_year", "freshness", "effective", "requires_legal_regate")}
        if c.get("status") != "serving":   # an approved chunk re-sent at the same version keeps its serving row
            s.vectors.upsert(cid, c["vector"], MODEL_ID, "staging", **meta)
        s.keyword.upsert(cid, c["search_text"])
        per_unit[c["unit_id"]] = per_unit.get(c["unit_id"], 0) + 1
    for uid, n in per_unit.items():
        s.knowledge.upsert_unit(uid, indexed=1, chunks=n)
    s.knowledge.upsert_document(ev["item_key"], stage="embed-index", status=f"staging: {sum(per_unit.values())} chunk(s)",
                                version_hash=ev.get("version_hash"))
    s.cache.purge_item(ev["item_key"])


def _governance(s, ws, ev, _):
    status = {"governance.approved": "approved", "governance.changes_requested": "changes_requested", "governance.rejected": "rejected",
              "governance.retire_approved": "retire_approved", "governance.escalated": "escalated"}.get(ev["event"])
    if not status:
        return
    if ev.get("unit_id"):
        fields = {"approval_status": "scheduled" if status == "approved" and ev.get("scheduled") else status}
        if status == "approved":
            fields.update(approved_version=ev.get("version_hash"), approvers=ev.get("approvers"), publish_on=ev.get("publish_on"))
        s.knowledge.upsert_unit(ev["unit_id"], **fields)
    s.knowledge.upsert_document(ev["item_key"], stage="governance", status=status, version_hash=ev.get("version_hash"))


PROJECTORS = {"governance": _governance, "ingest": _ingest, "phi": _phi, "language": _language, "dedupe": _dedupe, "classify": _classify,
              "readiness": _readiness, "embed-index": _index}

__all__ = ["publish_run", "StorageError"]
