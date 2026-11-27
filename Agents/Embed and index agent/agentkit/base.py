# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Base pipeline agent for jobs 3-7: consume upstream events, process, hand off, emit, audit, report.

Every agent reads ONLY the previous agent's workspace (read-only) through the pointer in each event, writes ONLY its own
workspace, and emits events for the next agent. That is the event-bus relationship from Step 3 of the design.
"""
import argparse
import json
import os
import re
import sys
import time
import uuid

from .boundary import Boundary, BoundaryError, now, verify_audit


def safe(key):
    return re.sub(r"[^A-Za-z0-9_.#-]", "__", key)


class BaseAgent:
    zone = "out"          # output folder for this agent's documents
    out_event = ""        # event emitted for each processed document

    def __init__(self, boundary):
        self.b = boundary
        self.g = boundary.guardrails
        self.c = boundary.constitution
        self.store = self._load(("knowledge_store", "items.json"), {})
        self.holds = self._load(("knowledge_store", "holds.json"), {})
        self.decisions = self._load(("knowledge_store", "review_decisions.json"), {})
        self.run_id = time.strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
        self.outcomes = {}
        self.dry_run = boundary.dry_run

    # ------------------------------------------------------------------ helpers
    def _load(self, parts, default):
        p = self.b.ws_path(*parts)
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        return default

    def outcome(self, name, subject, n=1):
        self.outcomes.setdefault(name, []).extend([subject] * n)

    def upstream_events(self):
        """Events from the previous agent, read from the storage layer's event bus (the policy names the producer)."""
        self.b.use("events.read_upstream")
        latest, ignored = {}, {}
        for seq, ev in self.b.storage.bus.read([self.b.storage.p["consume_from"][0]]):   # the agent before it in the pipeline
            self._last_seq = max(getattr(self, "_last_seq", 0), seq)
            if ev["event"] in self.c["consumes"]:
                latest[ev["item_key"]] = (seq, ev)
            else:
                ignored[ev["event"]] = ignored.get(ev["event"], 0) + 1
        return [v for v in sorted(latest.values(), key=lambda x: x[0])], ignored

    def read_upstream_json(self, pointer, skill):
        """The document an event points to, from the previous agent's zone in the storage layer."""
        self.b.use(skill)
        return json.loads(self.b.read_object(pointer).decode("utf-8"))

    def emit(self, event, item_key, **fields):
        self.b.use("emit_event")
        self.b.append_jsonl(("events", "outbox.jsonl"), {"event": event, "ts": now(), "run_id": self.run_id, "item_key": item_key, **fields})

    def task(self, subject, reason, item_key=None):
        self.b.use("open_human_task")
        role = self.b.assignee_for(reason)
        task_id = "T-" + uuid.uuid4().hex[:10]
        self.b.append_jsonl(("tasks", "human_tasks.jsonl"), {"task_id": task_id, "ts": now(), "run_id": self.run_id, "subject": subject,
                                                             "item_key": item_key or subject.split("#")[0], "reason": reason,
                                                             "assignee_role": role})
        return task_id, role

    def hold(self, subject, reason, version_hash, detail="", item_key=None):
        """Hold a document or unit for a person. Already-held subjects at the same version don't get a second task."""
        prev = self.holds.get(subject)
        if prev and prev["version_hash"] == version_hash and prev["reason"] == reason:
            self.outcome(f"still_held_{reason}", subject)
            return prev["task_id"]
        self.outcome(f"held_{reason}", subject)
        if self.dry_run:
            return None
        self.b.use("hold")
        task_id, role = self.task(subject, reason, item_key)
        self.holds[subject] = {"reason": reason, "version_hash": version_hash, "task_id": task_id, "detail": detail,
                               "item_key": item_key or subject.split("#")[0], "since": now()}
        self.emit("unit.held" if "#" in subject else "doc.held", item_key or subject.split("#")[0], subject=subject, reason=reason,
                  task_id=task_id, version_hash=version_hash)
        self.b.audit("held", subject=subject, reason=reason, task_id=task_id, assignee_role=role, version_hash=version_hash, outcome="held")
        return task_id

    def decision(self, subject, version_hash):
        d = self.decisions.get(subject)
        return d["decision"] if d and d.get("version_hash") == version_hash else None

    def release(self, subject):
        if subject in self.holds and not self.dry_run:
            del self.holds[subject]

    def save(self, ev, payload, suffix=".json"):
        self.b.use("save_output")
        base = (self.zone, ev["source"], safe(ev["source_item_id"]))
        return self.b.write(base + (ev["version_hash"][:16] + suffix,), json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8"))

    # ------------------------------------------------------------------ run
    def pending(self, events):
        """Split events into new work and unchanged items (already processed at this version, nothing held awaiting a decision)."""
        todo = []
        for seq, ev in events:
            prev = self.store.get(ev["item_key"], {})
            decided = any(self.decision(s, h["version_hash"]) for s, h in self.holds.items() if h["item_key"] == ev["item_key"])
            # a newer upstream event for the same version (a person settled a hold upstream) is new work too
            newer = prev.get("upstream_seq") is not None and seq > prev["upstream_seq"]
            if prev.get("version_hash") == ev["version_hash"] and prev.get("status") == "done" and not decided and not newer:
                self.outcome("unchanged", ev["item_key"])
                continue
            todo.append((seq, ev))
        return todo

    def process(self, todo):  # pragma: no cover - implemented by each agent
        raise NotImplementedError

    def run(self):
        started = now()
        self.b.audit("run_started", run_id=self.run_id, dry_run=self.dry_run)
        events, ignored = self.upstream_events()
        self.process(self.pending(events))
        if not self.dry_run:
            for seq, ev in events:   # remember which upstream event each item was last brought up to date with
                if isinstance(self.store.get(ev["item_key"]), dict):
                    self.store[ev["item_key"]]["upstream_seq"] = seq
        for k, v in ignored.items():
            self.outcomes.setdefault(f"ignored_{k}", []).extend([k] * v)
        counts = {k: len(v) for k, v in sorted(self.outcomes.items())}
        if not self.dry_run:
            self.b.use("update_store")
            self.b.write(("knowledge_store", "items.json"), json.dumps(self.store, indent=2, sort_keys=True).encode())
            self.b.write(("knowledge_store", "holds.json"), json.dumps(self.holds, indent=2, sort_keys=True).encode())
            self.b.use("write_run_report")
            items = {k: sorted(set(v)) for k, v in sorted(self.outcomes.items()) if not k.startswith("ignored_")}
            report = {"run_id": self.run_id, "dry_run": False, "started": started, "finished": now(), "counts": counts, "items": items}
            self.b.write(("reports", f"run-{self.run_id}.json"), json.dumps(self.b.clean_record(report), indent=2).encode())
            self.b.audit("run_finished", run_id=self.run_id, counts=counts)
            self.publish()
        return counts

    def publish(self):
        """Put this run's outputs, events, tasks, audit records and results into the storage layer for the next agent."""
        self.b.use("storage.publish")
        from storagekit import publish_run
        publish_run(self.b.storage, self.c["agent"], self.b.workspace, self.b.agent_dir)
        if getattr(self, "_last_seq", 0):   # record how far along the bus this agent has read (consumer offset)
            self.b.storage.bus.commit(self.b.storage.p["consume_from"][0], self._last_seq)

    # ------------------------------------------------------------------ people
    def review(self, out=sys.stdout):
        self.b.use("review.show")
        if not self.holds:
            print("Nothing is held for review.", file=out)
            return []
        for subject, h in sorted(self.holds.items()):
            print(f"- {subject}\n    reason: {h['reason']} · task {h['task_id']} · since {h['since']}\n    {h.get('detail', '')}", file=out)
        print(f"\nRecord a decision with: --resolve <subject> --decision {'|'.join(self.c['review_decisions'])} --reviewer <your ID>", file=out)
        return sorted(self.holds)

    def resolve(self, subject, decision, reviewer):
        if decision not in self.c["review_decisions"]:
            raise BoundaryError(f"decision must be one of {self.c['review_decisions']}")
        h = self.holds.get(subject)
        if not h:
            raise BoundaryError(f"{subject} is not held")
        if not re.fullmatch(r"[A-Za-z0-9_.-]{2,32}", reviewer or ""):
            raise BoundaryError("reviewer must be an ID (letters, digits, . _ -), not a name")
        self.b.use("review.record_decision")
        self.decisions[subject] = {"version_hash": h["version_hash"], "decision": decision, "reviewer_id": reviewer, "ts": now()}
        self.b.write(("knowledge_store", "review_decisions.json"), json.dumps(self.decisions, indent=2, sort_keys=True).encode())
        self.b.audit("review_decision", subject=subject, decision=decision, reviewer_id=reviewer, task_id=h["task_id"],
                     version_hash=h["version_hash"], outcome="decided")


def open_storage(here, cfg, principal, data_dir=None):
    """The shared storage layer (../../Storage Layer): standard library only, created on first use."""
    import sys as _sys
    layer = os.path.normpath(os.path.join(here, cfg["storage_layer"]))
    if layer not in _sys.path:
        _sys.path.insert(0, layer)
    from storagekit import Storage
    return Storage(data_dir or cfg.get("storage_data") or os.path.join(layer, "data"), principal)


def main(agent_cls, here, description, argv=None, extra=None):
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--review", action="store_true", help="show held items")
    ap.add_argument("--resolve", metavar="SUBJECT")
    ap.add_argument("--decision")
    ap.add_argument("--reviewer")
    ap.add_argument("--workspace")
    ap.add_argument("--storage", help="storage layer data folder (default: ../../Storage Layer/data)")
    ap.add_argument("--verify-audit", action="store_true")
    if extra:
        extra(ap)
    a = ap.parse_args(argv)
    with open(os.path.join(here, "config.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    ws = os.path.normpath(os.path.join(here, a.workspace or cfg["workspace"]))
    if a.verify_audit:
        ok, n, bad = verify_audit(os.path.join(ws, "audit", "audit.jsonl"))
        print(f"audit log: {n} entries, chain {'OK' if ok else f'BROKEN at seq {bad}'}")
        return 0 if ok else 1
    try:
        constitution = os.path.join(here, "constitution.md")
        from .boundary import load_policy
        principal = load_policy(constitution)["agent"]
        agent = agent_cls(Boundary(here, open_storage(here, cfg, principal, a.storage), ws, dry_run=a.dry_run), cfg)
        if a.review:
            agent.review()
            return 0
        if a.resolve:
            if not a.decision or not a.reviewer:
                raise BoundaryError("--resolve needs --decision and --reviewer")
            agent.resolve(a.resolve, a.decision, a.reviewer)
            print(f"recorded: {a.resolve} -> {a.decision} (by {a.reviewer}); run the agent again to apply it")
            return 0
        if hasattr(agent, "command") and agent.command(a):
            return 0
        counts = agent.run()
    except BoundaryError as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    print(f"run {agent.run_id}{' · DRY RUN (nothing written)' if a.dry_run else ''}")
    for k, v in counts.items():
        print(f"  {k:<34} {v}")
    return 0
