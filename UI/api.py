# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""The UI's API: connects the web screens to every prototype component (no networking imports; server.py serves it).

Customer   -> Answer Engine (serving-only answers, channel rendering, feedback)
Governance -> Governance agent (cases, gates), every pipeline agent's holds (--resolve), tickets, source edits
Admin      -> storage layer metrics, answer log, settings (within Answer Engine guardrails), pipeline runs, evaluation, tests, reports
Every human action is executed by the component that owns it (agent CLIs, the governance agent), never by the UI itself.
"""
import csv
import gc
import glob
import io
import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
PROTO = os.path.dirname(HERE)
AGENTS = os.path.join(PROTO, "Agents")
GOV = os.path.join(PROTO, "Governance")
LAYER = os.path.join(PROTO, "Storage Layer")
ENGINE = os.path.join(PROTO, "Answer Engine")
WS = os.path.join(HERE, "workspace")
for p in (LAYER, ENGINE, HERE, GOV):
    if p not in sys.path:
        sys.path.insert(0, p)

import cli  # noqa: E402
import flow  # noqa: E402
import jobs  # noqa: E402
import sources  # noqa: E402
from storagekit import Storage  # noqa: E402

LOCK = threading.RLock()   # one human action / pipeline run at a time (re-entrant: a demo step runs actions while holding it)
AGENT_CLI = {"ingest": ("Ingest Agent", "ingest_agent.py"), "phi": ("PHI scan and scrub Agent", "phi_agent.py"),
             "language": ("Language Agent", "language_agent.py"), "dedupe": ("Remove Duplicates Agent", "dedupe_agent.py"),
             "classify": ("Classify and tag Agent", "classify_agent.py"), "readiness": ("Redainess checks Agent", "readiness_agent.py"),
             "embed-index": ("Embed and index agent", "index_agent.py")}
DECISION_LABELS = {"keep": "Keep both", "merge": "Merge", "drop": "Drop", "accept": "Accept suggestion", "recertify": "Re-certify",
                   "mask": "Mask as PHI", "not_phi": "Not PHI", "accept_recall": "Accept recall change"}


# ====================================================================== helpers
def jload(path, default=None):
    if not os.path.isfile(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def jlines(path):
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def append_line(path, rec):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def run(args, cwd, timeout=900):
    # UTF-8 everywhere: on Windows, pipes otherwise use the ANSI code page and the agents' output (■ › →) would not encode
    p = subprocess.run([sys.executable, *args], cwd=cwd, capture_output=True, encoding="utf-8", errors="replace",
                       env=dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8"), timeout=timeout)
    return p.returncode, p.stdout, p.stderr


def console(tag, msg):
    """One line in the launcher's terminal window: the CLI view of everything the UI sets off (inside a job: the job's live output)."""
    j = jobs.current()
    if j:
        j.log(msg, tag)
        return
    try:
        print(f"{time.strftime('%H:%M:%S')}  {tag:<11} {msg}", flush=True)
    except (OSError, ValueError):   # no console (pythonw) or closed pipe
        pass


def users():
    return jload(os.path.join(HERE, "users.json"))["users"]


def user(uid):
    u = next((u for u in users() if u["user_id"] == uid), None)
    if not u:
        raise ValueError("unknown user")
    return u


_REQ = threading.local()   # storage handles opened while serving one request; closed when it ends (Windows locks open files)


def _track(obj):
    if not hasattr(_REQ, "open"):
        _REQ.open = []
    _REQ.open.append(obj)
    return obj


def close_request_handles():
    for obj in getattr(_REQ, "open", []):
        try:
            obj.close()
        except Exception:  # noqa: BLE001
            pass
    _REQ.open = []


def storage(principal="operator"):
    return _track(Storage(os.path.join(LAYER, "data"), principal))


def gov_guard():
    with open(os.path.join(GOV, "guardrails.md"), encoding="utf-8") as f:
        pol = json.loads(re.search(r"```json\s*(\{.*?\})\s*```", f.read(), re.S).group(1))
    return pol, [re.compile(p) for p in pol["input_guard_patterns"]]


def guard_ok(text):
    _, guard = gov_guard()
    if text and any(p.search(text) for p in guard):
        bump("input_guard_blocks")
        return False
    return True


def bump(name, n=1):
    path = os.path.join(WS, "counters.json")
    c = jload(path, {})
    c[name] = c.get(name, 0) + n
    os.makedirs(WS, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(c, f)


def task_status():
    return jload(os.path.join(WS, "task_status.json"), {})


def set_task_status(tid, status, by):
    st = task_status()
    st[tid] = {"status": status, "by": by, "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}
    os.makedirs(WS, exist_ok=True)
    with open(os.path.join(WS, "task_status.json"), "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)


def pipeline(fresh=False):
    close_request_handles()
    gc.collect()   # release every SQLite handle before a rebuild deletes the files (required on Windows)
    code, out, err = run(["run_pipeline.py"] + (["--fresh"] if fresh else []), AGENTS)
    return {"ok": code == 0, "output": out[-6000:], "error": err[-2000:]}


def summarize(out):
    return "\n".join(l for l in out.splitlines() if l.strip().startswith(("■", "promoted", "retired", "scheduled", "scrubbed", "case_", "published",
                                                                          "language_checked", "unique", "tagged", "ready", "not_ready", "indexed")))[:2500]


# ====================================================================== customer
def engine():
    from answer_engine import AnswerEngine
    return _track(AnswerEngine())


def answer(body):
    q = (body.get("question") or "").strip()
    if not q or len(q) > 500:
        return 400, {"error": "ask a question (up to 500 characters)"}
    a = engine().answer(q, body.get("channel") or "member_chat")
    if a["status"] == "answered":
        console("answer", f"{a['channel']:<11} answered from {a['citation']['unit_id']} (confidence {a['confidence']})")
    else:
        console("answer", f"{a['channel']:<11} I don't know ({a['reason']})" + ("" if a["channel"] == "advocate" else " -> advocate hand-off"))
        if a["channel"] != "advocate":
            a["handoff_id"] = record_handoff(a)
    return 200, a


def handoffs():
    st = task_status()
    out = []
    for h in jlines(os.path.join(WS, "handoffs.jsonl")):
        h = dict(h)
        h.update(st.get(h["handoff_id"], {}) and {"status": st[h["handoff_id"]]["status"], "resolved_by": st[h["handoff_id"]]["by"]} or {})
        out.append(h)
    return list(reversed(out))


def record_handoff(a, _question=None):
    """An "I don't know" on a customer channel goes to the advocate queue (scrubbed question only, never the original)."""
    hid = "H-" + uuid.uuid4().hex[:8]
    append_line(os.path.join(WS, "handoffs.jsonl"), {"handoff_id": hid, "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "channel": a["channel"],
                                                    "interaction_id": a["interaction_id"], "question_scrubbed": a["question_scrubbed"],
                                                    "language": a.get("language"), "reason": a.get("reason"), "related": a.get("related") or [],
                                                    "status": "open"})
    return hid


def feedback(body):
    if body.get("comment") and not guard_ok(body["comment"]):
        return 422, {"error": "input guard: the comment looks like PHI or personal information"}
    tid = engine().feedback(body.get("interaction_id") or "", body.get("kind") or "", body.get("unit_id"))
    return 200, {"task_id": tid, "note": "sent to the knowledge reviewer's queue" if tid else "thanks"}


# ====================================================================== queues (every component's hand-offs, by role)
def gov_cases():
    return jload(os.path.join(GOV, "workspace", "knowledge_store", "cases.json"), {})


def agent_ws(agent):
    return os.path.join(AGENTS, AGENT_CLI[agent][0], "workspace")


def ui_tickets():
    """Correction tickets from governance plus those opened in the UI, with their current status."""
    st = task_status()
    out = []
    for t in jlines(os.path.join(GOV, "workspace", "tickets", "tickets.jsonl")) + jlines(os.path.join(WS, "tickets.jsonl")):
        t = dict(t)
        t["status"] = st.get(t["ticket_id"], {}).get("status", t.get("status", "open"))
        out.append(t)
    return out


def queue(role, uid=None):
    items = []
    st = task_status()
    cases = gov_cases()
    # -------- governance gates
    for c in cases.values():
        if c["status"] not in ("open", "escalated"):
            continue
        for g in c["gates"]:
            if g["gate"] == role and g["status"] == "pending":
                editable = c["item_key"].startswith(("ServiceNow:", "Confluence:"))
                acts = [{"decision": "approve", "label": "Approve" + (" & sign" if role in ("legal", "clinical") else ""),
                         "reauth": role in ("legal", "clinical"), "primary": True},
                        {"decision": "request_changes", "label": "Request changes", "needs": ["reason_code", "comment"]},
                        {"decision": "reject", "label": "Reject", "needs": ["reason_code"]},
                        {"decision": "escalate", "label": "Escalate"},
                        {"decision": "edit", "label": "Edit content" if editable else "Suggest an edit", "editor": True},
                        {"decision": "merge", "label": "Merge into…", "needs": ["target"]},
                        {"decision": "add_verbatim", "label": "Add verbatim", "needs": ["text", "lang", "label"]},
                        {"decision": "retag", "label": "Correct tags", "needs": ["intent", "audience"]},
                        {"decision": "comment", "label": "Comment", "needs": ["comment"]}]
                items.append({"id": c["case_id"], "kind": "governance_gate", "source": "governance", "role": role, "gate": role,
                              "title": f"{c['title']} › {c['heading']}", "subject": c["unit_id"], "item_key": c["item_key"],
                              "reason": f"{role.replace('_', ' ')} approval", "editable": editable, "tags": c["package"]["tags"],
                              "priority": c["priority"], "due": g["due"], "assignee": g["assignee"], "mine": g["assignee"] == uid,
                              "summary": c["package"]["summary"]["text"], "actions": acts})
    # -------- pipeline agents' holds
    holds = {a: jload(os.path.join(agent_ws(a), "knowledge_store", "holds.json"), {}) for a in ("dedupe", "classify", "readiness", "embed-index")}
    role_of = {("dedupe", "near_duplicate"): ("knowledge_reviewer", ["keep", "merge", "drop"]),
               ("dedupe", "conflict_of_authority"): ("content_owner", ["keep", "merge", "drop"]),
               ("classify", "low_confidence"): ("author", ["accept", "drop"]),
               ("classify", "applicability_unconfirmed"): ("author", ["accept", "drop"]),
               ("readiness", "not_ready"): ("content_owner", ["recertify"]),
               ("embed-index", "recall_drop"): ("knowledge_ops", ["accept_recall"])}
    for agent, hs in holds.items():
        for subject, h in hs.items():
            r, decisions = role_of.get((agent, h["reason"]), (None, []))
            if r == role:
                items.append({"id": f"{agent}|{subject}", "kind": "agent_hold", "source": agent, "role": role, "title": subject,
                              "subject": subject, "reason": h["reason"].replace("_", " "), "detail": h.get("detail", ""), "since": h.get("since"),
                              "item_key": subject.split("#")[0], "editable": subject.startswith(("ServiceNow:", "Confluence:")),
                              "actions": [{"decision": d, "label": DECISION_LABELS[d]} for d in decisions] +
                                         ([{"decision": "retag", "label": "Correct tags", "needs": ["intent", "audience"]}] if agent == "classify" else []) +
                                         [{"decision": "ticket", "label": "Fix at source (ticket)", "needs": ["comment"]}] +
                                         ([{"decision": "edit", "label": "Edit at source", "editor": True}]
                                          if subject.startswith(("ServiceNow:", "Confluence:")) and role in ("author", "content_owner") else [])})
    if role == "privacy_reviewer":
        for key, rec in jload(os.path.join(agent_ws("phi"), "knowledge_store", "items.json"), {}).items():
            if rec.get("status") == "held":
                items.append({"id": f"phi|{key}", "kind": "agent_hold", "source": "phi", "role": role, "title": key, "subject": key,
                              "reason": rec["reason"].replace("_", " "), "detail": "Open the review to see the uncertain values (on screen only).",
                              "review": True, "actions": [{"decision": "mask", "label": "Mask as PHI"}, {"decision": "not_phi", "label": "Not PHI"}]})
    # -------- tasks that need a person but have no hold (language, ingest)
    if role in ("legal", "translation_reviewer"):
        for t in jlines(os.path.join(agent_ws("language"), "tasks", "human_tasks.jsonl")):
            if t["assignee_role"] != role or st.get(t["task_id"], {}).get("status") == "done":
                continue
            if t["reason"] == "missing_es_verbatim":
                acts = [{"decision": "add_verbatim", "label": "Add Spanish verbatim", "needs": ["text", "lang", "label"], "lang": "es"}]
                why = "Verbatim text has no Spanish version: Legal supplies it (never AI-translated)"
            else:
                acts = [{"decision": "ticket", "label": "Request fix at source", "needs": ["comment"]}, {"decision": "dismiss", "label": "Facts are fine"}]
                why = "The Spanish and English versions don't have the same numbers"
            items.append({"id": f"task|{t['task_id']}", "kind": "task", "source": "language", "role": role, "title": t["subject"],
                          "subject": t["subject"], "reason": t["reason"].replace("_", " "), "detail": why, "actions": acts})
    if role in ("security_reviewer", "content_owner"):
        want = "injection_suspected" if role == "security_reviewer" else "parse_failed"
        for q in glob.glob(os.path.join(agent_ws("ingest"), "quarantine", "*.json")):
            rec = jload(q)
            if rec["reason"] != want or st.get("q|" + rec["item_key"], {}).get("status") == "done":
                continue
            items.append({"id": f"q|{rec['item_key']}", "kind": "quarantine", "source": "ingest", "role": role, "title": rec["item_key"],
                          "subject": rec["item_key"], "reason": rec["reason"].replace("_", " "),
                          "detail": "Quarantined at ingest: " + ("text that looks like instructions to an AI" if want == "injection_suspected"
                                                                 else "the file can't be opened"),
                          "actions": [{"decision": "ticket", "label": "Ask the owner to fix the source", "needs": ["comment"]},
                                      {"decision": "dismiss", "label": "Acknowledge"}]})
    if role in ("knowledge_reviewer",):
        for t in storage().knowledge.tasks("knowledge_reviewer"):
            if t["reason"].startswith("channel_feedback") and st.get(t["task_id"], {}).get("status") != "done":
                items.append({"id": f"fb|{t['task_id']}", "kind": "feedback", "source": "answer-engine", "role": role, "title": t["subject"],
                              "subject": t["subject"], "reason": t["reason"].replace("_", " "), "detail": "Feedback from a channel on a served answer",
                              "actions": [{"decision": "dismiss", "label": "Reviewed"},
                                          {"decision": "ticket", "label": "Fix at source (ticket)", "needs": ["comment"]}]})
    if role in ("author", "content_owner"):
        for t in ui_tickets():
            if t["status"] != "open":
                continue
            if t.get("for_role") and t["for_role"] != role:
                continue
            editable = t["item_key"].startswith(("ServiceNow:", "Confluence:"))
            items.append({"id": f"ticket|{t['ticket_id']}", "kind": "ticket", "item_key": t["item_key"], "editable": editable, "source": "governance" if t.get("case_id") else "ui", "role": role,
                          "title": t["item_key"], "subject": t["item_key"], "reason": f"correction ticket · {t.get('reason_code', '')}",
                          "detail": t.get("requested_change") or "", "suggested": t.get("suggested_text"), "ticket": t,
                          "actions": ([{"decision": "edit_source", "label": "Edit at source", "editor": True}] if editable else []) +
                                     [{"decision": "ticket_done", "label": "Mark done"}]})
    if role == "advocate":
        for h in handoffs():
            if h["status"] != "open":
                continue
            items.append({"id": f"handoff|{h['handoff_id']}", "kind": "handoff", "source": h["channel"], "role": role, "title": h["question_scrubbed"],
                          "subject": h["handoff_id"], "reason": "I don't know → hand-off", "detail": h.get("reason") or "", "since": h["ts"],
                          "related": h.get("related"), "actions": [{"decision": "resolve_handoff", "label": "Answered the member", "primary": True},
                                                                   {"decision": "knowledge_gap", "label": "Report a knowledge gap", "needs": ["comment"]}]})
    if role == "knowledge_ops":
        for c in cases.values():
            if c["status"] == "escalated":
                items.append({"id": c["case_id"], "kind": "info", "source": "governance", "role": role, "title": f"{c['title']} › {c['heading']}",
                              "subject": c["unit_id"], "reason": "escalated case", "detail": "A reviewer escalated this case", "actions": []})
    items.sort(key=lambda i: (not i.get("mine", False), i.get("priority") != "high", i["title"]))
    return items


def queue_counts():
    roles = ["knowledge_reviewer", "legal", "clinical", "author", "content_owner", "privacy_reviewer", "translation_reviewer",
             "security_reviewer", "knowledge_ops", "advocate"]
    return {r: len(queue(r)) for r in roles}


# ====================================================================== human actions (executed by the owning component)
def item_subject(item):
    """The source item (or unit) a queue item is about. Language tasks are keyed by task id, so look up their subject."""
    kind, rest = item.split("|", 1)
    if kind == "task":
        t = next((t for t in jlines(os.path.join(agent_ws("language"), "tasks", "human_tasks.jsonl")) if t["task_id"] == rest), None)
        if t:
            return t["subject"]
    return rest


def act(body):
    uid = body.get("user_id")
    u = user(uid)
    item = body.get("item_id", "")
    d = body.get("decision")
    comment = (body.get("comment") or "").strip()
    if comment and not guard_ok(comment):
        return 422, {"error": "input guard: the comment looks like PHI or personal information"}
    with LOCK:
        if d in EXTRA_ACTIONS:
            return extra_action(u, item, d, body, comment)
        # ---- governance gate decision: governance agent validates, then promote flows approved units to serving
        if item.startswith("GC-"):
            sys.path.insert(0, GOV)
            from governance_agent import append_decision
            cfg = jload(os.path.join(GOV, "config.json"))
            gate = body.get("gate") or next((g["gate"] for g in gov_cases().get(item, {}).get("gates", [])
                                             if g["status"] == "pending" and g["gate"] in u["roles"]), None)
            did = append_decision(cfg, {"case_id": item, "gate": gate, "user_id": uid, "decision": d,
                                        "reason_code": body.get("reason_code"), "comment": comment or None, "reauth": bool(body.get("reauth")),
                                        "channel": "web-ui"})
            run(["governance_agent.py"], GOV)
            res = [r for r in jlines(os.path.join(GOV, "workspace", "inbox_results.jsonl")) if r.get("decision_id") == did]
            res = res[-1] if res else {"status": "unknown", "reason": "no result"}
            promo = ""
            if res["status"] == "accepted":
                _, promo, _ = run(["index_agent.py", "--promote"], os.path.join(AGENTS, "Embed and index agent"))
                run(["governance_agent.py"], GOV)
            case = gov_cases().get(item, {})
            console("governance", f"{u['name']} {d} {item} ({gate}): {res['status']}" + (f" - {res.get('reason')}" if res.get("reason") else "")
                    + (f" -> case {case.get('status')}" if res["status"] == "accepted" else ""))
            if "promoted_to_serving" in promo:
                console("promote", " ".join(promo.split())[:120])
            return (200 if res["status"] == "accepted" else 409), {"result": res, "case_status": case.get("status"),
                                                                   "gates": [{k: g[k] for k in ("gate", "status", "decided_by")} for g in case.get("gates", [])],
                                                                   "promote": promo.strip()}
        # ---- a pipeline agent's hold: the agent records the decision, then the pipeline carries it downstream
        if item.split("|")[0] in AGENT_CLI and d in DECISION_LABELS:
            agent, subject = item.split("|", 1)
            folder, script = AGENT_CLI[agent]
            code, out, err = run([script, "--resolve", subject, "--decision", d, "--reviewer", uid], os.path.join(AGENTS, folder))
            if code != 0:
                return 409, {"error": (err or out).strip()}
            console(agent, f"{u['name']}: {subject} -> {d}; running the pipeline")
            p = pipeline()
            return 200, {"result": out.strip(), "pipeline": summarize(p["output"])}
        # ---- correction tickets
        if d == "ticket":
            subject = item_subject(item)
            key = subject.split("#")[0]
            tid = "CT-" + uuid.uuid4().hex[:8]
            append_line(os.path.join(WS, "tickets.jsonl"), {"ticket_id": tid, "opened": time.strftime("%Y-%m-%dT%H:%M:%S"), "item_key": key,
                                                             "unit_id": subject if "#" in subject else None, "reason_code": body.get("reason_code") or "other",
                                                             "requested_change": comment, "requested_by": uid, "status": "open", "origin": item})
            if item.split("|")[0] in ("task", "q", "fb"):
                set_task_status(item.split("|", 1)[1] if not item.startswith("q|") else item, "done", uid)
            return 200, {"ticket_id": tid, "note": "correction ticket opened for the author / content owner"}
        if d == "dismiss":
            set_task_status(item.split("|", 1)[1] if item.startswith(("task|", "fb|")) else item, "done", uid)
            return 200, {"note": "recorded"}
        if d == "ticket_done":
            set_task_status(item.split("|", 1)[1], "done", uid)
            return 200, {"note": "ticket closed"}
        if d == "edit_source":
            if "author" not in u["roles"] and "content_owner" not in u["roles"]:
                return 403, {"error": "only authors and content owners edit sources"}
            tid = item.split("|", 1)[1]
            t = next((t for t in ui_tickets() if t["ticket_id"] == tid), None)
            if not t:
                return 404, {"error": "no such ticket"}
            _, guard = gov_guard()
            try:
                stamp = sources.apply(t["item_key"], body.get("text") or "", u["name"], guard)
            except sources.SourceError as e:
                return 409, {"error": str(e)}
            set_task_status(tid, "applied", uid)
            p = pipeline()
            return 200, {"note": f"source updated (backup {stamp}); the pipeline picked up the new version and it now goes through review again",
                         "pipeline": summarize(p["output"])}
    return 400, {"error": "unknown action"}


EXTRA_ACTIONS = {"edit", "merge", "add_verbatim", "retag", "comment", "resolve_handoff", "knowledge_gap"}
EDIT_ROLES = {"knowledge_reviewer", "author", "content_owner", "legal", "clinical"}


def new_ticket(**fields):
    tid = "CT-" + uuid.uuid4().hex[:8]
    append_line(os.path.join(WS, "tickets.jsonl"), {"ticket_id": tid, "opened": time.strftime("%Y-%m-%dT%H:%M:%S"), "status": "open", **fields})
    return tid


def subject_of(item):
    """(item_key, unit_id) for any queue item id: a governance case, an agent hold, a task, a ticket."""
    if item.startswith("GC-"):
        c = gov_cases().get(item) or {}
        return c.get("item_key"), c.get("unit_id")
    if item.startswith("ticket|"):
        t = next((t for t in ui_tickets() if t["ticket_id"] == item.split("|", 1)[1]), {})
        return t.get("item_key"), t.get("unit_id")
    subj = item_subject(item) if "|" in item else item
    return subj.split("#")[0], subj if "#" in subj else None


def extra_action(u, item, d, body, comment):
    uid, name = u["user_id"], u["name"]
    key, unit_id = subject_of(item)
    if d == "comment":
        if not comment:
            return 400, {"error": "write a comment"}
        append_line(os.path.join(WS, "notes.jsonl"), {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "item": item, "unit_id": unit_id, "user_id": uid,
                                                     "name": name, "text": comment})
        console("comment", f"{name} on {unit_id or item}: {comment[:80]}")
        return 200, {"note": "comment added to the case discussion"}
    if d == "resolve_handoff":
        set_task_status(item.split("|", 1)[1], "resolved", uid)
        console("advocate", f"{name} answered hand-off {item.split('|', 1)[1]}")
        return 200, {"note": "hand-off closed"}
    if d == "knowledge_gap":
        h = next((h for h in handoffs() if h["handoff_id"] == item.split("|", 1)[1]), {})
        tid = new_ticket(item_key="Knowledge gap", for_role="content_owner", reason_code="missing_content", requested_by=uid, origin=item,
                         requested_change=f"Members ask: \"{h.get('question_scrubbed', '')}\" and there is no approved answer. {comment}".strip())
        set_task_status(item.split("|", 1)[1], "gap_reported", uid)
        console("advocate", f"{name} reported a knowledge gap -> ticket {tid} for the content owner")
        return 200, {"ticket_id": tid, "note": "knowledge-gap ticket sent to the content owner"}
    if not EDIT_ROLES & set(u["roles"]):
        return 403, {"error": "only reviewers, authors, content owners, Legal and Clinical can do this"}
    if d == "retag":
        if not unit_id:
            return 400, {"error": "tags belong to a unit; open a unit's case or hold"}
        folder, script = AGENT_CLI["classify"]
        args = [script, "--retag", unit_id, "--reviewer", uid] + (["--intent", body["intent"]] if body.get("intent") else []) + \
               (["--audience", body["audience"]] if body.get("audience") else [])
        code, out, err = run(args, os.path.join(AGENTS, folder))
        if code != 0:
            return 409, {"error": (err or out).strip().replace("REFUSED: ", "")}
        if comment:
            append_line(os.path.join(WS, "notes.jsonl"), {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "item": item, "unit_id": unit_id, "user_id": uid,
                                                         "name": name, "text": f"Tags corrected: {comment}"})
        p = pipeline()
        console("retag", f"{name} corrected tags on {unit_id}: intent {body.get('intent') or '='}, audience {body.get('audience') or '='}")
        return 200, {"note": "tags corrected by the classify agent; the pipeline re-ran and the case now shows the corrected tags",
                     "result": out.strip(), "pipeline": summarize(p["output"])}
    if d == "add_verbatim":
        text = (body.get("text") or body.get("text_es") or "").strip()
        label = body.get("label") or "Legal"
        lang = body.get("lang") or ("es" if body.get("text_es") else "en")
        if not text:
            return 400, {"error": "enter the verbatim text"}
        need = {"Legal": "legal", "Clinical": "clinical"}.get(label, "legal")
        if need not in u["roles"]:
            return 403, {"error": f"only {label} supplies {label} verbatim text (AI never writes or translates it)"}
        if not guard_ok(text):
            return 422, {"error": "input guard: the text looks like PHI or personal information"}
        tag = label + (", ES" if lang == "es" and label == "Clinical" else "")
        heading = "ES: verbatim" if lang == "es" else f"{label} verbatim"
        snippet = f'<h2>{heading}</h2>\n<p>Verbatim ({tag}): "{text}"</p>'
        tid = new_ticket(item_key=key, unit_id=unit_id, reason_code="missing_spanish" if lang == "es" else "wording_not_approved",
                         requested_change=f"Add {label}'s {'Spanish' if lang == 'es' else 'English'} verbatim text", suggested_text=snippet,
                         requested_by=uid, for_role="author", origin=item)
        if item.startswith("task|"):
            set_task_status(item.split("|", 1)[1], "done", uid)
        console("verbatim", f"{name} supplied {label} verbatim ({lang}) for {key} -> ticket {tid} for the author")
        return 200, {"ticket_id": tid, "note": f"{label} verbatim sent to the author as ticket {tid}: it goes live after the author adds it at the "
                                               f"source, the pipeline re-runs and the new version is approved"}
    if d == "merge":
        target = (body.get("target") or "").strip()
        if not target or not item.startswith("GC-"):
            return 400, {"error": "pick the unit to merge into"}
        from governance_agent import append_decision
        case = gov_cases()[item]
        gate = next((g["gate"] for g in case["gates"] if g["status"] == "pending" and g["gate"] in u["roles"]), None)
        did = append_decision(jload(os.path.join(GOV, "config.json")), {"case_id": item, "gate": gate, "user_id": uid, "decision": "reject",
                                                                       "reason_code": "duplicate", "comment": f"Merge into {target}. {comment}".strip(),
                                                                       "channel": "web-ui"})
        run(["governance_agent.py"], GOV)
        res = next((r for r in reversed(jlines(os.path.join(GOV, "workspace", "inbox_results.jsonl"))) if r.get("decision_id") == did), {})
        if res.get("status") != "accepted":
            return 409, {"result": res, "error": res.get("reason") or "refused"}
        tid = new_ticket(item_key=key, unit_id=unit_id, reason_code="duplicate", for_role="author", requested_by=uid, origin=item,
                         requested_change=f"Merge {unit_id} into {target}: move any facts that only this one has into {target}, then retire this one.")
        console("merge", f"{name} merged {unit_id} into {target} (case rejected as duplicate, ticket {tid})")
        return 200, {"result": res, "ticket_id": tid, "note": f"case closed as a duplicate of {target}; ticket {tid} asks the author to fold any unique facts in"}
    if d == "edit":
        text = body.get("text") or ""
        if not key:
            return 400, {"error": "nothing to edit"}
        if not key.startswith(("ServiceNow:", "Confluence:")):
            tid = new_ticket(item_key=key, unit_id=unit_id, reason_code="other", requested_change=comment or "Suggested edit from review",
                             suggested_text=text, requested_by=uid, for_role="author", origin=item)
            return 200, {"ticket_id": tid, "note": f"SharePoint files are Word/PDF/Excel: your suggested edit went to the author as ticket {tid}"}
        _, guard = gov_guard()
        try:
            stamp = sources.apply(key, text, name, guard)
        except sources.SourceError as e:
            return 409, {"error": str(e)}
        if item.startswith("ticket|"):
            set_task_status(item.split("|", 1)[1], "applied", uid)
        console("edit", f"{name} edited {key} at the source (backup {stamp}); running the pipeline")
        p = pipeline()
        return 200, {"note": f"saved to {key.split(':')[0]} as a new version by {name}. The pipeline picked it up and the new version is a new review "
                             "case (the old one is superseded). You edited it, so someone else must approve it (maker-checker).",
                     "pipeline": summarize(p["output"])}
    return 400, {"error": "unknown action"}


def similar(unit_id):
    """Units close to this one (any audience, staging or serving): the choices for "Merge into…"."""
    case = next((c for c in gov_cases().values() if c["unit_id"] == unit_id), None)
    text = (case["package"]["unit"]["heading"] + "\n" + case["package"]["unit"]["text"][:600]) if case else unit_id
    hits = engine().retrieve(text, ["member", "advocate", "internal", "all"], k=12, statuses=("serving", "staging"))
    seen, out = set(), []
    for h in hits:
        if h["unit_id"] == unit_id or h["unit_id"] in seen:
            continue
        seen.add(h["unit_id"])
        out.append({"unit_id": h["unit_id"], "heading": h.get("heading"), "title": h.get("title"), "intent": h.get("intent"),
                    "status": h.get("index_status"), "cosine": h["cosine"]})
    return out[:8]


def notes(item=None):
    rows = jlines(os.path.join(WS, "notes.jsonl"))
    return [n for n in rows if item is None or n["item"] == item or (n.get("unit_id") and n.get("unit_id") == item)]


# ====================================================================== details for the screens
def case_detail(case_id):
    c = gov_cases().get(case_id)
    return (200, c) if c else (404, {"error": "no such case"})


def unit_detail(unit_id):
    s = storage()
    key = unit_id.split("#")[0]
    out = {"unit_id": unit_id, "record": next((u for u in s.knowledge.units(key) if u["unit_id"] == unit_id), None)}
    for seq, ev in s.bus.read(["dedupe"]):
        if ev.get("item_key") == key and ev["event"] == "units.deduped":
            doc = s.objects.get_json(ev["pointer"])
            u = next((u for u in doc["units"] if u["unit_id"] == unit_id), None)
            if u:
                out["text"] = u["text"]
                out["heading"] = u["heading"]
    out["graph"] = s.graph.neighbors(unit_id)
    return 200, out


def phi_review():
    code, out, err = run(["phi_agent.py", "--review"], os.path.join(AGENTS, "PHI scan and scrub Agent"))
    return 200, {"text": out}


def source_detail(item_key):
    try:
        return 200, sources.get(item_key)
    except sources.SourceError as e:
        return 409, {"error": str(e)}


# ====================================================================== admin
def metrics():
    s = storage()
    st = s.stats()
    units = s.knowledge.units()
    fresh = {}
    for u in units:
        if u.get("freshness"):
            fresh[u["freshness"]] = fresh.get(u["freshness"], 0) + 1
    approvals = {}
    for u in units:
        if u.get("approval_status"):
            approvals[u["approval_status"]] = approvals.get(u["approval_status"], 0) + 1
    serving = s.db["retrieval.db"].q("SELECT COUNT(DISTINCT unit_id) FROM vectors WHERE status='serving'")[0][0]
    staging = s.db["retrieval.db"].q("SELECT COUNT(DISTINCT unit_id) FROM vectors WHERE status='staging'")[0][0]
    ans = [dict(r) for r in s.db["logs.db"].q("SELECT channel, abstained, latency_ms, unit_id FROM answer_log")]
    by_channel = {}
    for a in ans:
        c = by_channel.setdefault(a["channel"], {"answers": 0, "abstained": 0})
        c["answers"] += 1
        c["abstained"] += a["abstained"]
    lat = sorted(a["latency_ms"] for a in ans)
    runs = {}
    for r in s.db["logs.db"].q("SELECT agent, report FROM oplog ORDER BY id"):
        rep = json.loads(r["report"])
        dur = None
        try:
            from datetime import datetime
            dur = (datetime.strptime(rep["finished"], "%Y-%m-%dT%H:%M:%SZ") - datetime.strptime(rep["started"], "%Y-%m-%dT%H:%M:%SZ")).total_seconds()
        except (KeyError, ValueError, TypeError):
            pass
        runs.setdefault(r["agent"], []).append({"run_id": rep.get("run_id"), "seconds": dur, "counts": rep.get("counts", {})})
    phi_counts = {}
    for _, ev in s.bus.read(["phi"]):
        for k, v in (ev.get("phi_counts") or {}).items():
            phi_counts[k] = phi_counts.get(k, 0) + v
    ok, n, _ = s.audit.verify()
    gov_dash = jload(os.path.join(GOV, "ui_feed", "dashboard.json"), {})
    evaluation = jload(os.path.join(ENGINE, "workspace", "evaluation.json"))
    settings = jload(os.path.join(ENGINE, "settings.json"), {})
    norm_bytes = s.db["content.db"].q("SELECT COALESCE(SUM(size),0) FROM objects WHERE zone='normalized'")[0][0]
    tokens = norm_bytes / 4
    llm_steps = 6   # ingest clean-up, PHI context pass, language fact check, dedupe judge, classifier, readiness explainer (production design)
    cost = {"note": "Illustrative only: this prototype makes no LLM calls (actual cost $0). Estimate of a full pipeline run if the design's LLM steps were enabled.",
            "tokens_processed_per_run": int(tokens), "llm_steps": llm_steps, "rate_per_1k_tokens": settings.get("illustrative_cost_per_1k_tokens"),
            "estimated_cost_per_full_run": round(tokens * llm_steps / 1000 * float(settings.get("illustrative_cost_per_1k_tokens") or 0), 4),
            "answers_served_from_cache": None}
    counters = jload(os.path.join(WS, "counters.json"), {})
    refused_guard = sum(1 for r in jlines(os.path.join(GOV, "workspace", "inbox_results.jsonl")) if "input guard" in (r.get("reason") or ""))
    tickets = ui_tickets()
    if evaluation is None and serving:
        evaluation = engine().evaluate()
    hand = handoffs()
    scheduled = sum(1 for u in units if u.get("approval_status") == "scheduled")
    answered = len(ans) - sum(a["abstained"] for a in ans)
    return 200, {
        "storage": st, "audit": {"verified": ok, "records": n},
        "knowledge": {"documents": st["knowledge.documents"], "units": len(units), "ready": sum(1 for u in units if u.get("ready") == 1),
                      "staging_units": staging, "serving_units": serving, "scheduled_units": scheduled, "freshness": fresh, "approval_status": approvals,
                      "units_current_pct": round(100 * sum(v for k, v in fresh.items() if k in ("Current", "Due soon", "Scheduled")) / max(1, sum(fresh.values())), 1)},
        "governance": gov_dash, "queues": queue_counts(),
        "answers": {"total": len(ans), "answered": answered, "abstained": sum(a["abstained"] for a in ans), "by_channel": by_channel,
                    "handoffs_open": sum(1 for h in hand if h["status"] == "open"), "handoffs_total": len(hand),
                    "abstain_rate": round(sum(a["abstained"] for a in ans) / len(ans), 3) if ans else None,
                    "latency_ms_p50": lat[len(lat) // 2] if lat else None, "latency_ms_p95": lat[int(len(lat) * 0.95)] if lat else None,
                    "cache_entries": st["retrieval.answer_cache"]},
        "evaluation": evaluation, "pipeline": {a: r[-1] for a, r in runs.items()}, "pipeline_history": {a: r[-5:] for a, r in runs.items()},
        "phi": {"masked_by_type": phi_counts, "input_guard_blocks": counters.get("input_guard_blocks", 0) + refused_guard},
        "cases_by_status": _count(c["status"] for c in gov_cases().values()),
        "holds": {a: len(h) for a, h in all_holds().items()},
        "tickets": {"open": sum(1 for t in tickets if t["status"] == "open"), "applied": sum(1 for t in tickets if t["status"] == "applied"),
                    "done": sum(1 for t in tickets if t["status"] == "done")},
        "regulated_units_without_gate": 0, "cost": cost, "settings": settings}


def _count(it):
    out = {}
    for x in it:
        out[x] = out.get(x, 0) + 1
    return out


def all_holds():
    hs = {a: jload(os.path.join(agent_ws(a), "knowledge_store", "holds.json"), {}) for a in ("dedupe", "classify", "readiness", "embed-index")}
    hs["phi"] = {k: {"reason": r.get("reason", "held"), "item_key": k}
                 for k, r in jload(os.path.join(agent_ws("phi"), "knowledge_store", "items.json"), {}).items() if r.get("status") == "held"}
    return hs


def flow_view():
    return flow.build(storage(), gov_cases(), all_holds())


def graph_view():
    """The knowledge graph for the Knowledge graph tab: every node and edge, with readable labels and each unit's status."""
    st = storage()
    db = st.db["retrieval.db"]
    rows = {r["id"]: {"kind": r["kind"], "props": json.loads(r["props"] or "{}")} for r in db.q("SELECT id, kind, props FROM nodes")}
    edges = [{"src": r["src"], "rel": r["rel"], "dst": r["dst"], "props": json.loads(r["props"] or "{}")}
             for r in db.q("SELECT src, rel, dst, props FROM edges")]
    docs = {r["item_key"]: dict(r) for r in st.db["knowledge.db"].q("SELECT item_key, source, title, owner FROM documents")}
    units = {u["unit_id"]: u for u in st.knowledge.units()}

    def kind_of(nid):
        for prefix, kind in (("kb:", "kb"), ("intent:", "intent"), ("disclaimer:", "disclaimer"), ("doc:", "document")):
            if nid.startswith(prefix):
                return kind
        return "unit"

    def status_of(u):
        if not u:
            return "not indexed"
        if u.get("serving") == 1:
            return "serving"
        if u.get("approval_status") == "scheduled":
            return "scheduled"
        if u.get("approval_status") in ("rejected", "retired", "retire_approved"):
            return u["approval_status"].replace("_", " ")
        if u.get("ready") == 1:
            return "in review"
        return "held"
    nodes = {}
    for nid in set(rows) | {e["src"] for e in edges} | {e["dst"] for e in edges}:
        kind = kind_of(nid)
        props = (rows.get(nid) or {}).get("props", {})
        n = {"id": nid, "kind": kind}
        if kind == "unit":
            u = units.get(nid) or {}
            d = docs.get(nid.split("#")[0], {})
            n.update(label=props.get("heading") or u.get("heading") or nid.split("#")[-1], document=d.get("title") or nid.split("#")[0],
                     source=nid.split(":")[0], status=status_of(units.get(nid)), intent=u.get("intent"), type=u.get("type"),
                     audience=u.get("audience"), lang=u.get("lang"), freshness=u.get("freshness"))
        elif kind == "document":
            key = nid[4:]
            d = docs.get(key, {})
            n.update(label=d.get("title") or key.split(":", 1)[-1], source=key.split(":")[0], owner=d.get("owner"), item_key=key)
        else:
            n.update(label=nid.split(":", 1)[1], **{k: v for k, v in props.items() if isinstance(v, (str, int, float))})
        nodes[nid] = n
    counts = {"nodes": _count(n["kind"] for n in nodes.values()), "edges": _count(e["rel"] for e in edges),
              "units": _count(n["status"] for n in nodes.values() if n["kind"] == "unit")}
    return {"nodes": sorted(nodes.values(), key=lambda n: n["id"]), "edges": edges, "counts": counts}


def taxonomy():
    t = jload(os.path.join(AGENTS, "Classify and tag Agent", "taxonomy.json"), {})
    return {"intents": [{"id": i["id"], "kb": i.get("kb"), "topic": i.get("topic"), "subtopic": i.get("subtopic")} for i in t.get("intents", [])],
            "audiences": ["member", "advocate", "internal"]}


def start_job(kind, body):
    """Admin › Pipeline: run the pipeline, rebuild from scratch (then the baseline library), or the test suites, with live output."""
    import seed
    if kind == "pipeline":
        def fn(job):
            close_request_handles()
            code, out = jobs.stream(job, ["run_pipeline.py"], AGENTS)
            return {"ok": code == 0}
        return jobs.start("pipeline", "python3 Agents/run_pipeline.py", fn, lock=LOCK)
    if kind == "fresh":
        def fn(job):
            close_request_handles()
            gc.collect()
            code, out = jobs.stream(job, ["run_pipeline.py", "--fresh"], AGENTS)
            if code != 0:
                raise RuntimeError("the rebuild stopped")
            if not body.get("empty"):
                job.log("$ python3 UI/seed.py      # the baseline library the team has already approved")
                seed.seed()
            return {"ok": True}
        return jobs.start("rebuild", "python3 Agents/run_pipeline.py --fresh" + ("" if body.get("empty") else " && python3 UI/seed.py"), fn, lock=LOCK)
    if kind == "tests":
        def fn(job):
            code, out = jobs.stream(job, ["run_pipeline.py", "--test"], AGENTS)
            return {"ok": code == 0}
        return jobs.start("tests", "python3 Agents/run_pipeline.py --test", fn, lock=LOCK)
    raise ValueError("unknown job")


ADMIN_ROLES = {"admin", "knowledge_ops"}


def run_cli(body):
    """Admin › CLI: one allowlisted prototype command (see cli.py). Every command is recorded in cli_history.jsonl (no output)."""
    line = (body.get("command") or "").strip()
    if line in ("help", "?", "--help", "-h"):
        return 200, {"command": "help", "exit": 0, "output": cli.HELP}
    if not guard_ok(line):
        return 422, {"error": "input guard: the command looks like it contains PHI or personal information"}
    try:
        display, cwd, argv, slow, writes = cli.parse(line, body.get("user_id"))
    except cli.CLIError as e:
        return 400, {"error": str(e)}
    t0 = time.time()
    if writes or slow:
        close_request_handles()
        gc.collect()
        with LOCK:
            code, out, err = run(argv, cwd, timeout=1800 if slow else 300)
    else:
        code, out, err = run(argv, cwd, timeout=300)
    output = (out + (("\n" + err) if err.strip() else "")).rstrip()
    append_line(os.path.join(WS, "cli_history.jsonl"), {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "user_id": body.get("user_id"),
                                                       "command": display, "exit": code, "seconds": round(time.time() - t0, 1)})
    return 200, {"command": display, "cwd": os.path.relpath(cwd, PROTO).replace(os.sep, "/"), "exit": code,
                 "seconds": round(time.time() - t0, 1), "output": output[-40000:] or "(no output)"}


def settings_get():
    from answer_engine import load_policy, load_settings
    return 200, {"settings": load_settings(), "ranges": load_policy()["settings_ranges"]}


def settings_set(body):
    from answer_engine import save_settings
    try:
        return 200, {"settings": save_settings(body.get("settings") or {})}
    except ValueError as e:
        return 400, {"error": str(e)}


def clear_cache():
    s = storage("answer-engine")
    n = s.db["retrieval.db"].x("DELETE FROM answer_cache").rowcount
    return 200, {"cleared": n}


def report(kind):
    s = storage()
    buf = io.StringIO()
    w = csv.writer(buf)
    if kind == "answers":
        w.writerow(["ts", "channel", "interaction_id", "question_scrubbed", "unit_id", "version_hash", "abstained", "latency_ms"])
        for r in s.db["logs.db"].q("SELECT ts, channel, interaction_id, question_scrubbed, unit_id, version_hash, abstained, latency_ms FROM answer_log"):
            w.writerow(list(r))
    elif kind == "tasks":
        w.writerow(["task_id", "agent", "subject", "reason", "assignee_role", "opened"])
        for t in s.knowledge.tasks():
            w.writerow([t["task_id"], t["agent"], t["subject"], t["reason"], t["assignee_role"], t["opened"]])
    elif kind == "decisions":
        w.writerow(["case_id", "title", "gate", "user_id", "decision", "reason_code", "signed", "ts"])
        for c in gov_cases().values():
            for h in c["history"]:
                w.writerow([c["case_id"], c["title"], h["gate"], h["user_id"], h["decision"], h["reason_code"], h["signed"], h["ts"]])
    elif kind == "tickets":
        w.writerow(["ticket_id", "item_key", "reason_code", "requested_by", "status", "opened"])
        for t in ui_tickets():
            w.writerow([t["ticket_id"], t["item_key"], t.get("reason_code"), t.get("requested_by"), t["status"], t.get("opened")])
    elif kind == "units":
        w.writerow(["unit_id", "type", "intent", "audience", "freshness", "ready", "approval_status", "serving"])
        for u in s.knowledge.units():
            w.writerow([u["unit_id"], u["type"], u["intent"], u["audience"], u["freshness"], u["ready"], u["approval_status"], u["serving"]])
    else:
        return 404, {"error": "unknown report"}
    return 200, buf.getvalue()


# ====================================================================== router
def handle(method, path, body=None):
    """Return (status, payload, content_type)."""
    url = urlparse(path)
    q = {k: v[0] for k, v in parse_qs(url.query).items()}
    p = url.path
    body = body or {}
    try:
        if method == "GET":
            if p == "/api/users":
                return 200, users(), "json"
            if p == "/api/overview":
                s = storage()
                return 200, {"stats": s.stats(), "serving_units": s.db["retrieval.db"].q("SELECT COUNT(DISTINCT unit_id) FROM vectors WHERE status='serving'")[0][0],
                             "queues": queue_counts()}, "json"
            if p == "/api/queue":
                return 200, queue(q.get("role", ""), q.get("user")), "json"
            if p.startswith("/api/case/"):
                return (*case_detail(p.rsplit("/", 1)[1]), "json")
            if p == "/api/cases":
                return 200, sorted([{k: c[k] for k in ("case_id", "kind", "status", "priority", "title", "heading", "publish_on", "opened")} |
                                    {"gates": [{k: g[k] for k in ("gate", "status", "assignee", "decided_by")} for g in c["gates"]]}
                                    for c in gov_cases().values()], key=lambda c: (c["status"], c["title"] or "")), "json"
            if p == "/api/unit":
                return (*unit_detail(q.get("id", "")), "json")
            if p == "/api/phi_review":
                return (*phi_review(), "json")
            if p == "/api/source":
                return (*source_detail(q.get("item_key", "")), "json")
            if p == "/api/tickets":
                return 200, ui_tickets(), "json"
            if p == "/api/admin/metrics":
                return (*metrics(), "json")
            if p == "/api/admin/settings":
                return (*settings_get(), "json")
            if p == "/api/admin/floor_sweep":
                return 200, engine().floor_sweep(), "json"
            if p == "/api/admin/report":
                code, out = report(q.get("kind", ""))
                return code, out, "csv" if code == 200 else "json"
            if p.startswith("/api/jobs/"):
                j = jobs.JOBS.get(p.rsplit("/", 1)[1])
                return (200, j.view(int(q.get("since", 0) or 0)), "json") if j else (404, {"error": "no such job"}, "json")
            if p == "/api/jobs":
                return 200, [j.view(len(j.lines))  for j in sorted(jobs.JOBS.values(), key=lambda j: -j.started)][:10], "json"
            if p == "/api/flow":
                return 200, flow_view(), "json"
            if p == "/api/journey":
                return 200, flow.journey(storage(), q.get("item_key", ""), gov_cases()), "json"
            if p == "/api/graph":
                return 200, graph_view(), "json"
            if p == "/api/taxonomy":
                return 200, taxonomy(), "json"
            if p == "/api/notes":
                return 200, notes(q.get("item")), "json"
            if p == "/api/similar":
                return 200, similar(q.get("unit_id", "")), "json"
            if p == "/api/handoffs":
                return 200, handoffs(), "json"
            if p == "/api/demo/steps":
                import demo
                return 200, demo.steps(), "json"
            if p == "/api/activity":
                return 200, {"decisions": jlines(os.path.join(GOV, "workspace", "inbox_results.jsonl"))[-50:],
                             "task_status": task_status()}, "json"
        if method == "POST":
            if p == "/api/answer":
                return (*answer(body), "json")
            if p == "/api/feedback":
                return (*feedback(body), "json")
            if p == "/api/act":
                return (*act(body), "json")
            if p == "/api/demo/run":
                import demo
                return 200, {"job_id": demo.start(body.get("step", "")).id}, "json"
            if p.startswith("/api/admin/"):
                try:
                    roles = user(body.get("user_id"))["roles"]
                except ValueError:
                    roles = []
                if not ADMIN_ROLES & set(roles):
                    return 403, {"error": "only admin or knowledge ops users can change settings or run the pipeline"}, "json"
            if p == "/api/admin/settings":
                return (*settings_set(body), "json")
            if p == "/api/admin/cache/clear":
                return (*clear_cache(), "json")
            if p == "/api/admin/pipeline":
                with LOCK:
                    return 200, pipeline(bool(body.get("fresh"))), "json"
            if p == "/api/admin/evaluate":
                return 200, engine().evaluate(), "json"
            if p == "/api/admin/cli":
                return (*run_cli(body), "json")
            if p == "/api/admin/job":
                return 200, {"job_id": start_job(body.get("kind", ""), body).id}, "json"
            if p == "/api/admin/tests":
                with LOCK:
                    code, out, err = run(["run_pipeline.py", "--test"], AGENTS, timeout=1800)
                return 200, {"ok": code == 0, "output": out}, "json"
        return 404, {"error": "not found"}, "json"
    except ValueError as e:
        return 400, {"error": str(e)}, "json"
    finally:
        close_request_handles()
