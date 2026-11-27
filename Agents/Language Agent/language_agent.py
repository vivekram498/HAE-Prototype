#!/usr/bin/env python3
# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Language agent (Job 3 / Agent 3): label every section EN / ES, pair Spanish with English, check facts match, report gaps.

Consumes doc.scrubbed from the PHI scan & scrub agent (read-only) and emits doc.language_checked for the Remove Duplicates agent.
Standard-library Python 3.9+; nothing to install.   python3 language_agent.py [--dry-run | --review | --verify-audit]
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from agentkit.base import BaseAgent, main  # noqa: E402
from agentkit.boundary import now  # noqa: E402
from agentkit.text import detect_lang, numeric_facts, sections_from_md  # noqa: E402

ES_PREFIX = re.compile(r"^(ES|Spanish|Español)\s*[:\-]\s*", re.I)
SUMMARY = re.compile(r"resumen|summary", re.I)


class LanguageAgent(BaseAgent):
    zone = "language"
    out_event = "doc.language_checked"

    def __init__(self, boundary, cfg=None):
        super().__init__(boundary)
        self.tasks_opened = self._load(("knowledge_store", "tasks_opened.json"), {})

    def _task_once(self, subject, reason, version_hash, item_key):
        key = f"{subject}|{reason}|{version_hash}"
        if key in self.tasks_opened:
            return
        self.outcome(f"task_{reason}", subject)
        if self.dry_run:
            return
        task_id, role = self.task(subject, reason, item_key)
        self.tasks_opened[key] = task_id
        self.b.audit("handed_off", subject=subject, reason=reason, task_id=task_id, assignee_role=role, outcome="task_opened")

    def load_doc(self, ev):
        doc = self.read_upstream_json(ev["pointer_scrubbed"], "scrubbed.read")
        self.b.use("scrubbed.read")
        md = self.b.read_object(doc["pointer_markdown"]).decode("utf-8")
        self.b.use("language.detect")
        secs = []
        for sid, heading, body in sections_from_md(md):
            lang, share = detect_lang(heading + "\n" + body)
            if ES_PREFIX.match(heading):
                lang = "es"
            secs.append({"id": sid, "heading": heading, "text": body, "lang": lang, "share_es": share, "pair": None, "pair_status": None})
        return doc, secs

    def pair_within(self, key, secs):
        self.b.use("language.pair")
        by_heading = {s["heading"].lower(): s for s in secs if s["lang"] == "en"}
        last_en = None
        for s in secs:
            if s["lang"] == "en":
                last_en = s
            elif s["lang"] == "es":
                base = ES_PREFIX.sub("", s["heading"]).lower()
                en = by_heading.get(base) or last_en
                if en:
                    s["pair"] = {"item_key": key, "section": en["id"]}
                    en["pair"] = {"item_key": key, "section": s["id"]}
            elif s["lang"] == "mixed":
                s["pair"] = {"item_key": key, "section": s["id"]}

    def compare(self, a, b, version_hash, item_key, all_en=None):
        """a = English section, b = Spanish section. A Spanish summary only needs its facts to appear in the English document."""
        self.b.use("language.compare_facts")
        fa, fb = numeric_facts(a["text"]), numeric_facts(b["text"])
        if SUMMARY.search(b["heading"]) and all_en is not None:
            status = "facts_match" if fb <= numeric_facts(all_en) else "facts_differ"
        else:
            status = "facts_match" if fa == fb else "facts_differ"
        a["pair_status"] = b["pair_status"] = status
        if status == "facts_differ":
            self._task_once(f"{item_key}#{a['id']}", "facts_differ", version_hash, item_key)
        return status

    def process(self, todo):
        docs = {}
        for seq, ev in todo:
            doc, secs = self.load_doc(ev)
            self.pair_within(ev["item_key"], secs)
            docs[ev["item_key"]] = (seq, ev, doc, secs)

        # twins across documents: a ServiceNow "<number>_es" record pairs with "<number>"
        for key, (seq, ev, doc, secs) in docs.items():
            m = re.match(r"(ServiceNow:\w+)_es$", key)
            if not m:
                continue
            en_key = m.group(1)
            if en_key in docs:
                en_secs = docs[en_key][3]
            elif self.store.get(en_key, {}).get("pointer"):
                with open(self.b.ws_path(self.store[en_key]["pointer"]), encoding="utf-8") as f:
                    en_secs = json.load(f)["sections"]
            else:
                continue
            for es_s, en_s in zip([s for s in secs if s["lang"] == "es"], [s for s in en_secs if s["lang"] == "en"]):
                es_s["pair"] = {"item_key": en_key, "section": en_s["id"]}
                if en_key in docs:
                    en_s["pair"] = {"item_key": key, "section": es_s["id"]}
                    self.compare(en_s, es_s, ev["version_hash"], en_key)
                else:
                    self.compare(dict(en_s), es_s, ev["version_hash"], key)

        parity_rows = []
        for key, (seq, ev, doc, secs) in docs.items():
            for s in secs:  # pairs inside the document
                if s["lang"] == "es" and s["pair"] and s["pair"]["item_key"] == key and s["pair_status"] is None:
                    en = next(x for x in secs if x["id"] == s["pair"]["section"])
                    self.compare(en, s, ev["version_hash"], key, "\n".join(x["text"] for x in secs if x["lang"] == "en"))
            langs = {}
            for s in secs:
                langs[s["lang"]] = langs.get(s["lang"], 0) + 1
            twin = re.match(r"(ServiceNow:\w+)_es$", key) or (key + "_es") in docs or (key + "_es") in self.store
            has_es = langs.get("es", 0) + langs.get("mixed", 0) > 0 or bool(twin)
            has_en = langs.get("en", 0) + langs.get("mixed", 0) > 0 or bool(re.match(r".*_es$", key))
            verbatim = any("Verbatim (" in s["text"] for s in secs)
            audience = (doc.get("metadata", {}).get("audience_hint") or "").lower()
            internal = audience == "internal" or "internal" in doc.get("metadata", {}).get("labels", [])
            missing_es = has_en and not has_es and not internal
            if missing_es and verbatim:
                self._task_once(key, "missing_es_verbatim", ev["version_hash"], key)
            issues = sum(1 for s in secs if s["pair_status"] == "facts_differ") + (1 if missing_es else 0)
            parity_rows.append({"item_key": key, "title": doc.get("title"), "verbatim": verbatim, "has_en": has_en, "has_es": has_es,
                                "missing_es": missing_es, "facts_differ": sum(1 for s in secs if s["pair_status"] == "facts_differ"),
                                "internal": internal})
            self.outcome("language_checked", key)
            if self.dry_run:
                continue
            out = {"item_key": key, "source": ev["source"], "source_item_id": ev["source_item_id"], "version_hash": ev["version_hash"],
                   "title": doc.get("title"), "owner": doc.get("owner"), "readers": doc.get("readers", []), "state": doc.get("state"),
                   "modified": doc.get("modified"), "metadata": doc.get("metadata", {}), "phi_report": doc.get("phi_report", {}),
                   "languages": langs, "sections": secs,
                   "parity": {"has_en": has_en, "has_es": has_es, "missing_es": missing_es, "verbatim": verbatim,
                              "spanish_draft": "not generated: drafting needs an LLM, which is disabled in this prototype"},
                   "checked_at": now(), "run_id": self.run_id}
            pointer = self.save(ev, out)
            self.store[key] = {"status": "done", "version_hash": ev["version_hash"], "pointer": pointer, "last_run": self.run_id}
            self.emit(self.out_event, key, source=ev["source"], source_item_id=ev["source_item_id"], version_hash=ev["version_hash"],
                      pointer=pointer, sections=len(secs), languages=langs, parity_issues=issues, upstream_event_seq=seq)
            self.b.audit("language_checked", item_key=key, version_hash=ev["version_hash"], languages=langs, parity_issues=issues,
                         outcome="done")

        if parity_rows and not self.dry_run:
            self.b.use("write_parity_report")
            parity_rows.sort(key=lambda r: (not (r["missing_es"] and r["verbatim"]), not r["facts_differ"], not r["missing_es"], r["item_key"]))
            lines = ["# EN / ES parity report", "", f"Run `{self.run_id}` · {now()} · ranked: missing Spanish verbatim first, then facts that differ, then other gaps", "",
                     "| Document | Verbatim | EN | ES | Facts differ | Gap |", "|---|---|---|---|---|---|"]
            for r in parity_rows:
                gap = "**missing ES verbatim → Legal**" if r["missing_es"] and r["verbatim"] else ("missing ES" if r["missing_es"] else "")
                lines.append(f"| {r['title']} (`{r['item_key']}`) | {'yes' if r['verbatim'] else ''} | {'✓' if r['has_en'] else ''} | "
                             f"{'✓' if r['has_es'] else ''} | {r['facts_differ'] or ''} | {gap} |")
            self.b.write(("reports", "parity_report.md"), ("\n".join(lines) + "\n").encode("utf-8"))
            self.b.write(("knowledge_store", "tasks_opened.json"), json.dumps(self.tasks_opened, indent=2).encode())


if __name__ == "__main__":
    sys.exit(main(LanguageAgent, HERE, "Language agent: doc.scrubbed -> EN/ES labels, pairs, parity report -> doc.language_checked"))
