# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Embed and index agent tests (standard library only):  python3 -m unittest discover -s tests -v"""
import argparse
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chain  # noqa: E402
from common import BoundaryTests  # noqa: E402


class Index(BoundaryTests, unittest.TestCase):
    JOB = "index"

    def chunks(self):
        return chain.load_json(os.path.join(self.ws, "index", "staging", "chunks.json"))

    def test_everything_is_in_staging_only(self):
        c = self.chunks()
        self.assertGreater(len(c), 20)
        self.assertEqual({x["status"] for x in c.values()}, {"staging"})

    def test_only_ready_units_are_indexed(self):
        items = {x["item_key"] for x in self.chunks().values()}
        self.assertNotIn("ServiceNow:KB0010104", items)          # expired
        self.assertNotIn("ServiceNow:KB0030302", items)          # verbatim with no Spanish
        self.assertIn("ServiceNow:KB0010103", items)

    def test_chunks_keep_tables_whole_and_carry_a_context_header(self):
        gold = [x for x in self.chunks().values() if "Summary_Gold_HMO" in x["item_key"] and x["intent"] == "RX.COST.TIER"][0]
        self.assertIn("| Tier 2 generic | $12 | $24 |", gold["text"])
        self.assertIn("[RX.COST.TIER]", gold["header"])
        self.assertTrue(gold["questions"])

    def test_hybrid_search_finds_the_right_intent(self):
        a = self.agent()
        top = a.search("How much does a Tier 2 generic cost?", a.chunks, 3)
        self.assertEqual(top[0]["intent"], "RX.COST.TIER")

    def test_golden_set_recall(self):
        rel = chain.load_json(os.path.join(self.ws, "knowledge_store", "release.json"))
        self.assertGreaterEqual(rel["recall"], 0.8)

    def test_promote_needs_governance_approval(self):
        self.assertEqual(self.agent().promote(), {"nothing_to_promote": 0})          # no approvals yet: nothing moves
        unit = next(iter(self.chunks().values()))
        with self.assertRaises(self.StorageError):                                   # and the storage layer refuses a direct promotion
            chain.storage(self.st, "embed-index").vectors.promote(unit["unit_id"], unit["version_hash"], "2099-01-01")

    def test_recall_drop_blocks_the_release(self):
        import json
        ws = os.path.join(self.ws_chain["tmp"], "index-recall")
        a = self.agent(ws=ws)
        os.makedirs(os.path.join(ws, "knowledge_store"), exist_ok=True)
        with open(os.path.join(ws, "knowledge_store", "release.json"), "w") as f:
            json.dump({"recall": 1.01, "version": "v0"}, f)                     # pretend the last release was perfect
        counts = self.agent(ws=ws).run()
        self.assertIn("release_blocked", counts)
        self.assertFalse(os.path.exists(os.path.join(ws, "index", "staging", "chunks.json")))
        self.assertEqual(chain.load_json(os.path.join(ws, "knowledge_store", "holds.json"))["release"]["reason"], "recall_drop")
        del a


if __name__ == "__main__":
    unittest.main(verbosity=2)
