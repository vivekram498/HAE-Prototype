#!/usr/bin/env python3
# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Embed and index agent (Job 7 / Agent 7): searchable in staging; served only after approval.

Consumes units.ready from the Readiness checks agent (read-only). Chunks each Ready unit (tables and verbatim kept whole, a
context header added), adds likely questions from the taxonomy, embeds it and upserts it into the STAGING index (vectors +
BM25), then re-runs the golden questions (recall@k). A recall drop versus the last release blocks the release. promote() to
the serving index runs only on a governance.approved event (Step 4), so it is refused here. Emits units.indexed_staging.
  python3 index_agent.py [--dry-run | --search "question" | --promote | --review | --resolve ... | --verify-audit]
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from agentkit.base import BaseAgent, main  # noqa: E402
from agentkit.boundary import BoundaryError, now  # noqa: E402
from agentkit.text import BM25, cosine, embed, rrf  # noqa: E402


class IndexAgent(BaseAgent):
    zone = "manifests"
    out_event = "units.indexed_staging"

    def __init__(self, boundary, cfg=None):
        super().__init__(boundary)
        self.tax = {i["id"]: i for i in boundary.read_reference("taxonomy.json")["intents"]}
        self.golden = boundary.read_reference("golden_set.json")
        self.chunks = self._load(("index", "staging", "chunks.json"), {})
        self.release_state = self._load(("knowledge_store", "release.json"), {})
        self.max_chars = int(self.g["max_chunk_chars"])
        self.cfg_as_of = (cfg or {}).get("as_of")

    # ------------------------------------------------------------------ chunking + embedding
    def chunk(self, unit):
        self.b.use("index.chunk")
        paras = [p for p in re.split(r"\n{2,}", unit["text"]) if p.strip()]
        out, cur = [], ""
        for p in paras:   # never split inside a paragraph, table or verbatim line
            if cur and len(cur) + len(p) > self.max_chars:
                out.append(cur)
                cur = p
            else:
                cur = (cur + "\n\n" + p).strip()
        if cur:
            out.append(cur)
        return out

    def chunk_record(self, doc, u, n, text):
        t = u["tags"]
        intent = self.tax.get(t["intent"], {})
        header = f"{doc.get('title')} › {u['heading']} [{t['intent']}]"
        questions = intent.get("utterances", {}).get("en", []) + intent.get("utterances", {}).get("es", [])
        self.b.use("index.add_questions")
        search_text = "\n".join([header, text] + questions)
        self.b.use("index.embed")
        return {"chunk_id": f"{u['unit_id']}~c{n}", "unit_id": u["unit_id"], "item_key": doc["item_key"], "version_hash": doc["version_hash"],
                "title": doc.get("title"), "heading": u["heading"], "header": header, "text": text, "questions": questions,
                "kb": t.get("kb"), "intent": t["intent"], "type": t["type"], "domain": t["domain"], "lang": u.get("lang"),
                "audience": t["audience"], "plans": t["plans"], "states": t["states"], "plan_year": t.get("plan_year"),
                "freshness": u["readiness"]["freshness"], "effective": u["readiness"]["effective"],
                "requires_legal_regate": u["readiness"]["requires_legal_regate"], "status": "staging",
                "vector": embed(search_text), "search_text": search_text}

    # ------------------------------------------------------------------ search + golden set
    def search(self, q, chunks, k=5, audience=None):
        self.b.use("index.search_staging")
        items = [c for c in chunks.values() if c["status"] == "staging" and (audience is None or c["audience"] == audience)]
        if not items:
            return []
        bm = BM25([c["search_text"] for c in items]).scores(q)
        qv = embed(q)
        by_bm = [items[i]["chunk_id"] for i in sorted(range(len(items)), key=lambda i: -bm[i]) if bm[i] > 0]
        by_vec = [c["chunk_id"] for c in sorted(items, key=lambda c: -cosine(qv, c["vector"]))]
        ids = rrf(by_bm, by_vec)[:k]
        return [chunks[i] for i in ids]

    def golden_recall(self, chunks):
        self.b.use("index.run_golden_set")
        k = int(self.golden.get("k", 5))
        intents_present = {c["intent"] for c in chunks.values() if c["status"] == "staging"}
        answerable = [q for q in self.golden["questions"] if q["intent"] in intents_present]
        hits = [q for q in answerable if any(c["intent"] == q["intent"] for c in self.search(q["q"], chunks, k))]
        recall = round(len(hits) / len(answerable), 3) if answerable else 0.0
        coverage = round(len(answerable) / len(self.golden["questions"]), 3)
        misses = [q["q"] for q in answerable if q not in hits]
        return {"k": k, "recall": recall, "coverage": coverage, "answerable": len(answerable), "total": len(self.golden["questions"]),
                "missed": misses, "not_in_staging": sorted({q["intent"] for q in self.golden["questions"]} - intents_present)}

    # ------------------------------------------------------------------ run
    def process(self, todo):
        if not todo:
            return
        candidate = dict(self.chunks)
        per_doc = []
        for seq, ev in todo:
            doc = self.read_upstream_json(ev["pointer"], "ready.read")
            kept = {}   # same version re-sent (a person settled a hold upstream): approved chunks stay serving
            for cid in [c for c, r in candidate.items() if r["item_key"] == ev["item_key"]]:   # replace superseded vectors
                if candidate[cid]["status"] == "serving" and candidate[cid]["version_hash"] == ev["version_hash"]:
                    kept[cid] = candidate[cid]
                del candidate[cid]
            ids = []
            for u in doc["units"]:
                if not u["readiness"]["ready"]:
                    continue
                for n, text in enumerate(self.chunk(u), 1):
                    rec = self.chunk_record(doc, u, n, text)
                    if rec["chunk_id"] in kept and kept[rec["chunk_id"]]["text"] == rec["text"]:
                        rec = kept[rec["chunk_id"]]
                    candidate[rec["chunk_id"]] = rec
                    ids.append(rec["chunk_id"])
            per_doc.append((seq, ev, doc, ids))
            self.outcome("indexed_units" if ids else "nothing_ready", ev["item_key"])

        report = self.golden_recall(candidate)
        last = self.release_state.get("recall")
        tolerance = float(self.g["recall_drop_tolerance"])
        blocked = last is not None and report["recall"] < last - tolerance
        if blocked and self.decision("release", self.release_state.get("version", "")) != "accept_recall":
            self.hold("release", "recall_drop", self.release_state.get("version", ""),
                      f"recall@{report['k']} {report['recall']} vs last release {last}", "release")
            self.outcome("release_blocked", "release")
            return
        if self.dry_run:
            self.outcome(f"recall_at_{report['k']}_{report['recall']}", "golden")
            return
        self.b.use("index.upsert_staging")
        self.chunks = candidate
        self.b.write(("index", "staging", "chunks.json"), json.dumps(self.chunks, ensure_ascii=False).encode("utf-8"))
        version = now()
        self.release_state = {"recall": report["recall"], "coverage": report["coverage"], "version": version, "chunks": len(self.chunks)}
        self.b.write(("knowledge_store", "release.json"), json.dumps(self.release_state, indent=2).encode())
        self.b.write(("reports", f"recall-{self.run_id}.json"), json.dumps(report, indent=2, ensure_ascii=False).encode("utf-8"))
        self.release("release")
        for seq, ev, doc, ids in per_doc:
            pointer = self.save(ev, {"item_key": ev["item_key"], "version_hash": ev["version_hash"], "chunks": ids, "index": "staging",
                                     "indexed_at": now(), "run_id": self.run_id})
            self.store[ev["item_key"]] = {"status": "done", "version_hash": ev["version_hash"], "pointer": pointer, "chunks": len(ids),
                                          "last_run": self.run_id}
            self.emit(self.out_event, ev["item_key"], source=ev["source"], source_item_id=ev["source_item_id"], version_hash=ev["version_hash"],
                      pointer=pointer, indexed=len(ids), upstream_event_seq=seq)
            self.b.audit("indexed_staging", item_key=ev["item_key"], version_hash=ev["version_hash"], indexed=len(ids), outcome="done")
        self.b.audit("golden_set", recall=report["recall"], detail=f"recall@{report['k']} over {report['answerable']} answerable "
                                                                     f"of {report['total']}; coverage {report['coverage']}", outcome="passed")
        self.outcome(f"recall_at_{report['k']}_{report['recall']}", "golden")

    # ------------------------------------------------------------------ extra commands
    def command(self, a):
        if a.search:
            for i, c in enumerate(self.search(a.search, self.chunks, a.top, a.audience), 1):
                print(f"{i}. [{c['intent']}] {c['header']}  ({c['audience']}, {c['freshness']})\n   {c['text'][:160].replace(chr(10), ' ')}")
            return True
        if a.promote:
            counts = self.promote()
            print(f"promote {self.run_id}")
            for k, v in sorted(counts.items()):
                print(f"  {k:<34} {v}")
            return True
        return False

    def promote(self):
        """Staging -> serving, only for units with a governance.approved event whose publish date has arrived.
        The storage layer re-checks the event itself, so this agent cannot promote anything on its own say-so."""
        self.b.use("index.promote")
        as_of = self.cfg_as_of or now()[:10]
        done = self._load(("knowledge_store", "promoted.json"), {})
        counts = {}

        def bump(k):
            counts[k] = counts.get(k, 0) + 1
        for seq, ev in self.b.storage.bus.read(["governance"]):
            if ev["event"] == "governance.approved":
                key = f"{ev['unit_id']}|{ev['version_hash']}"
                if key in done:
                    continue
                if (ev.get("publish_on") or "") > as_of:
                    bump("scheduled_not_yet_due")
                    continue
                n = self.b.storage.vectors.promote(ev["unit_id"], ev["version_hash"], as_of)
                for c in self.chunks.values():
                    if c["unit_id"] == ev["unit_id"] and c["version_hash"] == ev["version_hash"]:
                        c["status"] = "serving"
                done[key] = {"case_id": ev.get("case_id"), "promoted_at": now(), "chunks": n}
                self.emit("units.promoted", ev["item_key"], subject=ev["unit_id"], version_hash=ev["version_hash"], indexed=n)
                self.b.audit("promoted", unit_id=ev["unit_id"], version_hash=ev["version_hash"], indexed=n, outcome="serving")
                bump("promoted_to_serving")
            elif ev["event"] == "governance.retire_approved":
                key = f"retire|{ev['item_key']}"
                if key in done:
                    continue
                n = self.b.storage.vectors.retire(ev["item_key"], as_of)
                self.chunks = {k: c for k, c in self.chunks.items() if c["item_key"] != ev["item_key"]}
                done[key] = {"retired_at": now(), "chunks": n}
                self.emit("units.retired", ev["item_key"], indexed=n)
                self.b.audit("retired", item_key=ev["item_key"], indexed=n, outcome="retired")
                bump("retired_from_index")
        if counts and not self.dry_run:
            self.b.write(("index", "staging", "chunks.json"), json.dumps(self.chunks, ensure_ascii=False).encode("utf-8"))
            self.b.write(("knowledge_store", "promoted.json"), json.dumps(done, indent=1).encode())
            self.publish()
        return counts or {"nothing_to_promote": 0}


def extra(ap):
    ap.add_argument("--search", help="query the staging index")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--audience", choices=["member", "advocate", "internal"])
    ap.add_argument("--promote", action="store_true", help="promote staging to serving (needs governance.approved)")


if __name__ == "__main__":
    sys.exit(main(IndexAgent, HERE, "Embed and index agent: units.ready -> chunks, vectors, BM25 in staging -> units.indexed_staging",
                  extra=extra))
