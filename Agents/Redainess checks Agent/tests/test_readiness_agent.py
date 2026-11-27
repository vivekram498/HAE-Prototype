# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Readiness checks agent tests (standard library only):  python3 -m unittest discover -s tests -v"""
import glob
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chain  # noqa: E402
from common import BoundaryTests  # noqa: E402


class Readiness(BoundaryTests, unittest.TestCase):
    JOB = "readiness"

    def units(self):
        out = {}
        for p in glob.glob(os.path.join(self.ws, "ready", "*", "*", "*.json")):
            for u in chain.load_json(p)["units"]:
                out[u["unit_id"]] = u["readiness"]
        return out

    def test_freshness_labels(self):
        u = self.units()
        self.assertEqual(u["ServiceNow:KB0010104#s1"]["freshness"], "Expired")      # valid to 2026-09-01
        self.assertEqual(u["ServiceNow:KB0020205#s1"]["freshness"], "No date")
        self.assertEqual(u["ServiceNow:KB0010103#s1"]["freshness"], "Due soon")     # valid to 2027-01-01
        gold = [r for k, r in u.items() if "Summary_Gold_HMO" in k][0]
        self.assertEqual(gold["freshness"], "Scheduled")                            # effective 2027-01-01

    def test_ready_and_not_ready(self):
        u = self.units()
        self.assertTrue(u["ServiceNow:KB0010103#s1"]["ready"])
        self.assertFalse(u["ServiceNow:KB0010104#s1"]["ready"])
        self.assertIn("en_es_parity", u["ServiceNow:KB0010101#s1"]["failed"])      # Spanish facts differ
        self.assertIn("en_es_parity", u["ServiceNow:KB0030302#s1"]["failed"])      # verbatim with no Spanish

    def test_not_ready_documents_go_to_the_owner(self):
        holds = chain.load_json(os.path.join(self.ws, "knowledge_store", "holds.json"))
        self.assertEqual(holds["ServiceNow:KB0020205"]["reason"], "not_ready")
        tasks = chain.jl(os.path.join(self.ws, "tasks", "human_tasks.jsonl"))
        self.assertEqual({t["assignee_role"] for t in tasks}, {"content_owner"})

    def test_only_ready_units_counted_in_events(self):
        for ev in chain.jl(os.path.join(self.ws, "events", "outbox.jsonl")):
            if ev["event"] == "units.ready":
                self.assertIn("ready", ev)

    def test_drift_flags_a_changed_verbatim_line_for_legal(self):
        a = self.agent()
        u = {"unit_id": "X#s1", "text": 'Verbatim (Legal): "Tier 2 costs $12."'}
        a.versions["X#s1"] = {"hash": "old", "facts": ["$10"]}
        drift, _, change = a.drift(u)
        self.assertEqual(drift, "changed")
        self.assertEqual(change, {"removed": ["$10"], "added": ["$12"]})

    def test_owner_recertification_makes_an_undated_document_ready(self):
        self.agent().resolve("ServiceNow:KB0020205", "recertify", "OWN-5")
        self.agent().run()
        self.assertTrue(self.units()["ServiceNow:KB0020205#s1"]["ready"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
