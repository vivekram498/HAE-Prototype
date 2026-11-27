# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Loads constitution.md, skills.md and guardrails.md and enforces them on every action.

Shared by jobs 3-7 (each agent folder carries its own copy, so agents stay independently deployable).
Fails closed: a missing or invalid boundary file stops the agent before it does anything.
"""
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone

REQUIRED = {
    "constitution.md": ["agent", "job", "consumes", "emits", "decides_alone", "hands_off", "review_decisions", "never", "default_assignee"],
    "skills.md": ["agent", "skills"],
    "guardrails.md": ["storage_access", "storage_read_zones", "storage_write_zones", "write_root", "llm_calls_allowed", "forbidden_modules",
                      "max_file_bytes", "reference_files", "log_fields_allowed"],
}


class BoundaryError(Exception):
    """An action was refused because it falls outside the agent's boundaries."""


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_policy(md_path):
    name = os.path.basename(md_path)
    if not os.path.isfile(md_path):
        raise BoundaryError(f"boundary file missing: {name}")
    with open(md_path, encoding="utf-8") as f:
        text = f.read()
    m = re.search(r"```json\s*(\{.*?\})\s*```", text, re.S)
    if not m:
        raise BoundaryError(f"no JSON policy block in {name}")
    try:
        policy = json.loads(m.group(1))
    except json.JSONDecodeError as e:
        raise BoundaryError(f"invalid JSON policy in {name}: {e}") from e
    missing = [k for k in REQUIRED[name] if k not in policy]
    if missing:
        raise BoundaryError(f"{name} policy is missing: {', '.join(missing)}")
    return policy


class Boundary:
    def __init__(self, agent_dir, storage, workspace, dry_run=False):
        self.agent_dir = os.path.realpath(agent_dir)
        self.constitution = load_policy(os.path.join(self.agent_dir, "constitution.md"))
        self.skills = load_policy(os.path.join(self.agent_dir, "skills.md"))
        self.guardrails = load_policy(os.path.join(self.agent_dir, "guardrails.md"))
        g = self.guardrails
        if g["storage_access"] != "via_storage_layer":
            raise BoundaryError("guardrails must route all shared data through the storage layer")
        if g["llm_calls_allowed"]:
            raise BoundaryError("LLM calls are disabled in this prototype; production routes them through the BAA-covered Kong AI Gateway")
        self.name = self.constitution["agent"]
        if storage is None:
            raise BoundaryError("the storage layer is required: this agent reads its input from it")
        if storage.principal != self.name:
            raise BoundaryError(f"storage identity '{storage.principal}' does not match this agent ('{self.name}')")
        self.storage = storage
        self.workspace = os.path.realpath(workspace)
        if self.workspace == storage.dir or self.workspace.startswith(storage.dir + os.sep):
            raise BoundaryError("workspace must not be inside the storage layer")
        self.dry_run = dry_run
        self.log_fields = set(g["log_fields_allowed"])
        self.check_no_network()
        self._audit_path = os.path.join(self.workspace, "audit", "audit.jsonl")
        self._last_hash, self._seq = self._audit_tail()

    def check_no_network(self):
        loaded = [m for m in self.guardrails["forbidden_modules"] if m in sys.modules]
        if loaded:
            raise BoundaryError(f"forbidden modules are loaded: {', '.join(loaded)}")

    # ------------------------------------------------------------------ skills
    def use(self, skill):
        if skill not in self.skills["skills"]:
            self.audit("tool_refused", tool=skill, outcome="refused", reason="not_in_skills")
            raise BoundaryError(f"skill not allowed: {skill}")
        side = self.skills["skills"][skill]["side_effect"]
        if side in ("write_workspace", "write_storage") and self.dry_run:
            raise BoundaryError(f"dry run: {skill} would write")
        if side == "llm":
            raise BoundaryError(f"{skill} needs an LLM, which is disabled in this prototype")
        return side

    # ------------------------------------------------------------------ reads
    @staticmethod
    def _inside(path, root):
        real = os.path.realpath(path)
        return real == root or real.startswith(root + os.sep)

    def read_object(self, key):
        """Read from the storage layer, only from the zones guardrails.md allows (the storage layer checks its own policy too)."""
        zone = key.split("/", 1)[0]
        if zone not in self.guardrails["storage_read_zones"]:
            self.audit("read_refused", outcome="refused", reason="zone_not_allowed")
            raise BoundaryError(f"reading zone '{zone}' is not allowed by guardrails.md")
        data = self.storage.objects.get(key)
        if len(data) > self.guardrails["max_file_bytes"]:
            raise BoundaryError("object too large")
        return data

    def read_reference(self, name):
        if name not in self.guardrails["reference_files"]:
            raise BoundaryError(f"reference file not allowed: {name}")
        path = os.path.join(self.agent_dir, name)
        if not self._inside(path, self.agent_dir):
            raise BoundaryError("reference file outside the agent folder")
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    # ------------------------------------------------------------------ writes
    def ws_path(self, *parts):
        path = os.path.join(self.workspace, *parts)
        if not self._inside(path, self.workspace):
            self.audit("write_refused", outcome="refused", reason="outside_workspace")
            raise BoundaryError("write outside the workspace refused")
        return path

    def write(self, rel_parts, data, mode="wb"):
        if self.dry_run:
            raise BoundaryError("dry run: no writes")
        path = self.ws_path(*rel_parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, mode) as f:
            f.write(data)
        return os.path.relpath(path, self.workspace).replace(os.sep, "/")   # same pointers on Windows and macOS

    def clean_record(self, rec):
        bad = [k for k in rec if k not in self.log_fields]
        if bad:
            raise BoundaryError(f"log record has fields that are not allowed: {', '.join(bad)}")
        return rec

    def append_jsonl(self, rel_parts, rec):
        line = json.dumps(self.clean_record(rec), sort_keys=True, ensure_ascii=False) + "\n"
        return self.write(rel_parts, line.encode("utf-8"), mode="ab")

    def assignee_for(self, reason):
        role = self.constitution["hands_off"].get(reason)
        if role is None:
            raise BoundaryError(f"no hand-off defined in constitution.md for: {reason}")
        return role

    # ------------------------------------------------------------------ audit log (append-only, hash-chained)
    def _audit_tail(self):
        if not os.path.isfile(self._audit_path):
            return "0" * 64, 0
        last = None
        with open(self._audit_path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    last = json.loads(line)
        return (last["hash"], last["seq"]) if last else ("0" * 64, 0)

    def audit(self, action, **fields):
        if self.dry_run:
            return
        self._seq += 1
        rec = {"seq": self._seq, "ts": now(), "actor": f"{self.name}-agent", "action": action, **fields, "prev_hash": self._last_hash}
        self.clean_record(rec)
        rec["hash"] = hashlib.sha256(json.dumps(rec, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        self._last_hash = rec["hash"]
        os.makedirs(os.path.dirname(self._audit_path), exist_ok=True)
        with open(self._audit_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, sort_keys=True, ensure_ascii=False) + "\n")


def verify_audit(path):
    prev, n = "0" * 64, 0
    if not os.path.isfile(path):
        return True, 0, None
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            rec = json.loads(line)
            h = rec.pop("hash")
            if rec.get("prev_hash") != prev or \
                    hashlib.sha256(json.dumps(rec, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest() != h:
                return False, n, rec.get("seq")
            prev, n = h, n + 1
    return True, n, None
