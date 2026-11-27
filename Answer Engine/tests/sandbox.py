# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Test sandbox shared by the Answer Engine and web UI tests (standard library only).

Copies the whole Prototype folder (code and Data Sources, no generated output) into a temporary folder, runs the real
pipeline there, and offers helpers to approve and promote units through the real governance agent. The shared copy the
user runs is never touched, and every path inside the prototype is relative, so the copy behaves exactly like the original.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

PROTO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GENERATED = ("__pycache__", "workspace", "ui_feed", "inbox", "data")


class Sandbox:
    def __init__(self):
        self.tmp = tempfile.mkdtemp(prefix="prototype-sandbox-")
        self.root = os.path.join(self.tmp, "Prototype")
        shutil.copytree(PROTO, self.root, ignore=shutil.ignore_patterns(*GENERATED))
        self.agents = os.path.join(self.root, "Agents")
        self.gov = os.path.join(self.root, "Governance")

    def run(self, args, cwd, timeout=600):
        p = subprocess.run([sys.executable, *args], cwd=cwd, capture_output=True, encoding="utf-8", errors="replace",
                           env=dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8"), timeout=timeout)
        if p.returncode != 0:
            raise RuntimeError(f"{' '.join(args)} failed:\n{p.stdout[-2000:]}\n{p.stderr[-2000:]}")
        return p.stdout

    def pipeline(self):
        return self.run(["run_pipeline.py"], self.agents)

    def cases(self):
        path = os.path.join(self.gov, "workspace", "knowledge_store", "cases.json")
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def case_for(self, unit_id):
        hits = [c for c in self.cases().values() if c.get("unit_id") == unit_id and c["status"] in ("open", "escalated")]
        if not hits:
            raise LookupError(f"no open case for {unit_id}")
        return hits[0]

    def approve(self, unit_id, users=None):
        """Approve every gate of the unit's open case (knowledge reviewer first, then Legal / Clinical with re-auth), then promote."""
        users = users or {"knowledge_reviewer": "U-KR1", "legal": "U-LG1", "clinical": "U-CL1"}
        case = self.case_for(unit_id)
        for gate in [g["gate"] for g in case["gates"]]:
            g = next(x for x in self.cases()[case["case_id"]]["gates"] if x["gate"] == gate)
            who = g.get("assignee") or users[gate]
            args = ["governance_agent.py", "decide", case["case_id"], "--user", who, "--gate", gate, "--decision", "approve"]
            self.run(args + (["--reauth"] if gate in ("legal", "clinical") else []), self.gov)
        self.run(["index_agent.py", "--promote"], os.path.join(self.agents, "Embed and index agent"))
        self.run(["governance_agent.py"], self.gov)
        return case["case_id"]

    def load(self, folder, filename, name):
        """Import a module from the sandbox copy under a unique name (so it reads and writes the sandbox, not the original)."""
        path = os.path.join(self.root, folder, filename)
        if os.path.join(self.root, folder) not in sys.path:
            sys.path.insert(0, os.path.join(self.root, folder))
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def close(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
