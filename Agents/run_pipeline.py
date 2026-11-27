#!/usr/bin/env python3
# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Orchestrator (Step 3 of the production design): runs the seven agents, governance (Step 4) and promotion in their fixed order,
and shows the human task queue.

Each agent stays independent: it runs in its own folder, inside its own boundaries, and exchanges data only through the
storage layer (../Storage Layer): events on the bus, documents in the object store, results in the shared stores. The orchestrator only decides the ORDER, stops if an agent fails, and collects the
hand-offs every agent opened for people. Standard-library Python; nothing to install.

  python3 run_pipeline.py                 # run every agent once (delta: only new or changed items)
  python3 run_pipeline.py --backfill      # first run / rebuild: the ingest agent re-processes everything
  python3 run_pipeline.py --fresh         # delete every agent's workspace and the storage data (generated only), then run
  python3 run_pipeline.py --status        # show the human task queue and holds across all agents
  python3 run_pipeline.py --test          # run every agent's test suite
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time

# Print UTF-8 on every OS (the Windows console and pipes may otherwise use a legacy code page).
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
STORAGE_LAYER = os.path.normpath(os.path.join(HERE, "..", "Storage Layer"))
# Child processes always speak UTF-8 (Windows pipes otherwise use the ANSI code page).
UTF8_ENV = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")

STAGES = [  # (job, folder, script, consumes -> emits)
    ("1 ingest", "Ingest Agent", "ingest_agent.py", "Data Sources -> doc.normalized"),
    ("2 phi", "PHI scan and scrub Agent", "phi_agent.py", "doc.normalized -> doc.scrubbed"),
    ("3 language", "Language Agent", "language_agent.py", "doc.scrubbed -> doc.language_checked"),
    ("4 dedupe", "Remove Duplicates Agent", "dedupe_agent.py", "doc.language_checked -> units.deduped"),
    ("5 classify", "Classify and tag Agent", "classify_agent.py", "units.deduped -> units.tagged"),
    ("6 readiness", "Redainess checks Agent", "readiness_agent.py", "units.tagged -> units.ready"),
    ("7 embed-index", "Embed and index agent", "index_agent.py", "units.ready -> units.indexed_staging"),
    ("8 governance", "../Governance", "governance_agent.py", "units.indexed_staging -> review cases (people decide) -> governance.approved"),
    ("9 promote", "Embed and index agent", "index_agent.py --promote", "governance.approved -> serving index"),
]


def run_stage(folder, script, args):
    t = time.time()
    parts = script.split()
    p = subprocess.run([sys.executable, parts[0], *parts[1:], *args], cwd=os.path.join(HERE, folder), capture_output=True,
                       encoding="utf-8", errors="replace", env=UTF8_ENV)
    return p.returncode, p.stdout, p.stderr, time.time() - t


def tasks_and_holds():
    out = []
    for job, folder, _, _ in STAGES:
        if job.startswith("9"):
            continue
        ws = os.path.join(HERE, folder, "workspace")
        tasks = []
        tp = os.path.join(ws, "tasks", "human_tasks.jsonl")
        if os.path.isfile(tp):
            with open(tp, encoding="utf-8") as f:
                tasks = [json.loads(l) for l in f if l.strip()]
        holds = {}
        for name in ("holds.json",):
            hp = os.path.join(ws, "knowledge_store", name)
            if os.path.isfile(hp):
                with open(hp, encoding="utf-8") as f:
                    holds = json.load(f)
        if job.startswith("8"):   # governance: open review cases
            cp = os.path.join(ws, "knowledge_store", "cases.json")
            if os.path.isfile(cp):
                with open(cp, encoding="utf-8") as f:
                    holds = {k: v for k, v in json.load(f).items() if v["status"] in ("open", "escalated")}
        if job.startswith("2"):   # the PHI agent keeps holds in its item store
            ip = os.path.join(ws, "knowledge_store", "items.json")
            if os.path.isfile(ip):
                with open(ip, encoding="utf-8") as f:
                    holds = {k: v for k, v in json.load(f).items() if v.get("status") == "held"}
        out.append((job, folder, tasks, holds))
    return out


def status():
    """The human task queue, read from the storage layer's knowledge store (every agent publishes its tasks there)."""
    sys.path.insert(0, STORAGE_LAYER)
    from storagekit import Storage
    st = Storage(os.path.join(STORAGE_LAYER, "data"), "orchestrator")
    tasks = st.knowledge.tasks()
    held = {job: len(h) for job, _, _, h in tasks_and_holds()}
    print("\nHuman task queue (storage layer · knowledge store)\n")
    for job, folder, _, _ in STAGES:
        if job.startswith("9"):
            continue
        agent = {"1": "ingest", "2": "phi", "3": "language", "4": "dedupe", "5": "classify", "6": "readiness", "7": "embed-index",
                 "8": "governance"}[job[0]]
        mine = [t for t in tasks if t["agent"] == agent]
        by_role = {}
        for t in mine:
            by_role[t["assignee_role"]] = by_role.get(t["assignee_role"], 0) + 1
        roles = ", ".join(f"{r}: {n}" for r, n in sorted(by_role.items())) or "none"
        print(f"  {job:<14} tasks {len(mine):>3}  ({roles})  · {'open cases' if job.startswith('8') else 'currently held'} {held.get(job, 0)}")
    s = st.stats()
    ok, n, _ = st.audit.verify()
    print(f"\n  {len(tasks)} open task(s). Each agent's `--review` shows its held items; `--resolve` records a decision.")
    print(f"  Storage: {s['content.objects']} objects · {s['workflow.events']} events · {s['knowledge.units']} units · "
          f"{s['retrieval.vectors']} staging vectors · {s['retrieval.edges']} graph edges · audit {n} records {'verified' if ok else 'BROKEN'}")
    print("  Inspect it with: python3 \"../Storage Layer/storage.py\" status | doc <item_key> | search \"question\" | tasks")


def main():
    ap = argparse.ArgumentParser(description="Run the knowledge pipeline agents in order")
    ap.add_argument("--backfill", action="store_true")
    ap.add_argument("--fresh", action="store_true", help="delete every agent's workspace first (generated output only)")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--test", action="store_true")
    a = ap.parse_args()

    if a.status:
        status()
        return 0
    if a.test:
        failed = 0
        suites = ([("0 storage", "../Storage Layer", None, None)] + [x for x in STAGES if not x[0].startswith("9")]
                  + [("10 answers", "../Answer Engine", None, None), ("11 web UI", "../UI", None, None)])
        total = 0
        for job, folder, _, _ in suites:
            p = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=os.path.join(HERE, folder),
                               capture_output=True, encoding="utf-8", errors="replace", env=UTF8_ENV)
            last = [l for l in p.stderr.splitlines() if l.startswith(("Ran ", "OK", "FAILED"))]
            print(f"  {job:<14} {' · '.join(last)}")
            total += int(last[0].split()[1]) if last and last[0].startswith("Ran ") else 0
            failed += p.returncode != 0
        print(f"\n  {total} tests, {'all passed' if not failed else f'{failed} suite(s) FAILED'}")
        backups = os.path.join(HERE, "..", "UI", "workspace", "source_backups")
        if os.path.isdir(backups) and os.listdir(backups):
            print("  note: Data Sources were edited in the web UI. The agent tests expect the shipped documents; run\n"
                  "        `python3 run_prototype.py --reset-sources` and then `--fresh` to put them back.")
        return 1 if failed else 0
    if a.fresh:
        try:
            clear_generated()
        except PermissionError as e:   # Windows: a file is still open in another program
            print(f"Could not delete {e.filename}: it is open in another program.\n"
                  "Close other prototype windows (for example the web UI's terminal) and run --fresh again.")
            return 1
    return run_all(a)


def clear_generated():
    for _, folder, _, _ in STAGES:
        for gen in ("workspace", "ui_feed", "inbox"):
            ws = os.path.join(HERE, folder, gen)
            if os.path.isdir(ws):
                shutil.rmtree(ws)
    for d in (os.path.join(STORAGE_LAYER, "data"), os.path.join(HERE, "..", "Answer Engine", "workspace")):
        if os.path.isdir(d):
            shutil.rmtree(d)
    ui_ws = os.path.join(HERE, "..", "UI", "workspace")      # tickets and task status; source backups are kept
    for name in (os.listdir(ui_ws) if os.path.isdir(ui_ws) else []):
        if name != "source_backups":
            path = os.path.join(ui_ws, name)
            shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
    print("removed every agent's workspace, the storage layer's data and the UI's working state (generated output only)")


def run_all(a):
    print(f"Pipeline run {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    for job, folder, script, flow in STAGES:
        args = ["--mode", "backfill"] if (a.backfill or a.fresh) and job.startswith("1") else []
        code, out, err, secs = run_stage(folder, script, args)
        lines = [l.strip() for l in out.splitlines()[1:] if l.strip() and not l.startswith("workspace:")]
        print(f"■ {job:<14} {flow}   ({secs:.1f}s)")
        for l in lines:
            print(f"    {l}")
        if code != 0:
            print(f"\nSTOPPED at {job}: {err.strip() or 'exit code ' + str(code)}")
            return code
    status()
    return 0


if __name__ == "__main__":
    sys.exit(main())
