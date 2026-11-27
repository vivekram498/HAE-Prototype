#!/usr/bin/env python3
# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Governance agent (Step 4 of the production design): AI prepares the evidence, people decide.

Builds one review case per Ready unit and version (from units.indexed_staging events and the evidence in the storage layer),
routes it through the right gates, applies people's decisions from the inbox (written by ui_api.py or `decide`), publishes
governance.approved when every gate is approved, opens correction tickets, escalates overdue gates, and writes a UI-ready JSON
feed to ui_feed/. Standard-library Python 3.9+; nothing to install. No network, no LLM.

  python3 governance_agent.py                               # process new events and decisions; refresh the UI feed
  python3 governance_agent.py queue [--role legal] [--user U-LG1]
  python3 governance_agent.py show GC-1a2b3c4d
  python3 governance_agent.py decide GC-1a2b3c4d --gate knowledge_reviewer --user U-KR1 --decision approve
  python3 governance_agent.py decide GC-... --gate legal --user U-LG2 --decision approve --reauth
  python3 governance_agent.py decide GC-... --gate knowledge_reviewer --user U-KR1 --decision request_changes --reason-code wrong_fact --comment "Tier 2 is $12 from 2027"
  python3 governance_agent.py dashboard  |  verify-audit
"""
import argparse
import difflib
import hashlib
import json
import os
import re
import sys
import time
import uuid
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from agentkit.base import BaseAgent, safe  # noqa: E402
from agentkit.boundary import Boundary, BoundaryError, load_policy, now, verify_audit  # noqa: E402
from agentkit.text import numeric_facts, strip_md  # noqa: E402

GATE_TASK = {"knowledge_reviewer": "gate_knowledge_reviewer", "legal": "gate_legal", "clinical": "gate_clinical", "content_owner": "gate_content_owner"}


def open_storage(cfg, principal, data_dir=None):
    layer = os.path.normpath(os.path.join(HERE, cfg["storage_layer"]))
    if layer not in sys.path:
        sys.path.insert(0, layer)
    from storagekit import Storage
    return Storage(data_dir or cfg.get("storage_data") or os.path.join(layer, "data"), principal)


def to_date(s):
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s or "")
    return date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def add_business_days(d, n):
    while n:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


class GovernanceAgent(BaseAgent):
    zone = "governance"

    def __init__(self, boundary, cfg=None):
        super().__init__(boundary)
        cfg = cfg or {}
        self.cfg = cfg
        self.as_of = to_date(cfg.get("as_of") or "") or date.today()
        self.roster = boundary.read_reference("roster.json")["users"]
        self.users = {u["user_id"]: u for u in self.roster}
        self.cases = self._load(("knowledge_store", "cases.json"), {})
        self.state = self._load(("knowledge_store", "state.json"), {"inbox_offset": 0})
        self.inbox = os.path.normpath(os.path.join(HERE, cfg.get("inbox", "inbox")))
        self.ui_feed = os.path.normpath(os.path.join(HERE, cfg.get("ui_feed", "ui_feed")))
        self.guard = [re.compile(p) for p in self.g["input_guard_patterns"]]

    # ================================================================== reading evidence from the storage layer
    def events(self):
        self.b.use("events.read_upstream")
        out = {"indexed": {}, "ready": {}, "retire": {}, "promoted": [], "retired": []}
        for seq, ev in self.b.storage.bus.read():
            self._last_seq = max(getattr(self, "_last_seq", 0), seq)
            e = ev["event"]
            if e == "units.indexed_staging":
                out["indexed"][ev["item_key"]] = {**ev, "_seq": seq}
            elif e == "units.ready":
                out["ready"][ev["item_key"]] = ev
            elif e == "doc.retire_requested":
                out["retire"][ev["item_key"]] = ev
            elif e == "units.promoted":
                out["promoted"].append(ev)
            elif e == "units.retired":
                out["retired"].append(ev)
        return out

    def where_used(self, unit):
        self.b.use("graph.where_used")
        g, k = self.b.storage.graph, self.b.storage.knowledge
        same_intent = [u["unit_id"] for u in k.units(intent=unit["tags"]["intent"]) if u["unit_id"] != unit["unit_id"]]
        must_read = [n["node"].split(":", 1)[1] for n in g.neighbors("intent:" + unit["tags"]["intent"], "must_read")]
        merged = [n["node"] for n in g.neighbors(unit["unit_id"], "merged_into", direction="in")]
        conflicts = [n["node"] for n in g.neighbors(unit["unit_id"], "conflicts_with", direction="in")] + \
                    [n["node"] for n in g.neighbors(unit["unit_id"], "near_duplicate_of", direction="in")]
        return {"same_intent_units": same_intent[:10], "must_read_disclaimers": must_read, "merged_duplicates": merged,
                "related_held_units": conflicts}

    def retrieval_preview(self, unit):
        self.b.use("index.retrieval_preview")
        q = unit["heading"] or unit["tags"]["intent"]
        hits = [cid for _, cid in self.b.storage.keyword.search(q, 5)]
        rank = next((i for i, c in enumerate(hits, 1) if c.startswith(unit["unit_id"] + "~")), None)
        return {"query": q, "top_results": hits, "rank_of_this_unit": rank}

    # ================================================================== cases
    def previous_approved(self, unit_id):
        done = [c for c in self.cases.values() if c["unit_id"] == unit_id and c["status"] in ("approved", "scheduled", "published")]
        return max(done, key=lambda c: c["opened"]) if done else None

    def route(self, unit, kind):
        self.b.use("case.route")
        t, r = unit.get("tags", {}), unit.get("readiness", {})
        if kind == "retire":
            gates = ["knowledge_reviewer", "content_owner"]
        else:
            gates = ["knowledge_reviewer"]
            if t.get("type") == "verbatim" or t.get("domain") == "legal" or r.get("requires_legal_regate"):
                gates.append("legal")
            if t.get("domain") == "clinical":
                gates.append("clinical")
        eff = to_date(r.get("effective"))
        high = r.get("requires_legal_regate") or r.get("freshness") == "Due soon" or (eff and eff <= self.as_of + timedelta(days=30))
        return gates, ("high" if high else "normal")

    def assign(self, role, exclude_names, exclude_users):
        candidates = [u for u in self.roster if role in u["roles"] and u["name"] not in exclude_names and u["user_id"] not in exclude_users]
        if not candidates:
            return None
        load = {}
        for c in self.cases.values():
            for g in c["gates"]:
                if g["status"] in ("pending", "waiting") and g.get("assignee"):
                    load[g["assignee"]] = load.get(g["assignee"], 0) + 1
        return min(candidates, key=lambda u: (load.get(u["user_id"], 0), u["user_id"]))["user_id"]

    def open_case(self, kind, unit, doc, ev):
        self.b.use("case.assemble")
        version = ev["version_hash"]
        case_id = "GC-" + hashlib.sha256(f"{kind}|{unit['unit_id']}|{version}".encode()).hexdigest()[:8]
        if case_id in self.cases:
            c = self.cases[case_id]   # same version re-sent (tags corrected, hold settled): the open case shows the current tags
            if c["status"] in ("open", "escalated") and kind == "publish" and c["package"]["tags"] != unit.get("tags", {}):
                c["package"]["tags"] = unit.get("tags", {})
                c["package"]["evidence"]["classification"] = {k: unit.get("tags", {}).get(k) for k in ("confidence", "method")}
                c["package"]["summary"] = self.summary(kind, unit, c["package"], [g["gate"] for g in c["gates"]])
                self.outcome("case_refreshed", case_id)
            return None
        for c in self.cases.values():   # a newer version supersedes an open case for the same unit
            if c["unit_id"] == unit["unit_id"] and c["status"] in ("open", "escalated", "changes_requested") and c["version_hash"] != version:
                c["status"] = "superseded"
                self.outcome("superseded", c["case_id"])
        gates, priority = self.route(unit, kind)
        editors = sorted({n for n in (doc.get("owner"), (doc.get("metadata") or {}).get("modified_by")) if n})
        prev = self.previous_approved(unit["unit_id"])
        text = unit.get("text", "")
        diff = list(difflib.unified_diff(strip_md(prev["package"]["unit"]["text"]).split(". ") if prev else [], strip_md(text).split(". "),
                                         "approved", "proposed", lineterm="", n=0)) if prev else []
        r, t = unit.get("readiness", {}), unit.get("tags", {})
        change = r.get("change") or ({"removed": sorted(numeric_facts(prev["package"]["unit"]["text"]) - numeric_facts(text)),
                                       "added": sorted(numeric_facts(text) - numeric_facts(prev["package"]["unit"]["text"]))} if prev else None)
        package = {
            "unit": {"unit_id": unit["unit_id"], "heading": unit.get("heading"), "text": text, "lang": unit.get("lang"),
                     "version_hash": version, "text_sha256": hashlib.sha256(text.encode()).hexdigest()},
            "tags": t, "source": {"system": ev.get("source") or doc.get("source"), "item_id": doc.get("source_item_id"),
                                  "title": doc.get("title"), "owner": doc.get("owner"), "modified": doc.get("modified"),
                                  "link": (doc.get("metadata") or {}).get("url")},
            "previous_approved": {"case_id": prev["case_id"], "version_hash": prev["version_hash"]} if prev else None,
            "diff": diff, "change": change,
            "evidence": {"readiness": r, "dedupe_status": unit.get("status"), "provenance": unit.get("provenance"),
                         "language_pair": unit.get("pair"), "pair_status": unit.get("pair_status"), "parity": doc.get("parity"),
                         "classification": {k: t.get(k) for k in ("confidence", "method")}},
            "where_used": self.where_used(unit) if kind == "publish" else {},
            "retrieval_preview": self.retrieval_preview(unit) if kind == "publish" else {},
        }
        package["summary"] = self.summary(kind, unit, package, gates)
        case = {"case_id": case_id, "kind": kind, "item_key": doc.get("item_key") or ev["item_key"], "unit_id": unit["unit_id"], "version_hash": version,
                "title": doc.get("title"), "heading": unit.get("heading"), "editors": editors, "opened": now(), "status": "open",
                "priority": priority, "publish_on": None, "approvers": [], "history": [], "package": package, "gates": []}
        for i, role in enumerate(gates):
            case["gates"].append({"gate": role, "status": "pending" if i == 0 else "waiting", "assignee": None, "due": None,
                                  "decided_by": None, "decision": None, "reason_code": None, "signature": None, "task_id": None, "sla_escalated": False})
        self.cases[case_id] = case
        self.activate(case)
        self.outcome(f"case_opened_{kind}", case_id)
        if not self.dry_run:
            self.b.audit("case_opened", case_id=case_id, unit_id=unit["unit_id"], version_hash=version, gates=gates, priority=priority, outcome="open")
        return case_id

    def summary(self, kind, unit, p, gates):
        t, r = unit.get("tags", {}), unit.get("readiness", {})
        if kind == "retire":
            return {"label": "Template summary (not AI-generated)", "text": f"Retire {p['source']['title']}: the source marked it {unit.get('state')}. "
                    "Check nothing still depends on it, then the content owner confirms.", "check": ["where used", "replacement exists"]}
        ch = p["change"]
        change = ("new unit" if not p["previous_approved"] else
                  f"numbers changed: removed {', '.join(ch['removed']) or 'none'}, added {', '.join(ch['added']) or 'none'}" if ch and not ch.get("wording_only")
                  else "wording only")
        check = ["accuracy against the source", "type, intent, audience and plans"]
        if "legal" in gates:
            check.append("verbatim wording is exactly as Legal approved (EN and ES)")
        if "clinical" in gates:
            check.append("clinical accuracy and safe wording")
        if p["where_used"].get("must_read_disclaimers"):
            check.append("must-read disclaimers: " + ", ".join(p["where_used"]["must_read_disclaimers"]))
        return {"label": "Template summary (not AI-generated)",
                "text": f"{t.get('type', 'unit').replace('_', ' ').capitalize()} for {t.get('intent')} ({t.get('audience')}; plans {', '.join(t.get('plans') or [])}). "
                        f"Change: {change}. Freshness: {r.get('freshness')}{'; effective ' + r['effective'] if r.get('effective') else ''}.",
                "check": check}

    def activate(self, case):
        """Give every newly actionable gate an assignee, a due date and a task."""
        decided = {g["decided_by"] for g in case["gates"] if g["decided_by"]}
        assigned = {g["assignee"] for g in case["gates"] if g["assignee"]}
        for g in case["gates"]:
            if g["status"] == "pending" and not g["assignee"]:
                g["assignee"] = self.assign(g["gate"], set(case["editors"]), decided | assigned)
                g["due"] = str(add_business_days(self.as_of, int(self.g["sla_business_days"])))
                if not self.dry_run:
                    g["task_id"], _ = self.task(case["case_id"], GATE_TASK[g["gate"]], case["item_key"])
                assigned.add(g["assignee"])

    # ================================================================== people's decisions
    def read_inbox(self):
        path = os.path.join(self.inbox, "decisions.jsonl")
        if not os.path.isfile(path):
            return []
        with open(path, encoding="utf-8") as f:
            lines = [json.loads(l) for l in f if l.strip()]
        new = lines[self.state["inbox_offset"]:]
        if not self.dry_run:
            self.state["inbox_offset"] = len(lines)
        return new

    def validate(self, d):
        self.b.use("decision.validate")
        case = self.cases.get(d.get("case_id"))
        if not case:
            return None, None, "unknown case"
        if case["status"] not in ("open", "escalated"):
            return case, None, f"case is {case['status']}"
        gate = next((g for g in case["gates"] if g["gate"] == d.get("gate")), None)
        if not gate:
            return case, None, f"this case has no {d.get('gate')} gate"
        user = self.users.get(d.get("user_id"))
        if not user:
            return case, gate, "unknown user"
        if gate["gate"] not in user["roles"]:
            return case, gate, f"{user['user_id']} does not hold the {gate['gate']} role"
        if user["name"] in case["editors"]:
            return case, gate, "maker-checker: the author or last editor cannot decide"
        if any(g["decided_by"] == user["user_id"] for g in case["gates"] if g is not gate):
            return case, gate, "one person cannot hold two gates on the same case"
        if gate["status"] == "waiting":
            return case, gate, f"gate order: {self.g['first_gate']} must approve first"
        if gate["status"] != "pending":
            return case, gate, f"gate already {gate['status']}"
        if d.get("decision") not in self.g["decisions"]:
            return case, gate, "unknown decision"
        if d["decision"] in ("request_changes", "reject") and d.get("reason_code") not in self.g["reason_codes"]:
            return case, gate, "a reason code is required"
        if d["decision"] == "approve" and gate["gate"] in self.g["signature_required_for"] and not d.get("reauth"):
            return case, gate, "re-authentication is required to sign"
        if d.get("comment") and any(p.search(d["comment"]) for p in self.guard):
            return case, gate, "input guard: the comment looks like PHI or personal information"
        return case, gate, None

    def apply(self, d):
        case, gate, problem = self.validate(d)
        result = {"decision_id": d.get("decision_id"), "case_id": d.get("case_id"), "ts": now(), "status": "refused" if problem else "accepted",
                  "reason": problem}
        if problem:
            self.outcome("decision_refused", d.get("decision_id") or "?")
            if not self.dry_run:
                self.b.audit("decision_refused", decision_id=d.get("decision_id"), case_id=d.get("case_id"), gate=d.get("gate"),
                             user_id=d.get("user_id"), reason=problem.split(":")[0], outcome="refused")
            return result
        self.b.use("decision.apply")
        sig = None
        if d["decision"] == "approve" and gate["gate"] in self.g["signature_required_for"]:
            sig = hashlib.sha256(f"{case['case_id']}|{case['version_hash']}|{case['package']['unit']['text_sha256']}|{d['user_id']}|{result['ts']}".encode()).hexdigest()
        gate.update(decided_by=d["user_id"], decision=d["decision"], reason_code=d.get("reason_code"), signature=sig, decided_at=result["ts"])
        case["history"].append({"decision_id": d.get("decision_id"), "gate": gate["gate"], "user_id": d["user_id"], "decision": d["decision"],
                                "reason_code": d.get("reason_code"), "comment": d.get("comment"), "signed": bool(sig), "ts": result["ts"]})
        self.outcome(f"decision_{d['decision']}", case["case_id"])
        self.b.audit("decision", decision_id=d.get("decision_id"), case_id=case["case_id"], gate=gate["gate"], user_id=d["user_id"],
                     decision=d["decision"], reason_code=d.get("reason_code"), signature=sig, version_hash=case["version_hash"], outcome="accepted")
        base = {"case_id": case["case_id"], "unit_id": case["unit_id"], "version_hash": case["version_hash"]}
        if d["decision"] == "approve":
            gate["status"] = "approved"
            if gate["gate"] == self.g["first_gate"]:
                for g in case["gates"]:
                    if g["status"] == "waiting":
                        g["status"] = "pending"
                self.activate(case)
            if all(g["status"] == "approved" for g in case["gates"]):
                self.finish_approved(case)
        elif d["decision"] == "request_changes":
            gate["status"] = "changes_requested"
            case["status"] = "changes_requested"
            ticket = self.ticket(case, d)
            self.task(case["case_id"], "changes_requested", case["item_key"])
            self.emit("governance.changes_requested", case["item_key"], reason_code=d["reason_code"], ticket_id=ticket, **base)
        elif d["decision"] == "reject":
            gate["status"] = "rejected"
            case["status"] = "rejected"
            self.emit("governance.rejected", case["item_key"], reason_code=d["reason_code"], **base)
        elif d["decision"] == "escalate":
            case["status"] = "escalated"
            gate.update(decided_by=None, decision=None)   # still pending: escalation adds Knowledge Ops, it doesn't decide
            self.task(case["case_id"], "escalated", case["item_key"])
            self.emit("governance.escalated", case["item_key"], **base)
        return result

    def finish_approved(self, case):
        case["approvers"] = [g["decided_by"] for g in case["gates"]]
        if case["kind"] == "retire":
            case["status"] = "retire_approved"
            self.emit("governance.retire_approved", case["item_key"], case_id=case["case_id"], approvers=case["approvers"])
            return
        eff = to_date(case["package"]["evidence"]["readiness"].get("effective"))
        publish_on = max(eff, self.as_of) if eff else self.as_of
        case["publish_on"] = str(publish_on)
        case["status"] = "scheduled" if publish_on > self.as_of else "approved"
        self.emit("governance.approved", case["item_key"], case_id=case["case_id"], unit_id=case["unit_id"], version_hash=case["version_hash"],
                  publish_on=case["publish_on"], scheduled=case["status"] == "scheduled", approvers=case["approvers"],
                  gates=[g["gate"] for g in case["gates"]])
        self.outcome("approved" if case["status"] == "approved" else "scheduled", case["case_id"])

    def ticket(self, case, d):
        """Correction ticket for the source owner (Step 4, section 8): the answer engine never writes back to the source."""
        self.b.use("ticket.open")
        tid = "CT-" + uuid.uuid4().hex[:8]
        src = case["package"]["source"]
        rec = {"ticket_id": tid, "opened": now(), "case_id": case["case_id"], "item_key": case["item_key"], "source_system": src["system"],
               "source_item_id": src["item_id"], "link": src["link"], "pulled_version": case["version_hash"], "unit_id": case["unit_id"],
               "reason_code": d["reason_code"], "requested_change": d.get("comment"), "requested_by": d["user_id"],
               "assignee": src["owner"] or "Knowledge Ops", "due": str(add_business_days(self.as_of, 5)), "status": "open"}
        os.makedirs(self.b.ws_path("tickets"), exist_ok=True)
        with open(self.b.ws_path("tickets", "tickets.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self.b.audit("ticket_opened", ticket_id=tid, case_id=case["case_id"], reason_code=d["reason_code"], outcome="open")
        return tid

    def sla(self):
        for case in self.cases.values():
            if case["status"] not in ("open", "escalated"):
                continue
            for g in case["gates"]:
                if g["status"] == "pending" and g["due"] and to_date(g["due"]) < self.as_of and not g["sla_escalated"]:
                    g["sla_escalated"] = True
                    self.outcome("sla_breach", case["case_id"])
                    if not self.dry_run:
                        self.task(case["case_id"], "sla_breach", case["item_key"])

    # ================================================================== run
    def run(self):
        started = now()
        self.b.audit("run_started", run_id=self.run_id, dry_run=self.dry_run)
        ev = self.events()
        for key, e in ev["indexed"].items():
            prev = self.store.get(key, {})
            # unchanged unless the source changed or a person settled a hold upstream (a newer event for the same version)
            if prev.get("version_hash") == e["version_hash"] and e["_seq"] <= prev.get("seq", e["_seq"]):
                self.outcome("unchanged", key)
                continue
            ready_ev = ev["ready"].get(key)
            if not ready_ev or e.get("indexed", 0) == 0:
                self.outcome("nothing_to_review", key)
                self.store[key] = {"version_hash": e["version_hash"], "status": "done", "seq": e["_seq"]}
                continue
            self.b.use("ready.read")
            doc = json.loads(self.b.read_object(ready_ev["pointer"]).decode("utf-8"))
            for unit in doc["units"]:
                if unit["readiness"]["ready"]:
                    self.open_case("publish", unit, doc, e)
            self.store[key] = {"version_hash": e["version_hash"], "status": "done", "seq": e["_seq"]}
        for key, e in ev["retire"].items():
            if self.store.get("retire:" + key):
                continue
            stub = {"unit_id": key + "#retire", "heading": "Retire " + key, "text": "", "state": e.get("reason", ""), "tags": {}, "readiness": {}}
            self.open_case("retire", stub, {"item_key": key, "title": key, "source": e.get("source"), "source_item_id": e.get("source_item_id")},
                           {**e, "version_hash": e.get("version_hash") or "retire"})
            self.store["retire:" + key] = {"status": "done"}
        for p in ev["promoted"]:
            for c in self.cases.values():
                if c["unit_id"] == p.get("subject") and c["version_hash"] == p.get("version_hash") and c["status"] in ("approved", "scheduled"):
                    c["status"] = "published"
                    self.outcome("published", c["case_id"])
        for r in ev["retired"]:
            for c in self.cases.values():
                if c["item_key"] == r["item_key"] and c["kind"] == "retire" and c["status"] == "retire_approved":
                    c["status"] = "retired"
        results = [self.apply(d) for d in self.read_inbox()]
        self.sla()
        counts = {k: len(v) for k, v in sorted(self.outcomes.items())}
        if self.dry_run:
            return counts
        if results:
            with open(self.b.ws_path("inbox_results.jsonl"), "a", encoding="utf-8") as f:
                for r in results:
                    f.write(json.dumps(r) + "\n")
        self.b.use("storage.publish")
        for c in self.cases.values():   # review packages (with their current status) go to the storage layer's governance zone
            body = {k: v for k, v in c.items() if not k.startswith("_")}
            digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
            if c.get("_saved") != digest:
                key = self.save({"source": "cases", "source_item_id": c["case_id"], "version_hash": c["version_hash"]}, body)
                with open(self.b.ws_path(key), "rb") as f:
                    self.b.storage.objects.put(key, f.read(), "application/json")
                c["_saved"] = digest
        self.b.use("update_store")
        self.b.write(("knowledge_store", "cases.json"), json.dumps(self.cases, indent=1, ensure_ascii=False).encode("utf-8"))
        self.b.write(("knowledge_store", "state.json"), json.dumps(self.state).encode())
        self.b.write(("knowledge_store", "items.json"), json.dumps(self.store, indent=1).encode())
        self.export_ui(results)
        report = {"run_id": self.run_id, "dry_run": False, "started": started, "finished": now(), "counts": counts,
                  "items": {k: sorted(set(v)) for k, v in self.outcomes.items()}}
        self.b.write(("reports", f"run-{self.run_id}.json"), json.dumps(self.b.clean_record(report), indent=2).encode())
        self.b.audit("run_finished", run_id=self.run_id, counts=counts)
        self.publish()
        if getattr(self, "_last_seq", 0):
            for producer in self.b.storage.p["consume_from"]:
                self.b.storage.bus.commit(producer, self._last_seq)
        return counts

    # ================================================================== UI feed (pushed for the web UI)
    def queue_rows(self, role=None, user=None):
        rows = []
        for c in self.cases.values():
            pending = [g for g in c["gates"] if g["status"] == "pending"]
            if role and not any(g["gate"] == role for g in pending):
                continue
            if user and not any(g["assignee"] == user for g in pending):
                continue
            rows.append({"case_id": c["case_id"], "kind": c["kind"], "status": c["status"], "priority": c["priority"], "title": c["title"],
                         "heading": c["heading"], "item_key": c["item_key"], "unit_id": c["unit_id"], "opened": c["opened"],
                         "gates": [{k: g[k] for k in ("gate", "status", "assignee", "due", "decided_by")} for g in c["gates"]],
                         "overdue": any(g["status"] == "pending" and g["due"] and to_date(g["due"]) < self.as_of for g in c["gates"]),
                         "publish_on": c["publish_on"]})
        order = {"open": 0, "escalated": 0, "changes_requested": 1, "scheduled": 2, "approved": 2, "published": 3}
        return sorted(rows, key=lambda r: (order.get(r["status"], 4), r["priority"] != "high", r["opened"], r["case_id"]))

    def dashboard(self):
        by_status, pending_by_gate, rejections, durations = {}, {}, {}, []
        for c in self.cases.values():
            by_status[c["status"]] = by_status.get(c["status"], 0) + 1
            for g in c["gates"]:
                if g["status"] == "pending":
                    pending_by_gate[g["gate"]] = pending_by_gate.get(g["gate"], 0) + 1
            for h in c["history"]:
                if h["decision"] in ("reject", "request_changes"):
                    rejections[h["reason_code"]] = rejections.get(h["reason_code"], 0) + 1
            if c["status"] in ("approved", "scheduled", "published") and c["history"]:
                t0 = datetime.strptime(c["opened"], "%Y-%m-%dT%H:%M:%SZ")
                t1 = datetime.strptime(c["history"][-1]["ts"], "%Y-%m-%dT%H:%M:%SZ")
                durations.append((t1 - t0).total_seconds() / 3600)
        durations.sort()
        overdue = sum(1 for r in self.queue_rows() if r["overdue"])
        return {"as_of": str(self.as_of), "cases_by_status": by_status, "pending_by_gate": pending_by_gate, "overdue_cases": overdue,
                "median_hours_to_approve": round(durations[len(durations) // 2], 2) if durations else None,
                "rejections_by_reason": rejections,
                "scheduled": sorted([{"case_id": c["case_id"], "title": c["title"], "publish_on": c["publish_on"]}
                                     for c in self.cases.values() if c["status"] == "scheduled"], key=lambda x: x["publish_on"])}

    def export_ui(self, results):
        self.b.use("ui.export")
        os.makedirs(os.path.join(self.ui_feed, "cases"), exist_ok=True)

        def w(name, obj):
            tmp = os.path.join(self.ui_feed, name + ".tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(obj, f, indent=1, ensure_ascii=False)
            os.replace(tmp, os.path.join(self.ui_feed, name))
        for c in self.cases.values():
            w(os.path.join("cases", c["case_id"] + ".json"), {k: v for k, v in c.items() if not k.startswith("_")})
        w("queue.json", self.queue_rows())
        w("dashboard.json", self.dashboard())
        w("roster.json", [{"user_id": u["user_id"], "name": u["name"], "roles": u["roles"]} for u in self.roster])
        w("decision_contract.json", {"post_to": "/api/decisions", "fields": {
            "case_id": "required", "gate": "one of " + ", ".join(self.g["gate_order"]), "user_id": "required (from roster)",
            "decision": "one of " + ", ".join(self.g["decisions"]), "reason_code": "required for request_changes and reject: " + ", ".join(self.g["reason_codes"]),
            "comment": "optional; refused if it looks like PHI", "reauth": "true required for legal and clinical approvals"}})
        recent = []
        rp = self.b.ws_path("inbox_results.jsonl")
        if os.path.isfile(rp):
            with open(rp, encoding="utf-8") as f:
                recent = [json.loads(l) for l in f if l.strip()][-100:]
        w("decision_results.json", recent)
        w("meta.json", {"schema_version": 1, "generated_at": now(), "as_of": str(self.as_of), "run_id": self.run_id, "cases": len(self.cases)})


# ====================================================================== command line
def make_agent(cfg, storage_dir=None, workspace=None, dry_run=False):
    ws = os.path.normpath(os.path.join(HERE, workspace or cfg["workspace"]))
    return GovernanceAgent(Boundary(HERE, open_storage(cfg, "governance", storage_dir), ws, dry_run=dry_run), cfg)


def append_decision(cfg, d):
    """Append a decision to the inbox (what ui_api.py does for the web UI). The governance agent validates and applies it."""
    inbox = os.path.normpath(os.path.join(HERE, cfg.get("inbox", "inbox")))
    os.makedirs(inbox, exist_ok=True)
    d = {"decision_id": "D-" + uuid.uuid4().hex[:10], "submitted": now(), **d}
    with open(os.path.join(inbox, "decisions.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(d, ensure_ascii=False) + "\n")
    return d["decision_id"]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Governance agent")
    ap.add_argument("command", nargs="?", default="run", choices=["run", "queue", "show", "decide", "dashboard", "verify-audit"])
    ap.add_argument("case", nargs="?")
    ap.add_argument("--role")
    ap.add_argument("--user")
    ap.add_argument("--gate")
    ap.add_argument("--decision")
    ap.add_argument("--reason-code")
    ap.add_argument("--comment")
    ap.add_argument("--reauth", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--storage")
    a = ap.parse_args(argv)
    with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    if a.command == "verify-audit":
        ok, n, bad = verify_audit(os.path.join(HERE, cfg["workspace"], "audit", "audit.jsonl"))
        print(f"audit log: {n} entries, chain {'OK' if ok else f'BROKEN at seq {bad}'}")
        return 0 if ok else 1
    try:
        if a.command == "decide":
            if not (a.case and a.gate and a.user and a.decision):
                raise BoundaryError("decide needs CASE_ID --gate --user --decision")
            did = append_decision(cfg, {"case_id": a.case, "gate": a.gate, "user_id": a.user, "decision": a.decision,
                                        "reason_code": a.reason_code, "comment": a.comment, "reauth": a.reauth, "channel": "cli"})
            agent = make_agent(cfg, a.storage)
            agent.run()
            with open(agent.b.ws_path("inbox_results.jsonl"), encoding="utf-8") as f:
                res = [r for r in (json.loads(l) for l in f if l.strip()) if r.get("decision_id") == did][-1]
            print(f"{did}: {res['status']}" + (f" ({res['reason']})" if res["reason"] else ""))
            c = agent.cases.get(a.case)
            if c:
                print(f"{a.case} is now {c['status']}: " + ", ".join(f"{g['gate']}={g['status']}" for g in c["gates"]))
            return 0 if res["status"] == "accepted" else 3
        agent = make_agent(cfg, a.storage, dry_run=a.dry_run)
        if a.command == "run":
            counts = agent.run()
            print(f"run {agent.run_id}{' · DRY RUN' if a.dry_run else ''}")
            for k, v in counts.items():
                print(f"  {k:<30} {v}")
            print(f"  UI feed: {os.path.relpath(agent.ui_feed, os.getcwd())}/ ({len(agent.cases)} cases)")
        elif a.command == "queue":
            for r in agent.queue_rows(a.role, a.user):
                gates = " → ".join(f"{g['gate']}:{g['status']}{'@' + g['assignee'] if g['assignee'] and g['status'] == 'pending' else ''}" for g in r["gates"])
                print(f"{r['case_id']}  {r['status']:<17} {r['priority']:<6} {(r['heading'] or '')[:40]:<40} {gates}{'  OVERDUE' if r['overdue'] else ''}")
        elif a.command == "show":
            c = agent.cases.get(a.case)
            if not c:
                print("no such case")
                return 1
            p = c["package"]
            print(f"{c['case_id']} · {c['kind']} · {c['status']} · priority {c['priority']}\n{c['title']} › {c['heading']}  ({c['unit_id']})")
            print(f"\n{p['summary']['label']}: {p['summary']['text']}\nCheck: " + "; ".join(p["summary"]["check"]))
            print(f"\nSource: {p['source']['system']} {p['source']['item_id']} · owner {p['source']['owner']} · {p['source']['link']}")
            print(f"\n--- What will go live (version {c['version_hash'][:12]}) ---\n{p['unit']['text']}\n---")
            if p["diff"]:
                print("Diff vs last approved:\n" + "\n".join(p["diff"]))
            print("\nGates: " + " → ".join(f"{g['gate']} [{g['status']}] assignee {g['assignee']} due {g['due']}" for g in c["gates"]))
            for h in c["history"]:
                print(f"  {h['ts']} {h['user_id']} {h['gate']}: {h['decision']} {h['reason_code'] or ''}{' (signed)' if h['signed'] else ''}")
        elif a.command == "dashboard":
            print(json.dumps(agent.dashboard(), indent=2))
    except BoundaryError as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
