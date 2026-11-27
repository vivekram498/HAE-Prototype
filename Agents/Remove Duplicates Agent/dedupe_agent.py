#!/usr/bin/env python3
# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Remove Duplicates agent (Job 4 / Agent 4): one copy of each piece of knowledge.

Consumes doc.language_checked from the Language agent (read-only). Splits each document into units (one per section with
content), then: exact duplicates are merged (provenance kept), near-duplicates are held for a reviewer, and conflicting facts
are held for the content owner (conflict of authority). EN and ES of the same content are pairs, never duplicates.
Emits units.deduped for the Classify and tag agent.   python3 dedupe_agent.py [--dry-run | --review | --resolve ... | --verify-audit]
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from agentkit.base import BaseAgent, main  # noqa: E402
from agentkit.boundary import now  # noqa: E402
from agentkit.text import content_words, jaccard, norm_hash, numeric_facts, strip_md, topic_facts  # noqa: E402

SOURCE_ORDER = {"SharePoint": 0, "ServiceNow": 1, "Confluence": 2}   # systems of record for policy first


class DedupeAgent(BaseAgent):
    zone = "units"
    out_event = "units.deduped"

    def __init__(self, boundary, cfg=None):
        super().__init__(boundary)
        self.registry = self._load(("knowledge_store", "registry.json"), {})          # unit_id -> fingerprint
        self.authority = self._load(("knowledge_store", "fact_authority.json"), {})    # fact -> {value, unit_id, source}
        self.near = float(self.g["near_duplicate_threshold"])
        self.min_chars = int(self.g["min_unit_chars"])

    def build_units(self, ev, doc):
        md = doc.get("metadata") or {}
        owner_ok = (doc.get("owner") or "").strip().lower() not in ("", "unknown", "legacy-import", "scanner service")
        units = []
        for s in doc["sections"]:
            if len(strip_md(s["text"])) < self.min_chars:
                continue
            units.append({"unit_id": f"{ev['item_key']}#{s['id']}", "item_key": ev["item_key"], "section": s["id"], "heading": s["heading"],
                          "text": s["text"], "lang": s["lang"], "pair": s.get("pair"), "pair_status": s.get("pair_status"),
                          "doc_title": doc.get("title") or "", "plan_year": md.get("plan_year") or None, "plans": md.get("plans") or [],
                          "owner_ok": owner_ok})
        return units

    def check(self, u, ev):
        """Return (status, other_unit_id, detail) for one unit against everything registered so far."""
        self.b.use("dedupe.hash_lookup")
        h = norm_hash(u["text"])
        for uid, r in self.registry.items():
            if r["status"] in ("unique", "canonical") and r["norm_hash"] == h and r["lang"] == u["lang"] and r["item_key"] != u["item_key"]:
                return "merged", uid, "exact duplicate after normalisation"
        self.b.use("dedupe.topic_facts")
        facts = topic_facts(f"{u['doc_title']}\n{u['heading']}\n{u['text']}")
        for name, value in facts.items():
            auth = self.authority.get(name)
            if auth and auth["value"] != value and auth["unit_id"] != u["unit_id"]:
                return "conflict", auth["unit_id"], f"{name}: {value} here vs {auth['value']} in the source of record ({auth['source']})"
        self.b.use("dedupe.similar_search")
        words = content_words(u["text"])
        best, best_uid = 0.0, None
        for uid, r in self.registry.items():
            if r["status"] in ("unique", "canonical") and r["lang"] == u["lang"] and r["item_key"] != u["item_key"] \
                    and self.comparable(u, r):
                j = jaccard(words, r["words"])
                if j > best:
                    best, best_uid = j, uid
        if best >= self.near:
            self.b.use("dedupe.judge_pair")
            other = self.registry[best_uid]
            if numeric_facts(u["text"]) != set(other["facts"]) and numeric_facts(u["text"]) and other["facts"]:
                return "conflict", best_uid, f"near-duplicate (similarity {best:.2f}) with different numbers"
            return "near_duplicate", best_uid, f"near-duplicate (similarity {best:.2f})"
        return "unique", None, ""

    @staticmethod
    def comparable(u, r):
        """Different plan years or different plans are versions or variants, not duplicates."""
        if u["plan_year"] and r.get("plan_year") and u["plan_year"] != r["plan_year"]:
            return False
        if u["plans"] and r.get("plans") and not set(u["plans"]) & set(r["plans"]):
            return False
        return True

    def register(self, u, ev, status):
        self.registry[u["unit_id"]] = {"item_key": u["item_key"], "version_hash": ev["version_hash"], "lang": u["lang"], "status": status,
                                       "norm_hash": norm_hash(u["text"]), "words": sorted(content_words(u["text"])),
                                       "plan_year": u["plan_year"], "plans": u["plans"],
                                       "facts": sorted(numeric_facts(u["text"])), "source": ev["source"], "merged": []}
        for name, value in topic_facts(f"{u['doc_title']}\n{u['heading']}\n{u['text']}").items():
            if name not in self.authority and ev["source"] == "SharePoint" and u["owner_ok"]:
                self.authority[name] = {"value": value, "unit_id": u["unit_id"], "source": ev["source"]}

    def process(self, todo):
        loaded = []
        for seq, ev in todo:
            doc = self.read_upstream_json(ev["pointer"], "language.read")
            for uid in [k for k, r in self.registry.items() if r["item_key"] == ev["item_key"]]:   # a new version replaces the old units
                del self.registry[uid]
            loaded.append((seq, ev, doc))
        # facts from the source of record are registered first, then everything else in a stable order
        loaded.sort(key=lambda x: (SOURCE_ORDER.get(x[1]["source"], 9), x[1]["source_item_id"]))
        for seq, ev, doc in loaded:
            units = self.build_units(ev, doc)
            counts = {"unique": 0, "merged": 0, "held": 0, "dropped": 0}
            for u in units:
                status, other, detail = self.check(u, ev)
                decision = self.decision(u["unit_id"], ev["version_hash"])
                if status in ("near_duplicate", "conflict") and decision:
                    status = {"keep": "unique", "merge": "merged", "drop": "dropped"}[decision]
                    self.release(u["unit_id"])
                    self.outcome(f"decision_{decision}", u["unit_id"])
                if status == "merged":
                    if not self.dry_run:
                        self.b.use("dedupe.merge")
                    u["status"], u["merged_into"] = "merged", other
                    if other in self.registry:
                        self.registry[other]["status"] = "canonical"
                        self.registry[other]["merged"] = sorted(set(self.registry[other]["merged"]) | {u["unit_id"]})
                    counts["merged"] += 1
                    self.outcome("merged", u["unit_id"])
                    if not self.dry_run:
                        self.b.append_jsonl(("reports", "merge_log.jsonl"), {"ts": now(), "run_id": self.run_id, "unit_id": u["unit_id"],
                                                                             "action": "merged_into", "subject": other, "reason": "exact_duplicate"})
                elif status in ("near_duplicate", "conflict"):
                    reason = "near_duplicate" if status == "near_duplicate" else "conflict_of_authority"
                    u["status"], u["related"], u["hold_reason"] = "held", other, reason
                    self.hold(u["unit_id"], reason, ev["version_hash"], f"{detail}; compare with {other}", ev["item_key"])
                    counts["held"] += 1
                elif status == "dropped":
                    u["status"] = "dropped"
                    counts["dropped"] += 1
                else:
                    u["status"] = "unique"
                    self.register(u, ev, "unique")
                    counts["unique"] += 1
                    self.outcome("unique", u["unit_id"])
            if self.dry_run:
                continue
            for u in units:
                if u["unit_id"] in self.registry:
                    r = self.registry[u["unit_id"]]
                    u["status"] = r["status"]
                    u["provenance"] = [u["unit_id"]] + r["merged"]
            out = {k: doc.get(k) for k in ("item_key", "source", "source_item_id", "version_hash", "title", "owner", "readers", "state",
                                           "modified", "metadata", "phi_report", "parity")}
            out.update({"units": units, "deduped_at": now(), "run_id": self.run_id})
            pointer = self.save(ev, out)
            self.store[ev["item_key"]] = {"status": "done", "version_hash": ev["version_hash"], "pointer": pointer, "last_run": self.run_id}
            self.emit(self.out_event, ev["item_key"], source=ev["source"], source_item_id=ev["source_item_id"], version_hash=ev["version_hash"],
                      pointer=pointer, units=counts["unique"], merged=counts["merged"], held=counts["held"], upstream_event_seq=seq)
            self.b.audit("deduped", item_key=ev["item_key"], version_hash=ev["version_hash"], units=counts["unique"], merged=counts["merged"],
                         held=counts["held"], outcome="done")
        if not self.dry_run:
            self.b.use("update_store")
            self.b.write(("knowledge_store", "registry.json"), json.dumps(self.registry, sort_keys=True).encode())
            self.b.write(("knowledge_store", "fact_authority.json"), json.dumps(self.authority, indent=2, sort_keys=True).encode())


if __name__ == "__main__":
    sys.exit(main(DedupeAgent, HERE, "Remove Duplicates agent: doc.language_checked -> units (merged / held / unique) -> units.deduped"))
