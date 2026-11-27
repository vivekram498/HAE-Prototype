#!/usr/bin/env python3
# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""PHI scan & scrub agent (Job 2 / Agent 2, the Privacy agent, of the production design).

Consumes doc.normalized events from the ingest agent's outbox, reads the normalised documents they point to (read-only),
masks PHI, holds anything uncertain for a privacy reviewer, writes the scrubbed zone and emits doc.scrubbed for job 3.
Works only within constitution.md, skills.md and guardrails.md. Standard-library Python 3.9+; nothing to install.

  python3 phi_agent.py                                   # process new doc.normalized events
  python3 phi_agent.py --dry-run                         # show what would happen, write nothing
  python3 phi_agent.py --review                          # privacy reviewer: show held documents and their findings
  python3 phi_agent.py --resolve KEY --decision mask --reviewer R123   # record a decision (mask | not_phi)
  python3 phi_agent.py --verify-audit
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from philib.boundary import Boundary, BoundaryError, now, verify_audit  # noqa: E402
from philib.detectors import context_check, detect, mask, scan  # noqa: E402


def open_storage(cfg, principal, data_dir=None):
    """The shared storage layer (../../Storage Layer): standard library only, created on first use."""
    layer = os.path.normpath(os.path.join(HERE, cfg["storage_layer"]))
    if layer not in sys.path:
        sys.path.insert(0, layer)
    from storagekit import Storage
    return Storage(data_dir or cfg.get("storage_data") or os.path.join(layer, "data"), principal)



def safe(key):
    return key.replace(":", "__").replace("/", "__").replace(" ", "_")


def count_by_type(findings):
    out = {}
    for f in findings:
        out[f.type] = out.get(f.type, 0) + 1
    return dict(sorted(out.items()))


class PhiAgent:
    def __init__(self, boundary):
        self.b = boundary
        self.g = boundary.guardrails
        self.store = self._load_ws(("knowledge_store", "items.json"), {})
        self.decisions = self._load_ws(("knowledge_store", "review_decisions.json"), {})
        self.run_id = time.strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
        self.outcomes = {}

    def _load_ws(self, parts, default):
        p = self.b.ws_path(*parts)
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        return default

    def _outcome(self, k, key):
        self.outcomes.setdefault(k, []).append(key)

    # ------------------------------------------------------------------ upstream
    def upstream_events(self):
        """doc.normalized events from the storage layer's event bus (producer: the ingest agent)."""
        self.b.use("events.read_upstream")
        latest, ignored = {}, {}
        for seq, ev in self.b.storage.bus.read():
            self._last_seq = max(getattr(self, "_last_seq", 0), seq)
            if ev["event"] in self.b.constitution["consumes"]:
                latest[ev["item_key"]] = (seq, ev)  # later events for the same item supersede earlier ones
            else:
                ignored[ev["event"]] = ignored.get(ev["event"], 0) + 1
        return [v for v in sorted(latest.values(), key=lambda x: x[0])], ignored

    def read_normalized(self, ev):
        """The normalised document and its Markdown, from the storage layer's 'normalized' zone."""
        self.b.use("normalized.read")
        doc = json.loads(self.b.read_object(ev["pointer_normalized"]).decode("utf-8"))
        md = self.b.read_object(doc["pointer_markdown"]).decode("utf-8")
        return doc, md

    # ------------------------------------------------------------------ hand-offs
    def _task(self, key, reason):
        self.b.use("open_human_task")
        role = self.b.assignee_for(reason)
        task_id = "T-" + uuid.uuid4().hex[:10]
        self.b.append_jsonl(("tasks", "human_tasks.jsonl"), {"task_id": task_id, "ts": now(), "run_id": self.run_id,
                                                             "item_key": key, "reason": reason, "assignee_role": role})
        return task_id, role

    def _hold(self, ev, reason, high, low, skill="hold"):
        self.b.use(skill)
        key = ev["item_key"]
        task_id, role = self._task(key, reason)
        note = {"item_key": key, "source": ev["source"], "source_item_id": ev["source_item_id"], "version_hash": ev["version_hash"],
                "reason": reason, "phi_counts": count_by_type(high), "low_confidence": count_by_type(low),
                "pointer_normalized": ev.get("pointer_normalized"), "task_id": task_id, "ts": now(), "run_id": self.run_id}
        self.b.write(("held", safe(key) + ".json"), json.dumps(self.b.clean_record(note), indent=2).encode())
        self.b.use("emit_event")
        self.b.append_jsonl(("events", "outbox.jsonl"), {"event": "doc.held" if skill == "hold" else "doc.quarantined", "ts": now(),
                            "run_id": self.run_id, "item_key": key, "source": ev["source"], "source_item_id": ev["source_item_id"],
                            "version_hash": ev["version_hash"], "reason": reason, "task_id": task_id})
        self.b.audit("held" if skill == "hold" else "quarantined", item_key=key, version_hash=ev["version_hash"], reason=reason,
                     task_id=task_id, assignee_role=role, phi_counts=count_by_type(high), low_confidence=count_by_type(low),
                     outcome="held")
        self.store[key] = {"status": "held", "reason": reason, "version_hash": ev["version_hash"], "task_id": task_id,
                           "last_run": self.run_id}

    # ------------------------------------------------------------------ one document
    def handle(self, seq, ev, dry_run):
        key, vh = ev["item_key"], ev["version_hash"]
        prev = self.store.get(key, {})
        decision = self.decisions.get(key, {})
        decision = decision.get("decision") if decision.get("version_hash") == vh else None
        if prev.get("version_hash") == vh and prev.get("status") == "scrubbed":
            self._outcome("unchanged", key)
            return
        if prev.get("version_hash") == vh and prev.get("status") == "held" and not decision:
            self._outcome("still_held", key)
            return
        try:
            doc, md = self.read_normalized(ev)
        except Exception as e:  # noqa: BLE001 - a missing or unreadable upstream object quarantines only this document
            if not isinstance(e, (BoundaryError, OSError, ValueError, KeyError)) and type(e).__name__ != "StorageError":
                raise
            self._outcome("quarantined_upstream_missing", key)
            if not dry_run:
                self._hold(ev, "upstream_missing", [], [], skill="quarantine")
            return

        thr = float(self.g["confidence_threshold"])
        self.b.use("phi.scan")
        self.b.use("phi.context_check")
        high, low = detect(md, thr, tuple(self.g["not_phi"]))
        title_high, title_low = detect(doc["title"], thr, tuple(self.g["not_phi"]))
        if (low or title_low) and decision is None:
            self._outcome("held_low_confidence", key)
            if not dry_run:
                self._hold(ev, "phi_low_confidence", high + title_high, low + title_low)
            return
        to_mask = high + (low if decision == "mask" else [])
        title_mask = title_high + (title_low if decision == "mask" else [])

        self.b.use("phi.mask")
        tokens = self.g["mask_tokens"]
        masked = mask(md, to_mask, tokens)
        masked = masked.replace("zone: normalised (restricted, may contain PHI until job 2)", "zone: scrubbed (PHI-free)")
        title = mask(doc["title"], title_mask, tokens)

        self.b.use("phi.residual_scan")
        residual_high, _ = detect(masked, thr, tuple(self.g["not_phi"]))
        if decision == "not_phi":  # findings the reviewer released are expected to remain
            released = {(f.type, f.value(md)) for f in low}
            residual_high = [f for f in residual_high if (f.type, f.value(masked)) not in released]
        if residual_high and self.g["block_on_residual"]:
            self._outcome("held_residual", key)
            if not dry_run:
                self._hold(ev, "residual_phi", residual_high, [])
            return

        self._outcome("scrubbed", key)
        if dry_run:
            return
        # per-section counts and hashes (types only, never values)
        sections = []
        marks = [(m.start(), m.group(1)) for m in re.finditer(r"<!-- section (s\d+) -->", masked)] + [(len(masked), None)]
        src_marks = [(m.start(), m.group(1)) for m in re.finditer(r"<!-- section (s\d+) -->", md)] + [(len(md), None)]
        for i, (pos, sid) in enumerate(marks[:-1]):
            body = masked[pos:marks[i + 1][0]]
            s0, s1 = src_marks[i][0], src_marks[i + 1][0]
            in_sec = [f for f in to_mask if s0 <= f.start < s1]
            heading = re.search(r"^## (.*)$", body, re.M)
            sections.append({"id": sid, "heading": heading.group(1) if heading else "", "chars": len(body),
                             "sha256": hashlib.sha256(body.encode()).hexdigest(), "phi_counts": count_by_type(in_sec)})

        self.b.use("save_scrubbed")
        base = ("scrubbed", ev["source"], safe(ev["source_item_id"]))
        p_md = self.b.write(base + (vh[:16] + ".md",), masked.encode("utf-8"))
        out = {k: v for k, v in doc.items() if k not in ("pointer_raw", "pointer_markdown", "sections", "status", "run_id", "normalized_at", "title")}
        out.update({"title": title, "zone": "scrubbed (PHI-free)", "pointer_markdown": p_md, "pointer_normalized_upstream": ev["pointer_normalized"],
                    "sections": sections, "status": "scrubbed", "scrubbed_at": now(), "run_id": self.run_id,
                    "phi_report": {"masked": count_by_type(to_mask + title_mask), "total_masked": len(to_mask) + len(title_mask),
                                   "low_confidence_reviewed": len(low) + len(title_low), "review_decision": decision,
                                   "residual_findings": 0, "detector": "pattern+context (prototype)",
                                   "threshold": thr}})
        p_json = self.b.write(base + (vh[:16] + ".json",), json.dumps(out, indent=2, ensure_ascii=False).encode("utf-8"))

        self.b.use("update_store")
        self.store[key] = {"status": "scrubbed", "version_hash": vh, "pointer_scrubbed": p_json, "phi_masked": len(to_mask) + len(title_mask),
                           "decision": decision, "last_run": self.run_id}
        self.b.use("emit_event")
        self.b.append_jsonl(("events", "outbox.jsonl"), {"event": "doc.scrubbed", "ts": now(), "run_id": self.run_id, "item_key": key,
                            "source": ev["source"], "source_item_id": ev["source_item_id"], "version_hash": vh, "pointer_scrubbed": p_json,
                            "phi_counts": count_by_type(to_mask + title_mask), "sections": len(sections), "upstream_event_seq": seq})
        self.b.audit("scrubbed", item_key=key, version_hash=vh, pointer_scrubbed=p_json, phi_counts=count_by_type(to_mask + title_mask),
                     decision=decision, outcome="scrubbed")

    # ------------------------------------------------------------------ run
    def run(self, dry_run=False):
        started = now()
        self.b.audit("run_started", run_id=self.run_id, dry_run=dry_run)
        events, ignored = self.upstream_events()
        for seq, ev in events:
            self.handle(seq, ev, dry_run)
        for k, v in ignored.items():
            self.outcomes.setdefault(f"ignored_{k}", []).extend([k] * v)
        counts = {k: len(v) for k, v in sorted(self.outcomes.items())}
        if not dry_run:
            self.b.use("update_store")
            self.b.write(("knowledge_store", "items.json"), json.dumps(self.store, indent=2, sort_keys=True).encode())
            self.b.use("write_run_report")
            items = {k: sorted(set(v)) for k, v in sorted(self.outcomes.items()) if not k.startswith("ignored_")}
            report = {"run_id": self.run_id, "dry_run": dry_run, "started": started, "finished": now(), "counts": counts, "items": items}
            self.b.write(("reports", f"run-{self.run_id}.json"), json.dumps(self.b.clean_record(report), indent=2).encode())
            self.b.audit("run_finished", run_id=self.run_id, counts=counts)
            self.b.use("storage.publish")
            from storagekit import publish_run
            publish_run(self.b.storage, "phi", self.b.workspace, self.b.agent_dir)
            if getattr(self, "_last_seq", 0):
                self.b.storage.bus.commit("ingest", self._last_seq)
        return counts

    # ------------------------------------------------------------------ privacy reviewer
    def review(self, out=sys.stdout):
        """Show held documents and their findings on screen only. Values are never written anywhere."""
        self.b.use("review.show")
        held = {k: v for k, v in self.store.items() if v.get("status") == "held"}
        if not held:
            print("No documents are held for review.", file=out)
            return []
        events = {ev["item_key"]: ev for _, ev in self.upstream_events()[0]}
        for key, rec in held.items():
            print(f"\n=== {key}  ·  reason: {rec['reason']}  ·  task {rec.get('task_id')}", file=out)
            ev = events.get(key)
            if not ev:
                print("   (upstream event not found)", file=out)
                continue
            doc, md = self.read_normalized(ev)
            findings = context_check(md, scan(md, tuple(self.g["not_phi"])))
            for f in findings:
                s = max(0, f.start - 50)
                snippet = md[s:f.end + 50].replace("\n", " ")
                tag = "HIGH" if f.confidence >= float(self.g["confidence_threshold"]) else "LOW "
                print(f"   {tag} {f.type:<9} {f.confidence:.2f}  …{snippet}…", file=out)
        print("\nRecord a decision with: --resolve <item_key> --decision mask|not_phi --reviewer <your ID>", file=out)
        return list(held)

    def resolve(self, key, decision, reviewer):
        if decision not in self.b.constitution["review_decisions"]:
            raise BoundaryError(f"decision must be one of {self.b.constitution['review_decisions']}")
        rec = self.store.get(key)
        if not rec or rec.get("status") != "held":
            raise BoundaryError(f"{key} is not held")
        if not re.fullmatch(r"[A-Za-z0-9_.-]{2,32}", reviewer or ""):
            raise BoundaryError("reviewer must be an ID (letters, digits, . _ -), not a name")
        self.b.use("review.record_decision")
        self.decisions[key] = {"version_hash": rec["version_hash"], "decision": decision, "reviewer_id": reviewer, "ts": now()}
        self.b.write(("knowledge_store", "review_decisions.json"), json.dumps(self.decisions, indent=2, sort_keys=True).encode())
        self.b.audit("review_decision", item_key=key, version_hash=rec["version_hash"], decision=decision, reviewer_id=reviewer,
                     task_id=rec.get("task_id"), outcome="decided")


def main(argv=None):
    ap = argparse.ArgumentParser(description="PHI scan & scrub agent: doc.normalized -> scrubbed zone + doc.scrubbed")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--review", action="store_true", help="show held documents and findings (privacy reviewer, screen only)")
    ap.add_argument("--resolve", metavar="ITEM_KEY")
    ap.add_argument("--decision", choices=["mask", "not_phi"])
    ap.add_argument("--reviewer", help="reviewer ID")
    ap.add_argument("--workspace")
    ap.add_argument("--storage", help="storage layer data folder (default: ../../Storage Layer/data)")
    ap.add_argument("--verify-audit", action="store_true")
    a = ap.parse_args(argv)

    with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    ws = os.path.normpath(os.path.join(HERE, a.workspace or cfg["workspace"]))
    if a.verify_audit:
        ok, n, bad = verify_audit(os.path.join(ws, "audit", "audit.jsonl"))
        print(f"audit log: {n} entries, chain {'OK' if ok else f'BROKEN at seq {bad}'}")
        return 0 if ok else 1
    try:
        agent = PhiAgent(Boundary(HERE, open_storage(cfg, "phi", a.storage), ws, dry_run=a.dry_run))
        if a.review:
            agent.review()
            return 0
        if a.resolve:
            if not a.decision or not a.reviewer:
                raise BoundaryError("--resolve needs --decision and --reviewer")
            agent.resolve(a.resolve, a.decision, a.reviewer)
            print(f"recorded: {a.resolve} -> {a.decision} (by {a.reviewer}); run the agent again to apply it")
            return 0
        counts = agent.run(a.dry_run)
    except BoundaryError as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    print(f"run {agent.run_id}{' · DRY RUN (nothing written)' if a.dry_run else ''}")
    for k, v in counts.items():
        print(f"  {k:<30} {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
