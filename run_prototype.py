#!/usr/bin/env python3
# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""One entry point for the whole prototype. Needs only Python 3.9+ (standard library, including sqlite3). Nothing to install.

  python3 run_prototype.py                  # run the pipeline (only new or changed items)
  python3 run_prototype.py --fresh          # clear all generated output, run everything from scratch, approve the baseline library
  python3 run_prototype.py --fresh --empty  # the same, but leave nothing approved (what the Run Pipeline tab starts from)
  python3 run_prototype.py --ui             # the web UI, opened in your browser (same as double-clicking Launch Prototype)
  python3 run_prototype.py --test           # run every test suite (storage layer + 7 agents + governance + answers + UI)
  python3 run_prototype.py --status         # human task queue + storage layer summary
  python3 run_prototype.py --search "How much does a Tier 2 generic cost?"
  python3 run_prototype.py --doc "ServiceNow:KB0010101"      # one document's lineage through every agent
  python3 run_prototype.py --queue [--user U-KR1]             # governance review queue
  python3 run_prototype.py --ask "Is mail order shipping free?" [--channel sms]   # the Answer Engine (serving content only)
  python3 run_prototype.py --api                              # governance-only JSON API (127.0.0.1:8765); the web UI needs only --ui
  python3 run_prototype.py --reset-sources                    # undo source edits made in the UI (then run --fresh)
"""
import argparse
import os
import subprocess
import sys

# Print UTF-8 on every OS (the Windows console and pipes may otherwise use a legacy code page).
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
AGENTS = os.path.join(HERE, "Agents")
STORAGE = os.path.join(HERE, "Storage Layer")
GOVERNANCE = os.path.join(HERE, "Governance")
ENGINE = os.path.join(HERE, "Answer Engine")
UI = os.path.join(HERE, "UI")


def preflight():
    problems = []
    if sys.version_info < (3, 9):
        problems.append(f"Python 3.9 or later is needed (this is {sys.version.split()[0]}). Install it from python.org; nothing else is required.")
    try:
        import sqlite3
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE t (x)")
        con.close()
    except Exception as e:  # noqa: BLE001
        problems.append(f"Python's built-in sqlite3 module is not working: {e}")
    for d in ("Data Sources", "Agents", "Storage Layer", "Governance", "Answer Engine", "UI"):
        if not os.path.isdir(os.path.join(HERE, d)):
            problems.append(f"missing folder: {d} (share the whole Prototype folder)")
    if problems:
        print("Cannot run the prototype:\n  - " + "\n  - ".join(problems))
        sys.exit(1)


def run(args, cwd):
    return subprocess.call([sys.executable, *args], cwd=cwd, env=dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8"))


def main():
    ap = argparse.ArgumentParser(description="Run the knowledge and search prototype")
    ap.add_argument("--fresh", action="store_true")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--search")
    ap.add_argument("--audience", choices=["member", "advocate", "internal"])
    ap.add_argument("--doc")
    ap.add_argument("--queue", action="store_true")
    ap.add_argument("--user")
    ap.add_argument("--api", action="store_true")
    ap.add_argument("--ui", action="store_true")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--ask")
    ap.add_argument("--channel", default="member_chat",
                    choices=["member_chat", "ivr", "sms", "email", "portal", "ai_agent", "advocate"])
    ap.add_argument("--reset-sources", action="store_true")
    ap.add_argument("--empty", action="store_true", help="with --fresh: don't approve the baseline library")
    a = ap.parse_args()
    preflight()
    if a.test:
        return run(["run_pipeline.py", "--test"], AGENTS)
    if a.status:
        return run(["run_pipeline.py", "--status"], AGENTS)
    if a.search:
        return run(["storage.py", "search", a.search] + (["--audience", a.audience] if a.audience else []), STORAGE)
    if a.doc:
        return run(["storage.py", "doc", a.doc], STORAGE)
    if a.queue:
        return run(["governance_agent.py", "queue"] + (["--user", a.user] if a.user else []), GOVERNANCE)
    if a.api:
        return run(["ui_api.py"], GOVERNANCE)
    if a.ask:
        return run(["answer_engine.py", "ask", a.ask, "--channel", a.channel], ENGINE)
    if a.reset_sources:
        return run(["sources.py", "--restore-all"], UI)
    if a.ui:
        return run(["launch_prototype.py", "--port", str(a.port)], HERE)
    code = run(["run_pipeline.py"] + (["--fresh"] if a.fresh else []), AGENTS)
    if a.fresh and not a.empty and code == 0:
        print("\nApproving the baseline library through the governance agent (use --empty to skip) ...")
        code = run(["seed.py"], UI)
    return code


if __name__ == "__main__":
    sys.exit(main())
