#!/usr/bin/env python3
# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Classify and tag agent (Job 5 / Agent 5): each unit typed and tagged to an intent, audience and applicability.

Consumes units.deduped from the Remove Duplicates agent (read-only). Two methods must agree on the intent: a lexicon classifier
over the taxonomy (stand-in for the LLM classifier with the taxonomy in the prompt) and nearest-neighbour similarity to the
taxonomy utterances (stand-in for embedding kNN). Disagreement or low confidence goes to the author. Audience may be narrowed,
never widened to member-facing. Emits units.tagged for the Readiness agent.
  python3 classify_agent.py [--dry-run | --review | --resolve ... | --verify-audit]
  python3 classify_agent.py --retag UNIT_ID --intent RX.COST.TIER [--audience advocate] --reviewer U-KR1   # a reviewer corrects tags
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from agentkit.base import BaseAgent, main  # noqa: E402
from agentkit.boundary import BoundaryError, now  # noqa: E402
from agentkit.text import cosine, embed, strip_md  # noqa: E402

PLAN_WORDS = [("GOLD-HMO", r"\bGold\b"), ("SILVER-PPO", r"\bSilver\b"), ("RX-PDP", r"\bRx Basic\b|\bPDP\b")]
STATE_WORDS = [("FL", r"\bFlorida\b|\bFL\b"), ("TX", r"\bTexas\b|\bTX\b"), ("AZ", r"\bArizona\b|\bAZ\b")]
PLAN_SENSITIVE = {"RX.COST.TIER", "BEN.DENTAL", "BEN.VISION", "BEN.OTC.INFO"}
NARROW = re.compile(r"internal only|internal process|confidential|do not distribute|not for members|for new hires", re.I)
RANK = {"member": 2, "advocate": 1, "internal": 0}


class ClassifyAgent(BaseAgent):
    zone = "tagged"
    out_event = "units.tagged"

    def __init__(self, boundary, cfg=None):
        super().__init__(boundary)
        self.tax = boundary.read_reference("taxonomy.json")
        self.intents = {i["id"]: i for i in self.tax["intents"]}
        self.centroids = {i["id"]: embed(" ".join(i["utterances"]["en"] + i["utterances"].get("es", []) + i.get("keywords", [])))
                          for i in self.tax["intents"]}
        self.min_hits = int(self.g["min_lexicon_score"])
        self.overrides = self._load(("knowledge_store", "tag_overrides.json"), {})

    # ------------------------------------------------------------------ a person corrects tags (reviewer / author)
    def command(self, a):
        if not getattr(a, "retag", None):
            return False
        unit_id, intent, audience = a.retag, a.intent, a.audience
        if intent and intent not in self.intents:
            raise BoundaryError(f"unknown intent {intent}; it must be in the taxonomy")
        if audience and audience not in RANK:
            raise BoundaryError(f"audience must be one of {sorted(RANK)}")
        if not intent and not audience:
            raise BoundaryError("--retag needs --intent and/or --audience")
        if not re.fullmatch(r"[A-Za-z0-9_.-]{2,32}", a.reviewer or ""):
            raise BoundaryError("--reviewer must be your ID")
        key = unit_id.split("#")[0]
        if key not in self.store and unit_id not in self.holds:
            raise BoundaryError(f"{unit_id} has not been classified")
        self.b.use("review.record_decision")
        self.overrides[unit_id] = {k: v for k, v in {"intent": intent, "audience": audience, "reviewer_id": a.reviewer, "ts": now()}.items() if v}
        self.b.write(("knowledge_store", "tag_overrides.json"), json.dumps(self.overrides, indent=2, sort_keys=True).encode())
        if isinstance(self.store.get(key), dict):   # re-tag this document on the next run
            self.store[key]["status"] = "retag"
            self.b.write(("knowledge_store", "items.json"), json.dumps(self.store, indent=2, sort_keys=True).encode())
        self.b.audit("tags_corrected", subject=unit_id, reviewer_id=a.reviewer, detail=f"intent={intent} audience={audience}", outcome="decided")
        print(f"recorded: {unit_id} tags corrected (intent {intent or 'unchanged'}, audience {audience or 'unchanged'}) by {a.reviewer}; "
              "run the pipeline to apply it")
        return True

    # ------------------------------------------------------------------ the two methods
    def lexicon(self, text):
        self.b.use("classify.lexicon")
        low = text.lower()
        scores = {}
        for iid, i in self.intents.items():
            s = sum((2 if " " in k else 1) * min(3, len(re.findall(r"(?<![\w-])" + re.escape(k) + r"(?![\w-])", low))) for k in i["keywords"])
            if s:
                scores[iid] = s
        return sorted(scores.items(), key=lambda x: -x[1])

    def knn(self, text):
        self.b.use("classify.knn_intent")
        v = embed(text)
        return sorted(((iid, cosine(v, c)) for iid, c in self.centroids.items()), key=lambda x: -x[1])

    # ------------------------------------------------------------------ tags
    @staticmethod
    def unit_type(text):
        if "Verbatim (" in text:
            return "verbatim"
        steps = len(re.findall(r"^\s*(?:\d+\.|- \[[ x]\])\s", text, re.M))
        return "guided_task" if steps >= 2 else "article"

    @staticmethod
    def source_audience(doc):
        md, readers = doc.get("metadata") or {}, doc.get("readers") or []
        if doc["source"] == "ServiceNow":
            return "member" if "Members - Public" in readers else "advocate"
        if doc["source"] == "SharePoint":
            return {"member": "member", "advocate": "advocate"}.get((md.get("audience_hint") or "").lower(), "internal")
        labels = set(md.get("labels") or [])
        return "internal" if labels & {"internal", "hr", "onboarding", "runbook", "knowledge-ops"} or md.get("space") in ("AEPLAT", "KOPS") else "advocate"

    @staticmethod
    def applicability(doc, text):
        md = doc.get("metadata") or {}
        plans = list(md.get("plans") or []) or [p for p, rx in PLAN_WORDS if re.search(rx, text)]
        states = list(md.get("states") or []) or [s for s, rx in STATE_WORDS if re.search(rx, text)]
        years = re.findall(r"\b(20[2-3]\d)\b", (doc.get("title") or "") + " " + text)
        year = md.get("plan_year") or (max(set(years), key=years.count) if years else None)
        return {"plans": plans or ["ALL"], "states": states or ["ALL"], "plan_year": year, "plans_assumed": not plans}

    def process(self, todo):
        for seq, ev in todo:
            doc = self.read_upstream_json(ev["pointer"], "units.read")
            doc["source"] = ev["source"]
            base_aud = self.source_audience(doc)
            tagged, held = [], 0
            en_tags = {}   # section id -> intent of English units in this document (Spanish pairs inherit it)
            units = sorted((u for u in doc["units"] if u.get("status") in ("unique", "canonical")), key=lambda u: u["lang"] == "es")
            for u in units:
                title = re.sub(r"\.(docx|pdf|xlsx|csv)$", "", doc.get("title") or "").replace("_", " ")
                body = f"{u['heading']}\n{strip_md(u['text'])}"
                lex, knn = self.lexicon(f"{title}\n{body}"), self.knn(body)   # the title informs keywords only
                top_lex = lex[0] if lex else (None, 0)
                top_knn = knn[0]
                agree = top_lex[0] in [k for k, _ in knn[:3]]   # second opinion: the keyword winner is in the kNN top 3
                aud = base_aud
                if NARROW.search(u["text"]) and RANK["internal"] < RANK[aud]:
                    aud = "internal"     # narrowing is allowed; widening never is
                intent, confidence, reason = None, 0.0, None
                if top_lex[0] and agree and top_lex[1] >= self.min_hits:
                    intent, confidence = top_lex[0], round(min(0.99, 0.6 + 0.05 * top_lex[1] + top_knn[1] / 2), 2)
                elif top_lex[0] and top_lex[1] >= 2 * self.min_hits + 2:
                    intent, confidence = top_lex[0], 0.8     # lexicon is decisive even without kNN agreement
                elif u["lang"] == "es" and (u.get("pair") or {}).get("item_key") == ev["item_key"] and u["pair"]["section"] in en_tags:
                    intent, confidence = en_tags[u["pair"]["section"]], 0.85   # tagged through its English pair
                elif aud == "internal":
                    intent, confidence = "INTERNAL.OPS", 0.7
                else:
                    reason = "low_confidence"
                if intent == "INTERNAL.OPS" and aud != "internal":
                    aud = "internal"
                app = self.applicability(doc, u["text"] + " " + u["heading"])
                if intent in PLAN_SENSITIVE and app["plans_assumed"] and "$" in u["text"] and aud != "internal":
                    reason = "applicability_unconfirmed"
                utype = self.unit_type(u["text"])
                domain = "legal" if re.search(r"Verbatim \(Legal", u["text"]) else \
                    "clinical" if re.search(r"Verbatim \(Cl[ií]nic|^CARE\.|^RX\.PA\.", u["text"] + " " + (intent or "")) else "general"
                suggestion = intent or top_lex[0] or top_knn[0]
                tags = {"type": utype, "intent": suggestion, "kb": self.intents.get(suggestion, {}).get("kb"), "domain": domain,
                        "audience": aud, "confidence": confidence, **app,
                        "method": {"lexicon": top_lex[0], "lexicon_score": top_lex[1], "knn": top_knn[0], "knn_score": round(top_knn[1], 3),
                                   "agree": agree}}
                o = self.overrides.get(u["unit_id"])
                if o:   # a person's correction wins; audience may still only narrow from what the source allows
                    if o.get("intent"):
                        tags.update(intent=o["intent"], kb=self.intents[o["intent"]].get("kb"), confidence=1.0)
                    if o.get("audience") and RANK[o["audience"]] <= RANK[base_aud]:
                        tags["audience"] = o["audience"]
                    tags["corrected_by"] = o["reviewer_id"]
                    reason = None
                    self.release(u["unit_id"])
                    self.outcome("tags_corrected", u["unit_id"])
                if reason:
                    decision = self.decision(u["unit_id"], ev["version_hash"])
                    if decision == "accept":
                        self.release(u["unit_id"])
                        self.outcome("decision_accept", u["unit_id"])
                        tags["confirmed_by_author"] = True
                    elif decision == "drop":
                        self.release(u["unit_id"])
                        self.outcome("decision_drop", u["unit_id"])
                        continue
                    else:
                        self.hold(u["unit_id"], reason, ev["version_hash"],
                                  f"suggested {suggestion} (lexicon {top_lex[0]}:{top_lex[1]}, kNN {top_knn[0]}:{top_knn[1]:.2f}), "
                                  f"type {utype}, audience {aud}, plans {app['plans']}", ev["item_key"])
                        held += 1
                        continue
                if u["lang"] != "es":
                    en_tags[u["section"]] = tags["intent"]
                self.b.use("classify.set_tags")
                self.outcome(f"tagged_{utype}", u["unit_id"])
                tagged.append({**u, "tags": tags})
            if self.dry_run:
                continue
            out = {k: doc.get(k) for k in ("item_key", "source", "source_item_id", "version_hash", "title", "owner", "readers", "state",
                                           "modified", "metadata", "phi_report", "parity")}
            out.update({"units": tagged, "tagged_at": now(), "run_id": self.run_id})
            pointer = self.save(ev, out)
            self.store[ev["item_key"]] = {"status": "done", "version_hash": ev["version_hash"], "pointer": pointer, "last_run": self.run_id}
            self.emit(self.out_event, ev["item_key"], source=ev["source"], source_item_id=ev["source_item_id"], version_hash=ev["version_hash"],
                      pointer=pointer, units=len(tagged), held=held, upstream_event_seq=seq)
            self.b.audit("tagged", item_key=ev["item_key"], version_hash=ev["version_hash"], units=len(tagged), held=held, outcome="done")


if __name__ == "__main__":
    def _extra(ap):
        ap.add_argument("--retag", metavar="UNIT_ID", help="correct a unit's tags (with --intent / --audience and --reviewer)")
        ap.add_argument("--intent")
        ap.add_argument("--audience")
    sys.exit(main(ClassifyAgent, HERE, "Classify and tag agent: units.deduped -> type, intent, audience, applicability -> units.tagged", extra=_extra))
