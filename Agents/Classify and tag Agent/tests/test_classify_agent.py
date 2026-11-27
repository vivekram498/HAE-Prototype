# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Classify and tag agent tests (standard library only):  python3 -m unittest discover -s tests -v"""
import glob
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chain  # noqa: E402
from common import BoundaryTests  # noqa: E402


class Classify(BoundaryTests, unittest.TestCase):
    JOB = "classify"

    def units(self):
        out = {}
        for p in glob.glob(os.path.join(self.ws, "tagged", "*", "*", "*.json")):
            for u in chain.load_json(p)["units"]:
                out[u["unit_id"]] = u["tags"]
        return out

    def test_types(self):
        u = self.units()
        self.assertEqual(u["ServiceNow:KB0030301#s1"]["type"], "verbatim")
        self.assertEqual(u["ServiceNow:KB0020201#s1"]["type"], "guided_task")
        self.assertEqual(u["ServiceNow:KB0010103#s1"]["type"], "article")

    def test_intents_and_kb(self):
        u = self.units()
        self.assertEqual(u["ServiceNow:KB0010103#s1"]["intent"], "BEN.OTC.INFO")
        self.assertEqual(u["ServiceNow:KB0010103#s1"]["kb"], "benefits")
        self.assertEqual(u["ServiceNow:KB0020201#s1"]["intent"], "RX.REFILL.STANDARD")

    def test_spanish_inherits_its_english_pair(self):
        self.assertEqual(self.units()["ServiceNow:KB0030301#s2"]["intent"], "MEM.SCRIPT.OPEN")

    def test_audience_from_source_and_never_widened(self):
        u = self.units()
        self.assertEqual(u["ServiceNow:KB0010103#s1"]["audience"], "member")     # ServiceNow "Members - Public"
        self.assertEqual(u["ServiceNow:KB0020201#s1"]["audience"], "advocate")   # ServiceNow "Advocates"
        confluence = [t for k, t in u.items() if k.startswith("Confluence:")]
        self.assertFalse([t for t in confluence if t["audience"] == "member"])     # no Confluence page becomes member-facing
        runbooks = [t for k, t in u.items() if k.startswith("Confluence:AEPLAT/")]
        self.assertTrue(runbooks and all(t["audience"] == "internal" for t in runbooks))      # runbooks stay internal
        self.assertTrue(any(t["intent"] == "INTERNAL.OPS" for t in runbooks))

    def test_text_can_narrow_audience(self):
        self.assertEqual(self.units()["Confluence:KOPS/880135#s1"]["audience"], "internal")   # "Internal process for Knowledge Operations"

    def test_domains(self):
        u = self.units()
        self.assertEqual(u["ServiceNow:KB0030301#s1"]["domain"], "legal")
        self.assertEqual(u["Confluence:CCOPS/880142#s1"]["domain"], "clinical")   # member-in-crisis verbatim

    def test_applicability(self):
        u = self.units()
        gold = [t for k, t in u.items() if "Summary_Gold_HMO" in k][0]
        self.assertEqual(gold["plans"], ["GOLD-HMO"])
        self.assertEqual(gold["plan_year"], "2027")
        holds = chain.load_json(os.path.join(self.ws, "knowledge_store", "holds.json"))
        self.assertEqual(holds["Confluence:CCOPS/880163#s1"]["reason"], "applicability_unconfirmed")   # FAQ-203: $1,500 with no plan

    def test_author_decision_accepts_a_held_unit(self):
        self.agent().resolve("Confluence:CCOPS/880163#s1", "accept", "AUTH-3")
        counts = self.agent().run()
        self.assertEqual(counts.get("decision_accept"), 1)
        self.assertTrue(self.units()["Confluence:CCOPS/880163#s1"].get("confirmed_by_author"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
