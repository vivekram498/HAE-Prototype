# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Governance tests (standard library only):  python3 -m unittest discover -s tests -v

Runs the real pipeline (ingest -> ... -> embed & index) into a temporary storage layer, then exercises governance end to end.
"""
import glob
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest

GOV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROTO = os.path.dirname(GOV)
AGENTS = os.path.join(PROTO, "Agents")
sys.path.insert(0, os.path.join(PROTO, "Storage Layer"))
sys.path.insert(0, os.path.join(AGENTS, "Embed and index agent", "tests"))
import chain  # noqa: E402  (the agents' chain builder: real agents, temporary storage)

AS_OF = "2026-11-27"
PLANTED_PHI = ["SMP-4821-3377", "Dorothy Pennington", "000-12-3456", "Samuel Whitaker", "SMP-5512-0934", "Alvarez"]


def load_gov():
    if GOV not in sys.path:
        sys.path.insert(0, GOV)
    spec = importlib.util.spec_from_file_location("governance_agent_mod", os.path.join(GOV, "governance_agent.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Governance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ws_chain = chain.build(None)                     # every agent, through embed & index
        cls.st = cls.ws_chain["storage"]
        cls.tmp = cls.ws_chain["tmp"]
        cls.G = load_gov()
        cls.cfg = {"storage_layer": "../Storage Layer", "workspace": os.path.join(cls.tmp, "gov-ws"), "ui_feed": os.path.join(cls.tmp, "ui"),
                   "inbox": os.path.join(cls.tmp, "inbox"), "as_of": AS_OF}
        cls.counts = cls.agent().run()
        cls.IndexAgent, cls.INDEX = chain.agent_class("index")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @classmethod
    def agent(cls, as_of=AS_OF):
        from agentkit.boundary import Boundary
        cfg = dict(cls.cfg, as_of=as_of)
        return cls.G.GovernanceAgent(Boundary(GOV, chain.storage(cls.st, "governance"), cls.cfg["workspace"]), cfg)

    def promote(self, as_of):
        from agentkit.boundary import Boundary
        ws = self.ws_chain["index"]
        return self.IndexAgent(Boundary(self.INDEX, chain.storage(self.st, "embed-index"), ws), {"as_of": as_of}).promote()

    def decide(self, case_id, gate, user, decision, **kw):
        did = self.G.append_decision(self.cfg, {"case_id": case_id, "gate": gate, "user_id": user, "decision": decision, **kw})
        a = self.agent()
        a.run()
        with open(a.b.ws_path("inbox_results.jsonl"), encoding="utf-8") as f:
            res = [r for r in (json.loads(l) for l in f if l.strip()) if r["decision_id"] == did][-1]
        return res, a.cases[case_id]

    def case(self, needle, heading=None, kind="publish"):
        cases = self.agent().cases.values()
        return next(c for c in cases if needle in c["item_key"] and c["kind"] == kind and (heading is None or heading in (c["heading"] or "")))

    def bus(self, topic):
        return [e for _, e in chain.storage(self.st, "orchestrator").bus.read(["governance", "embed-index"]) if e["event"] == topic]

    # ------------------------------------------------------------------ cases and routing
    def test_01_a_case_for_every_ready_indexed_unit_and_retirement(self):
        self.assertEqual(self.counts["case_opened_publish"], 56)
        self.assertEqual(self.counts["case_opened_retire"], 2)

    def test_02_routing_matrix(self):
        self.assertEqual([g["gate"] for g in self.case("KB0010103")["gates"]], ["knowledge_reviewer"])                     # article
        self.assertEqual([g["gate"] for g in self.case("Pricing_Disclaimer_and_Copay_Notice_2027", "Copay notice")["gates"]],
                         ["knowledge_reviewer", "legal"])                                                                    # verbatim
        crisis = self.case("CCOPS/880142")
        self.assertEqual([g["gate"] for g in crisis["gates"]], ["knowledge_reviewer", "legal", "clinical"])               # verbatim + clinical
        self.assertEqual([g["gate"] for g in self.case("KB0010105", kind="retire")["gates"]], ["knowledge_reviewer", "content_owner"])

    def test_03_package_shows_what_goes_live_and_the_evidence(self):
        c = self.case("Pricing_Disclaimer_and_Copay_Notice_2027", "Copay notice")
        p = c["package"]
        self.assertIn("$12", p["unit"]["text"])
        self.assertEqual(p["summary"]["label"], "Template summary (not AI-generated)")
        self.assertIn("Pricing disclaimer", p["where_used"]["must_read_disclaimers"])
        self.assertEqual(p["evidence"]["readiness"]["freshness"], "Scheduled")
        self.assertTrue(p["source"]["link"].startswith("https://sharepoint.example.com/"))

    # ------------------------------------------------------------------ rules on decisions
    def test_04_gate_order_role_signature_reason_and_input_guard(self):
        c = self.case("KB0030301", "Call opening")
        rv = c["gates"][0]["assignee"]
        self.assertIn("gate order", self.decide(c["case_id"], "legal", "U-LG1", "approve", reauth=True)[0]["reason"])
        self.assertIn("role", self.decide(c["case_id"], "knowledge_reviewer", "U-LG1", "approve")[0]["reason"])
        self.assertIn("reason code", self.decide(c["case_id"], "knowledge_reviewer", rv, "reject")[0]["reason"])
        res, _ = self.decide(c["case_id"], "knowledge_reviewer", rv, "approve", comment="caller Samuel Whitaker confirmed")
        self.assertIn("input guard", res["reason"])
        self.assertEqual(self.decide(c["case_id"], "knowledge_reviewer", rv, "approve")[0]["status"], "accepted")
        self.assertIn("re-authentication", self.decide(c["case_id"], "legal", "U-LG1", "approve")[0]["reason"])

    def test_05_maker_checker_and_one_person_one_gate(self):
        a = self.agent()
        c = self.case("KB0020201")
        a.cases[c["case_id"]]["editors"].append("Sam Okafor")
        self.assertIn("maker-checker", a.validate({"case_id": c["case_id"], "gate": "knowledge_reviewer", "user_id": "U-KR1", "decision": "approve"})[2])
        v = self.case("CCOPS/880142")
        a.cases[v["case_id"]]["gates"][0].update(status="approved", decided_by="U-LG1")
        a.cases[v["case_id"]]["gates"][1]["status"] = "pending"
        self.assertIn("two gates", a.validate({"case_id": v["case_id"], "gate": "legal", "user_id": "U-LG1", "decision": "approve", "reauth": True})[2])

    # ------------------------------------------------------------------ outcomes
    def test_06_scheduled_approval_promotes_only_on_its_publish_date(self):
        c = self.case("Pricing_Disclaimer_and_Copay_Notice_2027", "Copay notice")
        self.decide(c["case_id"], "knowledge_reviewer", c["gates"][0]["assignee"], "approve")
        res, case = self.decide(c["case_id"], "legal", "U-LG2", "approve", reauth=True, comment="Matches CS-07 v2027.1")
        self.assertEqual((res["status"], case["status"], case["publish_on"]), ("accepted", "scheduled", "2027-01-01"))
        self.assertTrue(case["gates"][1]["signature"])
        ev = [e for e in self.bus("governance.approved") if e["case_id"] == c["case_id"]][0]
        self.assertTrue(ev["scheduled"])
        self.assertNotIn("promoted_to_serving", self.promote(AS_OF))
        self.assertEqual(self.promote("2027-01-01").get("promoted_to_serving"), 1)
        s = chain.storage(self.st, "orchestrator")
        statuses = {r[0] for r in s.db["retrieval.db"].q("SELECT status FROM vectors WHERE unit_id=?", (c["unit_id"],))}
        self.assertEqual(statuses, {"serving"})
        self.agent().run()
        self.assertEqual(self.agent().cases[c["case_id"]]["status"], "published")

    def test_07_request_changes_opens_a_correction_ticket(self):
        c = self.case("Rx_Copay_Table_2026_All_Plans")
        res, case = self.decide(c["case_id"], "knowledge_reviewer", c["gates"][0]["assignee"], "request_changes", reason_code="out_of_date",
                                comment="Superseded by the 2027 table on 1 Jan")
        self.assertEqual(case["status"], "changes_requested")
        with open(os.path.join(self.cfg["workspace"], "tickets", "tickets.jsonl"), encoding="utf-8") as f:
            t = [json.loads(l) for l in f if l.strip()][-1]
        self.assertEqual((t["case_id"], t["source_system"], t["reason_code"], t["assignee"]), (c["case_id"], "SharePoint", "out_of_date", "Pharmacy Operations"))
        self.assertTrue([e for e in self.bus("governance.changes_requested") if e["case_id"] == c["case_id"]])

    def test_08_retirement_removes_from_the_index(self):
        c = self.case("KB0010105", kind="retire")
        self.decide(c["case_id"], "knowledge_reviewer", c["gates"][0]["assignee"], "approve")
        res, case = self.decide(c["case_id"], "content_owner", "U-CO1", "approve")
        self.assertEqual(case["status"], "retire_approved")
        self.assertEqual(self.promote(AS_OF).get("retired_from_index"), 1)
        self.assertTrue([e for e in self.bus("units.retired") if e["item_key"] == "ServiceNow:KB0010105"])

    def test_09_overdue_gates_escalate_once(self):
        first = self.agent(as_of="2026-12-15").run().get("sla_breach", 0)
        self.assertGreater(first, 0)
        self.assertEqual(self.agent(as_of="2026-12-15").run().get("sla_breach", 0), 0)

    # ------------------------------------------------------------------ UI feed, API handlers, storage, boundaries
    def test_10_ui_feed_is_complete_and_phi_free(self):
        ui = self.cfg["ui_feed"]
        for f in ("queue.json", "dashboard.json", "roster.json", "decision_contract.json", "decision_results.json", "meta.json"):
            self.assertTrue(os.path.isfile(os.path.join(ui, f)), f)
        self.assertEqual(len(glob.glob(os.path.join(ui, "cases", "GC-*.json"))), 58)
        text = chain.all_text(ui) + chain.all_text(self.cfg["workspace"])
        for v in PLANTED_PHI:
            self.assertNotIn(v, text, v)

    def test_11_api_handlers(self):
        import ui_handlers
        cfg = self.cfg
        self.assertEqual(ui_handlers.handle("GET", "/api/meta", cfg=cfg)[0], 200)
        code, rows = ui_handlers.handle("GET", "/api/queue?user=U-KR1", cfg=cfg)
        self.assertEqual(code, 200)
        self.assertTrue(all(any(g["assignee"] == "U-KR1" and g["status"] == "pending" for g in r["gates"]) for r in rows))
        self.assertEqual(ui_handlers.handle("GET", f"/api/cases/{rows[0]['case_id']}", cfg=cfg)[0], 200)
        self.assertEqual(ui_handlers.handle("GET", "/api/cases/../../etc", cfg=cfg)[0], 404)
        self.assertEqual(ui_handlers.handle("POST", "/api/decisions", {"case_id": rows[0]["case_id"]}, cfg=cfg)[0], 400)
        self.assertEqual(ui_handlers.handle("POST", "/api/decisions", {"case_id": rows[0]["case_id"], "gate": "knowledge_reviewer", "user_id": "U-KR1",
                                                                       "decision": "approve", "comment": "member SMP-4821-3377"}, cfg=cfg)[0], 422)
        code, out = ui_handlers.handle("POST", "/api/decisions", {"case_id": rows[0]["case_id"], "gate": "knowledge_reviewer", "user_id": "U-KR1",
                                                                  "decision": "approve", "unexpected": "dropped"}, cfg=cfg)
        self.assertEqual(code, 202)
        with open(os.path.join(cfg["inbox"], "decisions.jsonl"), encoding="utf-8") as f:
            last = json.loads(f.read().splitlines()[-1])
        self.assertEqual((last["decision_id"], last["channel"]), (out["decision_id"], "web"))
        self.assertNotIn("unexpected", last)

    def test_12_storage_access(self):
        from storagekit import StorageError
        s = chain.storage(self.st, "governance")
        self.assertTrue(s.objects.list("governance"))
        with self.assertRaises(StorageError):
            s.objects.get(chain.storage(self.st, "ingest").objects.list("normalized")[0])
        with self.assertRaises(StorageError):
            s.vectors.promote("x", "y", "2099-01-01")
        ok, n, _ = chain.storage(self.st, "orchestrator").audit.verify()
        self.assertTrue(ok)
        unit = chain.storage(self.st, "orchestrator").knowledge.units("ServiceNow:KB0010103")[0]
        self.assertIn(unit["approval_status"], (None, "approved", "published"))

    def test_13_boundaries(self):
        from agentkit.boundary import Boundary, BoundaryError
        for f in ("constitution.md", "skills.md", "guardrails.md"):
            d = tempfile.mkdtemp()
            for g in ("constitution.md", "skills.md", "guardrails.md", "roster.json"):
                if g != f:
                    shutil.copy(os.path.join(GOV, g), d)
            with self.subTest(f), self.assertRaises(BoundaryError):
                Boundary(d, chain.storage(self.st, "governance"), tempfile.mkdtemp())
        with self.assertRaises(BoundaryError):
            Boundary(GOV, chain.storage(self.st, "embed-index"), tempfile.mkdtemp())     # identity must match
        with self.assertRaises(BoundaryError):
            Boundary(GOV, chain.storage(self.st, "governance"), tempfile.mkdtemp()).use("publish_to_serving")


if __name__ == "__main__":
    unittest.main(verbosity=2)
