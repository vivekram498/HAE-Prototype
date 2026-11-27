#!/usr/bin/env python3
# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Readiness checks agent (Job 6 / Agent 6): only current, complete units move on.

Consumes units.tagged from the Classify and tag agent (read-only). For every unit it labels freshness (Current / Due soon /
Expired / No date / Scheduled), checks drift against the last Ready version (a changed verbatim line needs a stricter gate),
runs the readiness checklist and decides Ready or Not ready. Not-ready documents go to the owner's queue; date problems can be
re-certified by the owner (decision "recertify"). Emits units.ready for the Embed and index agent.
  python3 readiness_agent.py [--dry-run | --review | --resolve ... | --verify-audit]
"""
import hashlib
import json
import os
import re
import sys
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from agentkit.base import BaseAgent, main  # noqa: E402
from agentkit.boundary import now  # noqa: E402
from agentkit.text import numeric_facts, strip_md  # noqa: E402

DATE_IN_TEXT = re.compile(r"(?:review by|next review|review date|valid to|expires?)\W{0,3}(\d{4}-\d{2}-\d{2})", re.I)
EFFECTIVE_IN_TEXT = re.compile(r"effective\W{0,3}(\d{4}-\d{2}-\d{2})", re.I)
BAD_OWNERS = {"", "unknown", "legacy-import", "legacy.import", "scanner service", "scanner"}


def to_date(s):
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s or "")
    return date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


class ReadinessAgent(BaseAgent):
    zone = "ready"
    out_event = "units.ready"

    def __init__(self, boundary, cfg=None):
        super().__init__(boundary)
        cfg = cfg or {}
        self.as_of = to_date(cfg.get("as_of") or "") or date.today()
        self.due_soon = int(self.g["due_soon_days"])
        self.versions = self._load(("knowledge_store", "ready_versions.json"), {})   # unit_id -> last Ready text hash + facts

    def dates(self, doc):
        self.b.use("readiness.extract_dates")
        md = doc.get("metadata") or {}
        text = " ".join(u["text"] for u in doc["units"])
        review = to_date(md.get("valid_to")) or to_date(md.get("review_date"))
        if not review:
            found = [to_date(x) for x in DATE_IN_TEXT.findall(text)]
            review = max([d for d in found if d], default=None)
        eff = to_date(md.get("effective_date"))
        if not eff:
            found = [to_date(x) for x in EFFECTIVE_IN_TEXT.findall(text)]
            eff = max([d for d in found if d], default=None)
        return review, eff

    def freshness(self, review, eff):
        if eff and eff > self.as_of:
            return "Scheduled"
        if not review:
            return "No date"
        if review < self.as_of:
            return "Expired"
        if review <= self.as_of + timedelta(days=self.due_soon):
            return "Due soon"
        return "Current"

    def drift(self, u):
        self.b.use("readiness.diff_sections")
        h = hashlib.sha256(strip_md(u["text"]).encode()).hexdigest()
        prev = self.versions.get(u["unit_id"])
        if not prev:
            return "new", h, None
        if prev["hash"] == h:
            return "unchanged", h, None
        self.b.use("readiness.explain_change")
        old, new = set(prev["facts"]), numeric_facts(u["text"])
        change = {"removed": sorted(old - new), "added": sorted(new - old)} if old != new else {"wording_only": True}
        return "changed", h, change

    def process(self, todo):
        for seq, ev in todo:
            doc = self.read_upstream_json(ev["pointer"], "tagged.read")
            review, eff = self.dates(doc)
            fresh = self.freshness(review, eff)
            owner_ok = (doc.get("owner") or "").strip().lower() not in BAD_OWNERS
            parity = doc.get("parity") or {}
            decision = self.decision(ev["item_key"], ev["version_hash"])
            recertified = decision == "recertify"
            if recertified:
                self.release(ev["item_key"])
                self.outcome("decision_recertify", ev["item_key"])
            ready, not_ready, results = [], [], []
            for u in doc["units"]:
                t = u["tags"]
                self.b.use("readiness.run_checks")
                checks = {
                    "phi_clean": bool(doc.get("phi_report")) and doc["phi_report"].get("residual_findings", 0) == 0,
                    "not_duplicate": u.get("status") in ("unique", "canonical"),
                    "date_valid": fresh in ("Current", "Due soon", "Scheduled") or recertified,
                    "tags_set": all([t.get("type"), t.get("intent"), t.get("audience"), t.get("plans")]),
                    "source_of_record": owner_ok,
                    "en_es_parity": not (t["type"] == "verbatim" and t["audience"] != "internal" and parity.get("missing_es"))
                                    and u.get("pair_status") != "facts_differ",
                    "complete": len(strip_md(u["text"])) >= 40 and (t["type"] != "guided_task" or
                                                                      len(re.findall(r"^\s*(?:\d+\.|- \[[ x]\])\s", u["text"], re.M)) >= 2),
                }
                drift, h, change = self.drift(u)
                stricter = drift == "changed" and t["type"] == "verbatim"
                if stricter:
                    self.b.use("readiness.byte_compare")
                is_ready = all(checks.values())
                r = {**u, "readiness": {"ready": is_ready, "checks": checks, "failed": [k for k, v in checks.items() if not v],
                                        "freshness": fresh, "review_by": str(review) if review else None,
                                        "effective": str(eff) if eff else None, "drift": drift, "change": change,
                                        "requires_legal_regate": stricter, "recertified": recertified}}
                results.append(r)
                (ready if is_ready else not_ready).append(r)
                self.outcome("ready" if is_ready else "not_ready", u["unit_id"])
                self.outcome(f"freshness_{fresh.lower().replace(' ', '_')}", u["unit_id"])
            if not_ready and not recertified:
                failed = sorted({f for r in not_ready for f in r["readiness"]["failed"]})
                self.hold(ev["item_key"], "not_ready", ev["version_hash"],
                          f"{len(not_ready)} of {len(results)} unit(s) not ready: {', '.join(failed)}; freshness {fresh}", ev["item_key"])
            elif not not_ready:
                self.release(ev["item_key"])
            if self.dry_run:
                continue
            for r in ready:
                self.versions[r["unit_id"]] = {"hash": hashlib.sha256(strip_md(r["text"]).encode()).hexdigest(),
                                               "facts": sorted(numeric_facts(r["text"])), "version_hash": ev["version_hash"]}
            out = {k: doc.get(k) for k in ("item_key", "source", "source_item_id", "version_hash", "title", "owner", "readers", "state",
                                           "modified", "metadata", "parity")}
            out.update({"units": results, "as_of": str(self.as_of), "checked_at": now(), "run_id": self.run_id})
            pointer = self.save(ev, out)
            self.store[ev["item_key"]] = {"status": "done", "version_hash": ev["version_hash"], "pointer": pointer, "last_run": self.run_id}
            self.emit(self.out_event, ev["item_key"], source=ev["source"], source_item_id=ev["source_item_id"], version_hash=ev["version_hash"],
                      pointer=pointer, ready=len(ready), not_ready=len(not_ready), upstream_event_seq=seq)
            self.b.audit("readiness_checked", item_key=ev["item_key"], version_hash=ev["version_hash"], ready=len(ready),
                         not_ready=len(not_ready), outcome="done")
        if not self.dry_run:
            self.b.use("update_store")
            self.b.write(("knowledge_store", "ready_versions.json"), json.dumps(self.versions, indent=2, sort_keys=True).encode())


if __name__ == "__main__":
    sys.exit(main(ReadinessAgent, HERE, "Readiness checks agent: units.tagged -> freshness, drift, checklist -> units.ready"))
