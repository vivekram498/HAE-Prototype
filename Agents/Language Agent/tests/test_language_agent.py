# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Language agent tests (standard library only):  python3 -m unittest discover -s tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chain  # noqa: E402
from common import BoundaryTests  # noqa: E402


class Language(BoundaryTests, unittest.TestCase):
    JOB = "language"

    def doc(self, needle):
        import glob
        p = [x for x in glob.glob(os.path.join(self.ws, "language", "*", "*", "*.json")) if needle in x][0]
        return chain.load_json(p)

    def tasks(self):
        return chain.jl(os.path.join(self.ws, "tasks", "human_tasks.jsonl"))

    def test_every_scrubbed_document_is_checked(self):
        self.assertEqual(self.counts["language_checked"], 47)          # FAQ-202 is still held by the PHI agent
        self.assertEqual(self.counts["ignored_doc.held"], 1)

    def test_sections_labelled(self):
        self.assertEqual(self.doc("KB0010101_es")["languages"], {"es": 1})
        self.assertIn("mixed", self.doc("880128")["languages"])          # SOP-104 mixes English and Spanish
        anoc = self.doc("Annual_Notice")
        self.assertEqual([s["lang"] for s in anoc["sections"]][-1], "es")

    def test_twin_documents_are_paired_and_differing_facts_go_to_translation(self):
        es = self.doc("KB0010101_es")["sections"][0]
        self.assertEqual(es["pair"]["item_key"], "ServiceNow:KB0010101")
        self.assertEqual(es["pair_status"], "facts_differ")              # the Spanish omits the Tier 5 row
        t = [x for x in self.tasks() if x["reason"] == "facts_differ"]
        self.assertEqual({x["assignee_role"] for x in t}, {"translation_reviewer"})

    def test_spanish_summaries_are_not_flagged(self):
        self.assertEqual(self.doc("Annual_Notice")["sections"][-1]["pair_status"], "facts_match")

    def test_missing_spanish_verbatim_goes_to_legal(self):
        t = [x["item_key"] for x in self.tasks() if x["reason"] == "missing_es_verbatim"]
        self.assertEqual(len(t), 4)
        self.assertIn("ServiceNow:KB0030302", t)
        self.assertTrue(all(x["assignee_role"] == "legal" for x in self.tasks() if x["reason"] == "missing_es_verbatim"))

    def test_spanish_drafting_needs_an_llm_and_is_refused(self):
        with self.assertRaises(self.BoundaryError):
            self.Boundary(self.AGENT, chain.storage(self.st, self.principal), os.path.join(self.ws_chain["tmp"], "x")).use("draft_spanish")

    def test_parity_report_ranks_missing_verbatim_first(self):
        with open(os.path.join(self.ws, "reports", "parity_report.md"), encoding="utf-8") as f:
            rows = [l for l in f if l.startswith("| ") and "Document" not in l]
        self.assertIn("missing ES verbatim", rows[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
