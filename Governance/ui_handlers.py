# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Request handling for the governance web API (no networking imports here, so it can be tested directly).

The web UI (built later) talks only to these endpoints. Reads come from the UI feed the governance agent writes; decisions go
to the inbox, and the governance agent validates and applies them inside its own boundaries.

  GET  /api                      index of endpoints
  GET  /api/meta                 feed version, as-of date, number of cases
  GET  /api/queue?role=&user=    review queue (optionally only what a role or user can act on)
  GET  /api/cases/<case_id>      full review package: what goes live, evidence, diff, gates, history
  GET  /api/dashboard            queue size by gate, overdue, median time to approve, rejections by reason, scheduled
  GET  /api/roster               users and roles (for the UI's sign-in picker)
  GET  /api/decision_contract    the fields a decision needs
  GET  /api/decision_results     recent accepted / refused decisions with the reason
  POST /api/decisions            {case_id, gate, user_id, decision, reason_code?, comment?, reauth?} -> 202 + decision_id
"""
import json
import os
import re
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
CASE_ID = re.compile(r"^GC-[0-9a-f]{8}$")


def _cfg():
    with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
        return json.load(f)


def _guard():
    with open(os.path.join(HERE, "guardrails.md"), encoding="utf-8") as f:
        policy = json.loads(re.search(r"```json\s*(\{.*?\})\s*```", f.read(), re.S).group(1))
    return policy, [re.compile(p) for p in policy["input_guard_patterns"]]


def _feed(name, cfg=None):
    cfg = cfg or _cfg()
    path = os.path.join(HERE, cfg.get("ui_feed", "ui_feed"), name)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def handle(method, path, body=None, cfg=None):
    """Return (status_code, json_body)."""
    cfg = cfg or _cfg()
    url = urlparse(path)
    parts = [p for p in url.path.split("/") if p]
    q = {k: v[0] for k, v in parse_qs(url.query).items()}
    if not parts or parts[0] != "api":
        return 404, {"error": "not found"}
    if method == "GET":
        if len(parts) == 1:
            return 200, {"endpoints": [l.strip() for l in __doc__.splitlines() if l.strip().startswith(("GET", "POST"))]}
        name = parts[1]
        if name == "queue":
            rows = _feed("queue.json", cfg)
            if rows is None:
                return 503, {"error": "no UI feed yet: run the governance agent"}
            if q.get("role"):
                rows = [r for r in rows if any(g["gate"] == q["role"] and g["status"] == "pending" for g in r["gates"])]
            if q.get("user"):
                rows = [r for r in rows if any(g["assignee"] == q["user"] and g["status"] == "pending" for g in r["gates"])]
            return 200, rows
        if name == "cases" and len(parts) == 3:
            if not CASE_ID.match(parts[2]):
                return 400, {"error": "bad case id"}
            case = _feed(os.path.join("cases", parts[2] + ".json"), cfg)
            return (200, case) if case else (404, {"error": "no such case"})
        if name in ("meta", "dashboard", "roster", "decision_contract", "decision_results"):
            data = _feed(name + ".json", cfg)
            return (200, data) if data is not None else (503, {"error": "no UI feed yet: run the governance agent"})
        return 404, {"error": "not found"}
    if method == "POST" and parts[1:] == ["decisions"]:
        policy, guard = _guard()
        if not isinstance(body, dict):
            return 400, {"error": "JSON object expected"}
        missing = [k for k in ("case_id", "gate", "user_id", "decision") if not body.get(k)]
        if missing:
            return 400, {"error": "missing fields", "fields": missing}
        if not CASE_ID.match(str(body["case_id"])):
            return 400, {"error": "bad case id"}
        if body["decision"] not in policy["decisions"] or body["gate"] not in policy["gate_order"]:
            return 400, {"error": "unknown decision or gate"}
        if body.get("comment") and any(p.search(body["comment"]) for p in guard):
            return 422, {"error": "input guard: the comment looks like PHI or personal information; remove it and try again"}
        allowed = {"case_id", "gate", "user_id", "decision", "reason_code", "comment", "reauth"}
        clean = {k: body[k] for k in allowed if k in body}
        clean["channel"] = "web"
        import sys
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        from governance_agent import append_decision
        did = append_decision(cfg, clean)
        return 202, {"decision_id": did, "status": "queued",
                     "note": "the governance agent validates and applies it; see /api/decision_results"}
    return 405, {"error": "method not allowed"}
