# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Remove Duplicates agent tests (standard library only):  python3 -m unittest discover -s tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chain  # noqa: E402
from common import BoundaryTests  # noqa: E402


class Dedupe(BoundaryTests, unittest.TestCase):
    JOB = "dedupe"

    def holds(self):
        return chain.load_json(os.path.join(self.ws, "knowledge_store", "holds.json"))

    def test_exact_duplicates_merge_with_provenance(self):
        merges = {m["unit_id"]: m["subject"] for m in chain.jl(os.path.join(self.ws, "reports", "merge_log.jsonl"))}
        self.assertEqual(merges["Confluence:CCOPS/880170#s1"], "ServiceNow:KB0010104#s1")         # vaccines FAQ = KB article
        self.assertTrue(any("FINAL_v2_copy" in k and "2026_All_Plans" in v for k, v in merges.items()))
        reg = chain.load_json(os.path.join(self.ws, "knowledge_store", "registry.json"))
        self.assertEqual(reg["ServiceNow:KB0010104#s1"]["status"], "canonical")
        self.assertIn("Confluence:CCOPS/880170#s1", reg["ServiceNow:KB0010104#s1"]["merged"])

    def test_conflicts_of_authority_go_to_the_content_owner(self):
        conflicts = {k for k, v in self.holds().items() if v["reason"] == "conflict_of_authority"}
        self.assertIn("Confluence:CCOPS/880149#s2", conflicts)           # FAQ-201: 2.5x vs 2x
        self.assertIn("Confluence:CCOPS/880149#s3", conflicts)           # FAQ-201: 7-10 days vs 5-7
        self.assertTrue(any("Legacy_Copay_Grid_2023" in k for k in conflicts))
        auth = chain.load_json(os.path.join(self.ws, "knowledge_store", "fact_authority.json"))
        self.assertEqual(auth["mail_order_multiplier"]["value"], 2.0)
        self.assertIn("Mail_Order_Pharmacy_Policy_2026", auth["mail_order_multiplier"]["unit_id"])

    def test_paraphrased_verbatim_is_held_as_near_duplicate(self):
        self.assertEqual(self.holds()["ServiceNow:KB0030304#s1"]["reason"], "near_duplicate")

    def test_plan_years_and_plans_are_not_duplicates(self):
        held = " ".join(self.holds())
        self.assertNotIn("Rx_Copay_Table_2027", held)
        self.assertNotIn("Summary_Silver_PPO", held)

    def test_english_and_spanish_are_never_merged(self):
        for m in chain.jl(os.path.join(self.ws, "reports", "merge_log.jsonl")):
            self.assertNotIn("_es", m["unit_id"])

    def test_reviewer_decision_releases_a_held_unit(self):
        a = self.agent()
        a.resolve("ServiceNow:KB0030304#s1", "drop", "KR-11")
        counts = self.agent().run()
        self.assertEqual(counts.get("decision_drop"), 1)
        self.assertNotIn("ServiceNow:KB0030304#s1", self.holds())


if __name__ == "__main__":
    unittest.main(verbosity=2)
