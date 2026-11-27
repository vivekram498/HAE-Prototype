#!/usr/bin/env python3
# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Ingest agent (Job 1 / Agent 1 of the production design).

Reads ServiceNow, SharePoint and Confluence items from the local Data Sources folder (read-only), keeps the original bytes
(raw zone), writes clean sectioned Markdown (normalised zone), and emits doc.normalized for the PHI scan & scrub job.
Works only within constitution.md, skills.md and guardrails.md. Standard-library Python 3.9+; nothing to install.

  python3 ingest_agent.py                      # delta run: only new or changed items
  python3 ingest_agent.py --mode backfill      # first run / rebuild: re-process everything
  python3 ingest_agent.py --source SharePoint  # one source (ServiceNow | SharePoint | Confluence)
  python3 ingest_agent.py --item KB0010101     # one item (matches the item ID)
  python3 ingest_agent.py --dry-run            # show what would happen, write nothing
  python3 ingest_agent.py --verify-audit       # check the audit log's hash chain
"""
import argparse
import hashlib
import json
import os
import sys
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from ingestlib.boundary import Boundary, BoundaryError, now, verify_audit  # noqa: E402
from ingestlib.connectors import fetch_item, list_items  # noqa: E402
from ingestlib.parsers import ParseError, detect_signals, parse_layout, render, split_by_structure  # noqa: E402


def safe(key):
    return key.replace(":", "__").replace("/", "__").replace(" ", "_")


def open_storage(cfg, principal, data_dir=None):
    """The shared storage layer (../../Storage Layer): standard library only, created on first use."""
    layer = os.path.normpath(os.path.join(HERE, cfg["storage_layer"]))
    if layer not in sys.path:
        sys.path.insert(0, layer)
    from storagekit import Storage
    return Storage(data_dir or cfg.get("storage_data") or os.path.join(layer, "data"), principal)


class IngestAgent:
    def __init__(self, boundary, storage=None):
        self.b = boundary
        self.storage = storage
        self.store_path = self.b.ws_path("knowledge_store", "items.json")
        self.store = {}
        if os.path.isfile(self.store_path):
            with open(self.store_path, encoding="utf-8") as f:
                self.store = json.load(f)
        self.run_id = time.strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
        self.outcomes = {}
        self.parse_failures = 0

    # ------------------------------------------------------------------ helpers
    def _outcome(self, outcome, item_key):
        self.outcomes.setdefault(outcome, []).append(item_key)

    def _event(self, event, item, **f):
        self.b.use("emit_event")
        rec = {"event": event, "ts": now(), "run_id": self.run_id, "item_key": item.key, "source": item.source,
               "source_item_id": item.source_item_id, **f}
        self.b.append_jsonl(("events", "outbox.jsonl"), rec)

    def _task(self, item, reason, pointer_raw=None):
        self.b.use("open_human_task")
        role = self.b.assignee_for(reason)
        task_id = "T-" + uuid.uuid4().hex[:10]
        rec = {"task_id": task_id, "ts": now(), "run_id": self.run_id, "item_key": item.key, "reason": reason, "assignee_role": role}
        if pointer_raw:
            rec["pointer_raw"] = pointer_raw
        self.b.append_jsonl(("tasks", "human_tasks.jsonl"), rec)
        return task_id, role

    def _quarantine(self, item, reason, version_hash, pointer_raw, detail):
        self.b.use("quarantine")
        rec = {"item_key": item.key, "source": item.source, "source_item_id": item.source_item_id, "reason": reason,
               "version_hash": version_hash, "pointer_raw": pointer_raw, "ts": now(), "run_id": self.run_id, "detail": detail}
        self.b.write(("quarantine", safe(item.key) + ".json"), json.dumps(self.b.clean_record(rec), indent=2).encode())
        task_id, role = self._task(item, reason, pointer_raw)
        self._event("doc.quarantined", item, reason=reason, version_hash=version_hash, pointer_raw=pointer_raw, task_id=task_id)
        self.b.audit("quarantined", run_id=self.run_id, item_key=item.key, reason=reason, task_id=task_id, assignee_role=role,
                     version_hash=version_hash, outcome="quarantined")
        self.store[item.key] = {"status": "quarantined", "reason": reason, "version_hash": version_hash, "last_run": self.run_id}

    # ------------------------------------------------------------------ one item
    def handle(self, item, mode, dry_run):
        g = self.b.guardrails
        deny = set(g["acl_deny_groups"])
        if (item.restricted and g["skip_if_page_restrictions"]) or (item.readers and set(item.readers) <= deny):
            self._outcome("skipped_restricted", item.key)
            self.b.audit("skipped", run_id=self.run_id, item_key=item.key, outcome="skipped", reason="restricted_acl")
            return
        action = g["source_states"].get(item.state, "skip")
        if action == "skip":
            self._outcome(f"skipped_{item.state}", item.key)
            self.b.audit("skipped", run_id=self.run_id, item_key=item.key, outcome="skipped", reason=f"source_state_{item.state}")
            return
        if action == "retire_request":
            prev = self.store.get(item.key, {})
            if prev.get("status") == "retire_requested" and mode == "delta":
                self._outcome("unchanged", item.key)
                return
            self._outcome("retire_requested", item.key)
            if dry_run:
                return
            task_id, role = self._task(item, "retire_requested")
            self._event("doc.retire_requested", item, reason=f"source_state_{item.state}", task_id=task_id)
            self.b.audit("retire_requested", run_id=self.run_id, item_key=item.key, reason=f"source_state_{item.state}",
                         task_id=task_id, assignee_role=role, outcome="retire_requested")
            self.store[item.key] = {"status": "retire_requested", "last_run": self.run_id}
            return

        content, original = fetch_item(self.b, item)
        version_hash = hashlib.sha256(original).hexdigest()
        prev = self.store.get(item.key, {})
        if mode == "delta" and prev.get("version_hash") == version_hash and prev.get("status") in ("normalized", "quarantined"):
            self._outcome("unchanged", item.key)
            return

        ext = os.path.splitext(item.path)[1].lower()
        pointer_raw = None
        if not dry_run:
            self.b.use("save_raw")
            pointer_raw = self.b.write(("raw", item.source, safe(item.source_item_id), version_hash[:16] + ext), original)
            meta = {"source": item.source, "source_item_id": item.source_item_id, "title": item.title, "owner": item.owner,
                    "version": item.version, "modified": item.modified, "state": item.state, "readers": item.readers, **item.meta,
                    "zone": "raw (restricted: may contain PHI)", "fetched": now(), "version_hash": version_hash}
            self.b.write(("raw", item.source, safe(item.source_item_id), version_hash[:16] + ".meta.json"),
                         json.dumps(meta, indent=2, ensure_ascii=False).encode())

        try:
            blocks, removed = parse_layout(self.b, item.fmt, content)
        except ParseError as e:
            self.parse_failures += 1
            self._outcome("quarantined_parse_failed", item.key)
            if not dry_run:
                self._quarantine(item, "parse_failed", version_hash, pointer_raw, type(e.__cause__ or e).__name__)
            if self.parse_failures > g["max_parse_failures_per_run"]:
                raise BoundaryError("circuit breaker: too many parse failures in one run")
            return

        signals, hits = detect_signals(self.b, blocks, removed)
        if hits:
            self._outcome("quarantined_injection", item.key)
            if not dry_run:
                self._quarantine(item, "injection_suspected", version_hash, pointer_raw, f"{len(hits)} pattern(s) matched")
            return

        sections = split_by_structure(self.b, blocks, item.title)
        self._outcome("normalized", item.key)
        if dry_run:
            return

        self.b.use("save_normalized")
        base = ("normalized", item.source, safe(item.source_item_id))
        header = [f"# {item.title}", "",
                  f"> Source: **{item.source}** · `{item.source_item_id}` · version {item.version or 'n/a'} · modified {item.modified}",
                  f"> Owner: {item.owner or 'unknown'} · state: {item.state} · zone: normalised (restricted, may contain PHI until job 2)", ""]
        body, sec_meta = [], []
        for n, s in enumerate(sections, 1):
            md = render(s["blocks"])
            sid = f"s{n}"
            body.append(f"<!-- section {sid} -->\n## {s['heading']}\n\n{md}".rstrip())
            sec_meta.append({"id": sid, "heading": s["heading"], "level": s["level"], "chars": len(md),
                             "sha256": hashlib.sha256(md.encode()).hexdigest(),
                             "blocks": {k: sum(1 for b in s["blocks"] if b[0] == k) for k in {b[0] for b in s["blocks"]}}})
        pointer_md = self.b.write(base + (version_hash[:16] + ".md",), ("\n".join(header) + "\n" + "\n\n".join(body) + "\n").encode())
        doc = {"item_key": item.key, "source": item.source, "source_item_id": item.source_item_id, "title": item.title,
               "owner": item.owner, "version": item.version, "modified": item.modified, "state": item.state, "readers": item.readers,
               "metadata": item.meta, "version_hash": version_hash, "pointer_raw": pointer_raw, "pointer_markdown": pointer_md,
               "signals": signals, "sections": sec_meta, "status": "normalized", "run_id": self.run_id, "normalized_at": now()}
        pointer_json = self.b.write(base + (version_hash[:16] + ".json",), json.dumps(doc, indent=2, ensure_ascii=False).encode())

        self.b.use("update_knowledge_store")
        self.store[item.key] = {"status": "normalized", "version_hash": version_hash, "source_version": item.version,
                                "modified": item.modified, "pointer_raw": pointer_raw, "pointer_normalized": pointer_json,
                                "sections": len(sec_meta), "last_run": self.run_id}
        self._event("doc.normalized", item, version_hash=version_hash, pointer_raw=pointer_raw, pointer_normalized=pointer_json,
                    sections=len(sec_meta), signals=signals)
        self.b.audit("normalized", run_id=self.run_id, item_key=item.key, version_hash=version_hash, sections=len(sec_meta),
                     pointer_normalized=pointer_json, outcome="normalized")

    # ------------------------------------------------------------------ run
    def run(self, mode="delta", sources=None, item_filter=None, dry_run=False):
        started = now()
        seen = set()
        self.b.audit("run_started", run_id=self.run_id, mode=mode, dry_run=dry_run)
        for item in list_items(self.b, sources):
            if item_filter and item_filter not in item.source_item_id and item_filter != item.key:
                continue
            seen.add(item.key)
            self.handle(item, mode, dry_run)

        if not item_filter:  # items we ingested before that are gone from the source -> retire request
            for key, rec in list(self.store.items()):
                src = key.split(":", 1)[0]
                if key not in seen and (not sources or src in sources) and rec.get("status") in ("normalized", "quarantined"):
                    self._outcome("removed_at_source", key)
                    if dry_run:
                        continue
                    from ingestlib.connectors import Item
                    ghost = Item(source=src, source_item_id=key.split(":", 1)[1], path="", fmt="", title="", version="",
                                 modified="", owner="", state="removed")
                    task_id, role = self._task(ghost, "retire_requested")
                    self._event("doc.retire_requested", ghost, reason="removed_at_source", task_id=task_id)
                    self.b.audit("retire_requested", run_id=self.run_id, item_key=key, reason="removed_at_source",
                                 task_id=task_id, assignee_role=role, outcome="retire_requested")
                    self.store[key] = {"status": "retire_requested", "last_run": self.run_id}

        counts = {k: len(v) for k, v in sorted(self.outcomes.items())}
        if not dry_run:
            self.b.use("update_knowledge_store")
            self.b.write(("knowledge_store", "items.json"), json.dumps(self.store, indent=2, sort_keys=True).encode())
            self.b.use("write_run_report")
            report = {"run_id": self.run_id, "mode": mode, "dry_run": dry_run, "started": started, "finished": now(),
                      "counts": counts, "items": {k: sorted(v) for k, v in sorted(self.outcomes.items())}}
            self.b.write(("reports", f"run-{self.run_id}.json"), json.dumps(self.b.clean_record(report), indent=2).encode())
            self.b.audit("run_finished", run_id=self.run_id, counts=counts)
            if self.storage is not None:
                self.b.use("storage.publish")
                from storagekit import publish_run
                publish_run(self.storage, "ingest", self.b.workspace, self.b.agent_dir)
        return counts


def main(argv=None):
    ap = argparse.ArgumentParser(description="Ingest agent: Data Sources -> raw + normalised Markdown + doc.normalized events")
    ap.add_argument("--mode", choices=["delta", "backfill"], default="delta")
    ap.add_argument("--source", action="append", choices=["ServiceNow", "SharePoint", "Confluence"])
    ap.add_argument("--item", help="only items whose ID contains this text")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--workspace", help="output folder (default from config.json)")
    ap.add_argument("--data-sources", help="Data Sources folder (default from config.json)")
    ap.add_argument("--verify-audit", action="store_true")
    ap.add_argument("--storage", help="storage layer data folder (default: ../../Storage Layer/data)")
    ap.add_argument("--no-storage", action="store_true", help="run without publishing to the storage layer")
    a = ap.parse_args(argv)

    with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    data = os.path.normpath(os.path.join(HERE, a.data_sources or cfg["data_sources"]))
    ws = os.path.normpath(os.path.join(HERE, a.workspace or cfg["workspace"]))

    if a.verify_audit:
        ok, n, bad = verify_audit(os.path.join(ws, "audit", "audit.jsonl"))
        print(f"audit log: {n} entries, chain {'OK' if ok else f'BROKEN at seq {bad}'}")
        return 0 if ok else 1
    try:
        agent = IngestAgent(Boundary(HERE, data, ws, dry_run=a.dry_run), None if (a.no_storage or a.dry_run) else open_storage(cfg, "ingest", a.storage))
        counts = agent.run(a.mode, a.source, a.item, a.dry_run)
    except BoundaryError as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    print(f"run {agent.run_id} · mode={a.mode}{' · DRY RUN (nothing written)' if a.dry_run else ''}")
    for k, v in counts.items():
        print(f"  {k:<28} {v}")
    if not a.dry_run:
        print(f"workspace: {os.path.relpath(ws, os.getcwd())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
