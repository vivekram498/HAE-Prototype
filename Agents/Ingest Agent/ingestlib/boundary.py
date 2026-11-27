# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Loads constitution.md, skills.md and guardrails.md and enforces them on every action.

Fails closed: if a boundary file or its JSON policy block is missing or invalid, the agent will not start.
"""
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone

POLICY_FILES = ("constitution.md", "skills.md", "guardrails.md")
REQUIRED = {
    "constitution.md": ["agent", "hands_off", "decides_alone", "never", "default_assignee"],
    "skills.md": ["agent", "skills", "formats"],
    "guardrails.md": ["source_access", "write_root", "max_file_bytes", "llm_calls_allowed", "forbidden_modules",
                      "source_states", "injection_patterns", "max_parse_failures_per_run", "log_fields_allowed"],
}


class BoundaryError(Exception):
    """An action was refused because it falls outside the agent's boundaries."""


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_policy(md_path):
    if not os.path.isfile(md_path):
        raise BoundaryError(f"boundary file missing: {os.path.basename(md_path)}")
    with open(md_path, encoding="utf-8") as f:
        text = f.read()
    m = re.search(r"```json\s*(\{.*?\})\s*```", text, re.S)
    if not m:
        raise BoundaryError(f"no JSON policy block in {os.path.basename(md_path)}")
    try:
        policy = json.loads(m.group(1))
    except json.JSONDecodeError as e:
        raise BoundaryError(f"invalid JSON policy in {os.path.basename(md_path)}: {e}") from e
    missing = [k for k in REQUIRED[os.path.basename(md_path)] if k not in policy]
    if missing:
        raise BoundaryError(f"{os.path.basename(md_path)} policy is missing: {', '.join(missing)}")
    return policy


class Boundary:
    def __init__(self, agent_dir, data_root, workspace, dry_run=False):
        self.agent_dir = os.path.realpath(agent_dir)
        self.constitution = load_policy(os.path.join(self.agent_dir, "constitution.md"))
        self.skills = load_policy(os.path.join(self.agent_dir, "skills.md"))
        self.guardrails = load_policy(os.path.join(self.agent_dir, "guardrails.md"))
        if self.guardrails["source_access"] != "read_only":
            raise BoundaryError("guardrails must keep sources read-only")
        if self.guardrails["llm_calls_allowed"]:
            raise BoundaryError("this agent runs before the PHI scrub: LLM calls must stay disabled")
        self.data_root = os.path.realpath(data_root)
        if not os.path.isdir(self.data_root):
            raise BoundaryError(f"data sources folder not found: {data_root}")
        self.workspace = os.path.realpath(workspace)
        if self.workspace == self.data_root or self.workspace.startswith(self.data_root + os.sep):
            raise BoundaryError("workspace must not be inside the data sources folder")
        self.dry_run = dry_run
        self.allowed_ext = {e for exts in self.skills["formats"].values() for e in exts}
        self.injection = [re.compile(p, re.I) for p in self.guardrails["injection_patterns"]]
        self.log_fields = set(self.guardrails["log_fields_allowed"])
        self.check_no_network()
        self._audit_path = os.path.join(self.workspace, "audit", "audit.jsonl")
        self._last_hash, self._seq = self._audit_tail()

    # ------------------------------------------------------------------ start-up checks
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
        if side == "write_workspace" and self.dry_run:
            raise BoundaryError(f"dry run: {skill} would write")
        return side

    # ------------------------------------------------------------------ paths
    def _inside(self, path, root):
        real = os.path.realpath(path)
        return real == root or real.startswith(root + os.sep)

    def read_source(self, path):
        """Read-only access to a file under Data Sources."""
        if not self._inside(path, self.data_root):
            self.audit("read_refused", outcome="refused", reason="outside_data_sources")
            raise BoundaryError("read outside the data sources folder refused")
        ext = os.path.splitext(path)[1].lower()
        if ext not in self.allowed_ext:
            raise BoundaryError(f"file type not allowed: {ext}")
        size = os.path.getsize(path)
        if size > self.guardrails["max_file_bytes"]:
            raise BoundaryError(f"file larger than {self.guardrails['max_file_bytes']} bytes")
        with open(path, "rb") as f:
            return f.read()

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

    # ------------------------------------------------------------------ content-free logging
    def clean_record(self, rec):
        bad = [k for k in rec if k not in self.log_fields]
        if bad:
            raise BoundaryError(f"log record has fields that are not allowed: {', '.join(bad)}")
        return rec

    def append_jsonl(self, rel_parts, rec):
        line = json.dumps(self.clean_record(rec), sort_keys=True, ensure_ascii=False) + "\n"
        return self.write(rel_parts, line.encode("utf-8"), mode="ab")

    # ------------------------------------------------------------------ hand-offs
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
        rec = {"seq": self._seq, "ts": now(), "actor": "ingest-agent", "action": action, **fields, "prev_hash": self._last_hash}
        self.clean_record(rec)
        body = json.dumps(rec, sort_keys=True, ensure_ascii=False)
        rec["hash"] = hashlib.sha256(body.encode("utf-8")).hexdigest()
        self._last_hash = rec["hash"]
        os.makedirs(os.path.dirname(self._audit_path), exist_ok=True)
        with open(self._audit_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, sort_keys=True, ensure_ascii=False) + "\n")


def verify_audit(path):
    """Return (ok, entries, first_bad_seq)."""
    prev, n = "0" * 64, 0
    if not os.path.isfile(path):
        return True, 0, None
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            rec = json.loads(line)
            h = rec.pop("hash")
            if rec.get("prev_hash") != prev:
                return False, n, rec.get("seq")
            if hashlib.sha256(json.dumps(rec, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest() != h:
                return False, n, rec.get("seq")
            prev, n = h, n + 1
    return True, n, None
