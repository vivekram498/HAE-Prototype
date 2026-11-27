# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Test helper: build the real upstream chain (ingest -> phi -> ... -> the agent under test) in temporary folders.

Every agent is run in-process from its own folder, so tests exercise the genuine event + pointer hand-offs between agents.
"""
import glob
import hashlib
import importlib.util
import os
import sys
import tempfile

AGENTS_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.normpath(os.path.join(AGENTS_DIR, "..", "Data Sources"))
STORAGE_LAYER = os.path.normpath(os.path.join(AGENTS_DIR, "..", "Storage Layer"))
PRINCIPAL = {"language": "language", "dedupe": "dedupe", "classify": "classify", "readiness": "readiness", "index": "embed-index"}
if STORAGE_LAYER not in sys.path:
    sys.path.insert(0, STORAGE_LAYER)
AS_OF = "2026-11-27"
ORDER = [("language", "Language Agent", "language_agent.py", "LanguageAgent"),
         ("dedupe", "Remove Duplicates Agent", "dedupe_agent.py", "DedupeAgent"),
         ("classify", "Classify and tag Agent", "classify_agent.py", "ClassifyAgent"),
         ("readiness", "Redainess checks Agent", "readiness_agent.py", "ReadinessAgent"),
         ("index", "Embed and index agent", "index_agent.py", "IndexAgent")]


def load(folder, script, name):
    path = os.path.join(AGENTS_DIR, folder)
    if path not in sys.path:
        sys.path.insert(0, path)
    spec = importlib.util.spec_from_file_location(f"{name}_mod", os.path.join(path, script))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, path


def agent_class(job):
    for j, folder, script, cls in ORDER:
        if j == job:
            mod, path = load(folder, script, j)
            return getattr(mod, cls), path
    raise KeyError(job)


def storage(st, principal):
    from storagekit import Storage
    return Storage(st, principal)


def build(upto):
    """Run ingest, PHI and every job before `upto` through a temporary storage layer. Returns {job: workspace, 'storage': dir, 'tmp': dir}."""
    tmp = tempfile.mkdtemp(prefix="chain-")
    ws = {"tmp": tmp, "storage": os.path.join(tmp, "storage")}
    ing = os.path.join(AGENTS_DIR, "Ingest Agent")
    sys.path.insert(0, ing)
    import ingest_agent
    from ingestlib.boundary import Boundary as IB
    ws["ingest"] = os.path.join(tmp, "ingest")
    ingest_agent.IngestAgent(IB(ing, DATA, ws["ingest"]), storage(ws["storage"], "ingest")).run(mode="backfill")
    sys.path.remove(ing)
    phi = os.path.join(AGENTS_DIR, "PHI scan and scrub Agent")
    sys.path.insert(0, phi)
    import phi_agent
    from philib.boundary import Boundary as PB
    ws["phi"] = os.path.join(tmp, "phi")
    phi_agent.PhiAgent(PB(phi, storage(ws["storage"], "phi"), ws["phi"])).run()
    sys.path.remove(phi)
    for job, folder, script, cls in ORDER:
        if job == upto:
            break
        C, path = agent_class(job)
        from agentkit.boundary import Boundary
        ws[job] = os.path.join(tmp, job)
        C(Boundary(path, storage(ws["storage"], PRINCIPAL[job]), ws[job]), {"as_of": AS_OF}).run()
    return ws


def tree_hash(root):
    h = hashlib.sha256()
    for p in sorted(glob.glob(os.path.join(root, "**", "*"), recursive=True)):
        if os.path.isfile(p):
            h.update(p.encode())
            with open(p, "rb") as f:
                h.update(f.read())
    return h.hexdigest()


def jl(path):
    import json
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def load_json(path):
    import json
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def all_text(root):
    out = []
    for p in glob.glob(os.path.join(root, "**", "*"), recursive=True):
        if os.path.isfile(p):
            with open(p, encoding="utf-8", errors="replace") as f:
                out.append(f.read())
    return "\n".join(out)
