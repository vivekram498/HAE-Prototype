# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Baseline library: what a knowledge team has already approved before the demo starts (standard library only).

A fresh build has nothing approved, so every channel would say "I don't know". This step plays the fictional reviewers,
Legal and Clinical through the REAL governance agent (same inbox, same validation: gate order, maker-checker, re-auth),
then promotes the approved units to serving. A curated set is held back so every role still has real work in its queue:

  - knowledge reviewer: a few cases at the first gate, plus one sent back with "request changes" (a correction ticket)
  - Legal:              cases whose reviewer gate is done and which now need Legal's signature
  - Clinical:           a crisis script that Legal has signed and now needs Clinical
  - author / content owner / privacy / translation / security: the pipeline agents' own holds (untouched)

It also sends some sample customer questions through the channels (so usage and latency have data), records one piece of
channel feedback, and runs the golden-set evaluation for the dashboard.

  python3 seed.py            # run after the pipeline (the launcher and Admin › Pipeline › Rebuild do this for you)
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import api  # noqa: E402

# unit_id prefix -> which gate is left waiting for a person
HOLD_AT_REVIEWER = ("ServiceNow:KB0030305#", "ServiceNow:KB0020204#s1", "Confluence:AEPLAT/880198#s1", "ServiceNow:KB0010105#retire")
HOLD_AT_LEGAL = ("ServiceNow:KB0030301#",)
HOLD_AT_CLINICAL = ("Confluence:CCOPS/880142#s1",)
SEND_BACK = ("SharePoint:Policy-and-Benefit-Documents/Pharmacy",)
FALLBACK = {"knowledge_reviewer": ["U-KR1", "U-KR3", "U-KR2"], "legal": ["U-LG1", "U-LG2"], "clinical": ["U-CL1", "U-CL2"],
            "content_owner": ["U-CO1", "U-CO2"]}
TRAFFIC = [("How long does mail order delivery take?", "member_chat"), ("How much is my over-the-counter allowance?", "sms"),
           ("Is there a program for diabetes?", "ivr"), ("How long does mail order delivery take?", "portal"),
           ("How much is my over-the-counter allowance?", "ai_agent"), ("Why is my drug cheaper at a preferred pharmacy?", "advocate"),
           ("How do I refill my prescription?", "advocate"), ("Does my plan cover acupuncture?", "member_chat"),
           ("Is the flu shot covered?", "email"), ("How do I get a new ID card?", "member_chat")]


def log(msg):
    api.console("seed", msg)


def _pick(role, gate_owner, taken):
    if gate_owner and gate_owner not in taken:
        return gate_owner
    return next(u for u in FALLBACK[role] if u not in taken)


# pipeline holds the content owner / author / reviewer already settled (the rest stay in their queues)
RESOLVE = [("readiness", "ServiceNow:KB0020205", "recertify", "U-CO1"), ("readiness", "Confluence:CCOPS/880121", "recertify", "U-CO1"),
           ("readiness", "ServiceNow:KB0010104", "recertify", "U-CO2"), ("readiness", "ServiceNow:KB0020202", "recertify", "U-CO2"),
           ("readiness", "Confluence:CCOPS/880114", "recertify", "U-CO1"),
           ("classify", "Confluence:CCOPS/880163#s1", "accept", "U-AU1"), ("classify", "Confluence:CCOPS/880184#s1", "accept", "U-AU1"),
           ("classify", "SharePoint:Policy-and-Benefit-Documents/Diabetes_Care_Program_Guide_2026.docx#s1", "accept", "U-AU1"),
           ("classify", "SharePoint:Policy-and-Benefit-Documents/Diabetes_Care_Program_Guide_2026.docx#s4", "accept", "U-AU1"),
           ("dedupe", "ServiceNow:KB0030303#s1", "keep", "U-KR1")]


def settle_holds():
    done = 0
    for agent, subject, decision, who in RESOLVE:
        folder, script = api.AGENT_CLI[agent]
        code, out, err = api.run([script, "--resolve", subject, "--decision", decision, "--reviewer", who], os.path.join(api.AGENTS, folder))
        done += code == 0
    if done:
        api.pipeline()
    log(f"{done} pipeline hold(s) settled by the content owner, author and reviewer; the pipeline carried them on to governance")
    return done


def seed(traffic=True, evaluate=True):
    from governance_agent import append_decision   # noqa: E402  (api puts Governance on the path)
    settle_holds()
    cfg = api.jload(os.path.join(api.GOV, "config.json"))
    cases = api.gov_cases()
    decisions = approved = 0
    held = {"knowledge_reviewer": 0, "legal": 0, "clinical": 0}
    for c in sorted(cases.values(), key=lambda c: c["case_id"]):
        if c["status"] != "open":
            continue
        uid = c["unit_id"]
        if uid.startswith(HOLD_AT_REVIEWER):
            held["knowledge_reviewer"] += 1
            continue
        stop = "legal" if uid.startswith(HOLD_AT_LEGAL) else "clinical" if uid.startswith(HOLD_AT_CLINICAL) else None
        taken = set()
        for g in c["gates"]:
            if g["gate"] == stop:
                held[stop] += 1
                break
            if uid.startswith(SEND_BACK) and g["gate"] == "knowledge_reviewer":
                who = _pick(g["gate"], g["assignee"], taken)
                append_decision(cfg, {"case_id": c["case_id"], "gate": g["gate"], "user_id": who, "decision": "request_changes",
                                      "reason_code": "out_of_date", "comment": "The coinsurance figures look like last year's. Please confirm "
                                      "them against the current rate table before this is published.", "channel": "seed"})
                decisions += 1
                break
            who = _pick(g["gate"], g["assignee"], taken)
            taken.add(who)
            append_decision(cfg, {"case_id": c["case_id"], "gate": g["gate"], "user_id": who, "decision": "approve",
                                  "reauth": g["gate"] in ("legal", "clinical"), "channel": "seed"})
            decisions += 1
        else:
            approved += 1
    log(f"{decisions} decision(s) sent to the governance inbox as the fictional reviewers ({approved} case(s) fully approved)")
    code, out, err = api.run(["governance_agent.py"], api.GOV)
    results = api.jlines(os.path.join(api.GOV, "workspace", "inbox_results.jsonl"))
    refused = [r for r in results[-decisions:] if r["status"] != "accepted"] if decisions else []
    log(f"governance validated them: {decisions - len(refused)} accepted, {len(refused)} refused")
    for r in refused[:5]:
        log(f"  refused {r['case_id']}: {r['reason']}")
    _, promo, _ = api.run(["index_agent.py", "--promote"], os.path.join(api.AGENTS, "Embed and index agent"))
    api.run(["governance_agent.py"], api.GOV)
    log("promoted approved units to serving: " + " ".join(promo.split())[:160])
    log(f"left for people: {held['knowledge_reviewer']} at the reviewer gate, {held['legal']} at Legal, {held['clinical']} at Clinical")
    if traffic:
        eng = api.engine()
        answered = 0
        for q, ch in TRAFFIC:
            a = eng.answer(q, ch)
            answered += a["status"] == "answered"
            if a["status"] != "answered":
                api.record_handoff(a, q)
        first = eng.answer("How much is my over-the-counter allowance?", "member_chat")
        if first["status"] == "answered":
            eng.feedback(first["interaction_id"], "out_of_date", first["citation"]["unit_id"])
        log(f"sample customer traffic: {len(TRAFFIC)} question(s), {answered} answered, {len(TRAFFIC) - answered} handed to an advocate")
    if evaluate:
        r = api.engine().evaluate()
        log(f"golden-set evaluation: accuracy {r['accuracy_on_answerable']}, correct abstention {r['correct_abstention_rate']}, "
            f"consistency {r['cross_channel_consistency']}")
    api.close_request_handles()
    return {"decisions": decisions, "approved": approved, "held": held}


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    print(json.dumps(seed(), indent=1))
