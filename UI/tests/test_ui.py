# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Web UI tests (standard library only):  python3 -m unittest discover -s tests -v

Starts the real UI server on a free local port inside a temporary copy of the prototype (pipeline already run), then
drives the same HTTP endpoints the browser uses: customer channels, every kind of human-in-the-loop action, and admin.
"""
import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "Answer Engine", "tests"))
from sandbox import Sandbox  # noqa: E402

MAIL = "ServiceNow:KB0010102#s1"
PHI = "SMP-4821-3377"


class UITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sb = Sandbox()
        cls.sb.pipeline()
        cls.server_mod = cls.sb.load("UI", "server.py", "ui_server_under_test")
        cls.api = cls.server_mod.api
        assert cls.api.PROTO == cls.sb.root, "the UI under test must point at the sandbox"
        cls.server_mod.Handler.log_message = lambda *a: None       # keep test output readable
        cls.api.console = lambda *a: None
        cls.api.jobs.echo = lambda *a: None
        cls.srv = cls.server_mod.ThreadingHTTPServer(("127.0.0.1", 0), cls.server_mod.Handler)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.sb.close()

    # ------------------------------------------------------------------ helpers
    def call(self, path, body=None):
        req = urllib.request.Request(self.base + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                raw, ctype, code = r.read().decode(), r.headers.get("Content-Type", ""), r.status
        except urllib.error.HTTPError as e:
            raw, ctype, code = e.read().decode(), e.headers.get("Content-Type", ""), e.code
        return code, (json.loads(raw) if "json" in ctype else raw)

    def queue(self, role, uid):
        code, items = self.call(f"/api/queue?role={role}&user={uid}")
        self.assertEqual(code, 200)
        return items

    def act(self, **body):
        return self.call("/api/act", body)

    # ------------------------------------------------------------------ static files and basics
    def test_static_page_and_no_path_traversal(self):
        code, html = self.call("/")
        self.assertEqual(code, 200)
        self.assertIn("Answer Engine", html)
        code, js = self.call("/app.js")
        self.assertIn("function api(", js)
        for name in ("customer.js", "governance.js", "admin.js", "demo.js", "graph.js"):
            code, _ = self.call("/" + name)
            self.assertEqual(code, 200, name)
        _, other = self.call("/../../Storage%20Layer/storage_policy.md")
        self.assertIn("<!doctype html>", other.lower())         # falls back to the page, never a file outside static/

    def test_every_role_has_a_working_queue(self):
        _, users = self.call("/api/users")
        self.assertGreaterEqual(len(users), 10)
        for u in users:
            for role in u["roles"]:
                for item in self.queue(role, u["user_id"]):
                    self.assertIn("id", item)
                    self.assertIn("actions", item)

    # ------------------------------------------------------------------ governance gate -> promote -> customer channels
    def test_approve_in_queue_then_every_channel_answers(self):
        case = self.sb.case_for(MAIL)
        gate = case["gates"][0]
        uid = gate.get("assignee") or "U-KR1"
        code, before = self.call("/api/answer", {"question": "How long does mail order delivery take?", "channel": "member_chat"})
        self.assertEqual(before["status"], "abstained")
        code, r = self.act(user_id=uid, item_id=case["case_id"], decision="approve", gate=gate["gate"])
        self.assertEqual(code, 200, r)
        self.assertEqual(r["case_status"], "published")
        self.assertIn("promoted_to_serving", r["promote"])
        for ch in ("member_chat", "ivr", "sms", "email", "portal", "ai_agent", "advocate"):
            code, a = self.call("/api/answer", {"question": "How long does mail order delivery take?", "channel": ch})
            self.assertEqual(a["status"], "answered", ch)
            self.assertEqual(a["citation"]["unit_id"], MAIL)

    def test_gate_rules_reauth_reason_codes_and_input_guard(self):
        legal = next(c for c in self.sb.cases().values()
                     if c["status"] == "open" and [g["gate"] for g in c["gates"]][:2] == ["knowledge_reviewer", "legal"])
        cid = legal["case_id"]
        code, r = self.act(user_id="U-LG1", item_id=cid, decision="approve", gate="legal")
        self.assertEqual(code, 409)                                # Legal waits for the knowledge reviewer
        kr = legal["gates"][0].get("assignee") or "U-KR1"
        code, r = self.act(user_id=kr, item_id=cid, decision="approve")    # gate filled in by the server
        self.assertEqual(code, 200, r)
        code, r = self.act(user_id="U-LG1", item_id=cid, decision="approve")
        self.assertEqual(code, 409)
        self.assertIn("re-authentication", r["result"]["reason"])
        code, r = self.act(user_id="U-LG1", item_id=cid, decision="reject", reason_code="other", comment=f"member {PHI} called")
        self.assertEqual(code, 422)
        code, r = self.act(user_id="U-LG1", item_id=cid, decision="approve", reauth=True)
        self.assertEqual(code, 200, r)
        self.assertIn(r["case_status"], ("published", "scheduled"))   # scheduled = approved, goes live on its effective date

    def test_request_changes_opens_a_ticket(self):
        case = next(c for c in self.sb.cases().values() if c["status"] == "open" and c["unit_id"] != MAIL)
        uid = case["gates"][0].get("assignee") or "U-KR1"
        code, r = self.act(user_id=uid, item_id=case["case_id"], decision="request_changes", reason_code="not_a_code")
        self.assertEqual(code, 409)
        code, r = self.act(user_id=uid, item_id=case["case_id"], decision="request_changes", reason_code="wrong_fact",
                           comment="Numbers do not match the 2027 table")
        self.assertEqual(code, 200, r)
        _, tickets = self.call("/api/tickets")
        self.assertTrue(any(t.get("case_id") == case["case_id"] for t in tickets))

    # ------------------------------------------------------------------ pipeline agents' holds
    def test_agent_hold_decision_runs_the_pipeline(self):
        holds = [i for i in self.queue("author", "U-AU1") if i["source"] == "classify"]
        self.assertTrue(holds, "expected classify holds for authors")
        item = holds[0]["id"]
        code, r = self.act(user_id="U-AU1", item_id=item, decision="accept")
        self.assertEqual(code, 200, r)
        self.assertIn("8 governance", r["pipeline"])
        self.assertNotIn(item, [i["id"] for i in self.queue("author", "U-AU1")])
        # the settled unit flows all the way on: readiness, the index and governance pick it up (same source version)
        unit = holds[0]["subject"]
        _, cases = self.call("/api/cases")
        self.assertTrue(any(self.api.gov_cases()[c["case_id"]]["unit_id"] == unit for c in cases), f"no review case opened for {unit}")

    def test_privacy_reviewer_decides_phi_hold(self):
        holds = self.queue("privacy_reviewer", "U-PR1")
        if not holds:
            self.skipTest("no PHI hold in this data set")
        code, r = self.act(user_id="U-PR1", item_id=holds[0]["id"], decision="mask")
        self.assertEqual(code, 200, r)

    # ------------------------------------------------------------------ Legal verbatim -> author edits source -> new review
    def test_spanish_verbatim_round_trip(self):
        tasks = [i for i in self.queue("legal", "U-LG1") if i["actions"][0]["decision"] == "add_verbatim"
                 and i["subject"].startswith("ServiceNow:")]
        self.assertTrue(tasks)
        t = tasks[0]
        code, r = self.act(user_id="U-KR1", item_id=t["id"], decision="add_verbatim", text_es="Texto")
        self.assertEqual(code, 403)
        code, r = self.act(user_id="U-LG1", item_id=t["id"], decision="add_verbatim",
                           text_es="Gracias por llamar. Esta llamada puede ser grabada.")
        self.assertEqual(code, 200, r)
        tid = r["ticket_id"]
        _, tickets = self.call("/api/tickets")
        ticket = next(x for x in tickets if x["ticket_id"] == tid)
        self.assertEqual(ticket["item_key"], t["subject"])           # filed against the source item, not the task id
        mine = [i for i in self.queue("author", "U-AU1") if i["id"] == f"ticket|{tid}"]
        self.assertEqual([a["decision"] for a in mine[0]["actions"]], ["edit_source", "ticket_done"])
        _, src = self.call("/api/source?item_key=" + t["subject"])
        new_text = src["text"].rstrip() + "\n" + ticket["suggested_text"]
        code, r = self.act(user_id="U-LG1", item_id=f"ticket|{tid}", decision="edit_source", text=new_text)
        self.assertEqual(code, 403)                                   # only authors / content owners edit sources
        code, r = self.act(user_id="U-AU1", item_id=f"ticket|{tid}", decision="edit_source", text=new_text)
        self.assertEqual(code, 200, r)
        _, after = self.call("/api/source?item_key=" + t["subject"])
        self.assertNotEqual(after["version"], src["version"])
        self.assertIn("Gracias por llamar", after["text"])
        self.assertIn("1 ingest", r["pipeline"])                     # the pipeline picked the new version up ...
        opened = [c for c in self.sb.cases().values() if c["item_key"] == t["subject"] and c["status"] == "open"]
        held = [i for i in self.queue("content_owner", "U-CO1") if i["subject"].split("#")[0] == t["subject"]]
        self.assertTrue(opened or held, "... and it is back with people: a new review case, or a readiness hold")
        # the shipped Data Sources can always be put back
        sources = self.sb.load("UI", "sources.py", "ui_sources_under_test")
        self.assertIn(os.path.relpath(sources.locate(t["subject"])[1], sources.DATA).replace(os.sep, "/"), sources.restore_all())
        self.assertEqual(sources.get(t["subject"])["version"], src["version"])

    def test_sharepoint_is_not_editable_here(self):
        code, r = self.call("/api/source?item_key=SharePoint:Policy-and-Benefit-Documents/x.docx")
        self.assertGreaterEqual(code, 400)

    # ------------------------------------------------------------------ channel feedback
    def test_feedback_lands_in_reviewer_queue_and_guard_blocks_phi(self):
        _, a = self.call("/api/answer", {"question": "What is the weather in Tampa today?", "channel": "member_chat"})
        code, r = self.call("/api/feedback", {"interaction_id": a["interaction_id"], "kind": "missing"})
        self.assertEqual(code, 200)
        self.assertIn(r["task_id"], json.dumps(self.queue("knowledge_reviewer", "U-KR1")))
        code, _ = self.call("/api/feedback", {"interaction_id": a["interaction_id"], "kind": "wrong", "comment": f"I am {PHI}"})
        self.assertEqual(code, 422)

    # ------------------------------------------------------------------ admin
    def test_admin_settings_need_admin_role_and_ranges(self):
        code, _ = self.call("/api/admin/settings", {"user_id": "U-LG1", "settings": {"top_k": 4}})
        self.assertEqual(code, 403)
        code, _ = self.call("/api/admin/settings", {"settings": {"top_k": 4}})
        self.assertEqual(code, 403)
        code, _ = self.call("/api/admin/settings", {"user_id": "U-ADM1", "settings": {"confidence_floor": 9}})
        self.assertEqual(code, 400)
        code, r = self.call("/api/admin/settings", {"user_id": "U-ADM1", "settings": {"top_k": 4}})
        self.assertEqual((code, r["settings"]["top_k"]), (200, 4))
        self.call("/api/admin/settings", {"user_id": "U-ADM1", "settings": {"top_k": 3}})

    def test_dashboard_metrics_reports_and_sweep(self):
        code, m = self.call("/api/admin/metrics")
        self.assertEqual(code, 200)
        for key in ("queues", "answers", "cost", "storage"):
            self.assertIn(key, m)
        self.call("/api/answer", {"question": f"My ID is {PHI}. How long does mail order take?", "channel": "sms"})
        for kind in ("answers", "tasks", "decisions", "tickets", "units"):
            code, csv = self.call(f"/api/admin/report?kind={kind}")
            self.assertEqual(code, 200, kind)
            self.assertNotIn(PHI, csv)
        code, sw = self.call("/api/admin/floor_sweep")
        self.assertEqual(len(sw["rows"]), 8)

    def test_admin_evaluate_and_pipeline_run(self):
        code, ev = self.call("/api/admin/evaluate", {"user_id": "U-ADM1"})
        self.assertEqual(code, 200)
        self.assertEqual(ev["wrong_answer_instead_of_abstaining"], 0)
        code, r = self.call("/api/admin/pipeline", {"user_id": "U-KO1", "fresh": False})
        self.assertEqual(code, 200)
        self.assertTrue(r["ok"], r.get("output"))

    # ------------------------------------------------------------------ Admin › CLI
    def test_cli_runs_allowlisted_tools_only(self):
        code, r = self.call("/api/admin/cli", {"user_id": "U-LG1", "command": "prototype --status"})
        self.assertEqual(code, 403)                                         # admin / knowledge ops only
        code, r = self.call("/api/admin/cli", {"user_id": "U-ADM1", "command": "help"})
        self.assertIn("governance queue", r["output"])
        code, r = self.call("/api/admin/cli", {"user_id": "U-ADM1", "command": "python3 run_prototype.py --status"})
        self.assertEqual((code, r["exit"]), (200, 0))
        self.assertIn("Human task queue", r["output"])
        code, r = self.call("/api/admin/cli", {"user_id": "U-ADM1", "command": 'storage search "mail order" --audience member'})
        self.assertEqual(r["exit"], 0)
        for bad in ("rm -rf /", "storage reset --yes", "prototype --ui", "storage status --data /etc", "prototype --status; ls",
                    "governance decide GC-x --gate legal --decision approve --user U-LG1", f"answers ask \"I am {PHI}\""):
            code, r = self.call("/api/admin/cli", {"user_id": "U-ADM1", "command": bad})
            self.assertIn(code, (400, 422), bad)
        hist = os.path.join(self.sb.root, "UI", "workspace", "cli_history.jsonl")
        with open(hist, encoding="utf-8") as f:
            rows = [json.loads(l) for l in f]
        self.assertTrue(all(set(r) == {"ts", "user_id", "command", "exit", "seconds"} for r in rows))   # no output stored

    def test_cli_decision_is_recorded_as_the_acting_user(self):
        case = next(c for c in self.sb.cases().values() if c["status"] == "open" and c["unit_id"] != MAIL)
        code, r = self.call("/api/admin/cli", {"user_id": "U-KR1",
                                               "command": f"governance decide {case['case_id']} --gate knowledge_reviewer --decision approve"})
        self.assertEqual(code, 403)                                         # a reviewer is not an admin
        code, r = self.call("/api/admin/cli", {"user_id": "U-ADM1",
                                               "command": f"governance decide {case['case_id']} --gate knowledge_reviewer --decision approve"})
        self.assertEqual(code, 200)
        self.assertIn("--user U-ADM1", r["command"])                       # governance then refuses: the admin is not a reviewer
        self.assertNotEqual(r["exit"], 0)

    def test_static_types_are_fixed(self):
        req = urllib.request.urlopen(self.base + "/styles.css")
        self.assertTrue(req.headers["Content-Type"].startswith("text/css"))
        self.assertEqual(req.headers["X-Content-Type-Options"], "nosniff")
        req = urllib.request.urlopen(self.base + "/app.js")
        self.assertTrue(req.headers["Content-Type"].startswith("text/javascript"))

    def test_page_script_avoids_newer_syntax(self):
        static = os.path.join(self.sb.root, "UI", "static")
        for name in sorted(n for n in os.listdir(static) if n.endswith(".js")):
            with open(os.path.join(static, name), encoding="utf-8") as f:
                js = f.read()
            for token in ("??", "?.", "replaceAll(", ".at(", "structuredClone", "Object.fromEntries"):
                self.assertNotIn(token, js, f"{name}: {token} needs a newer browser than the prototype supports")

    # ------------------------------------------------------------------ new in the redesign
    def gate_item(self, role="knowledge_reviewer", prefix=None):
        for uid in {"knowledge_reviewer": ("U-KR1", "U-KR2", "U-KR3")}.get(role, ()):
            for it in self.queue(role, uid):
                if it["kind"] == "governance_gate" and (prefix is None or it["subject"].startswith(prefix)):
                    return it, uid
        self.skipTest("no open review case left in the sandbox")

    def test_governance_items_offer_every_action(self):
        it, _ = self.gate_item()
        self.assertEqual({a["decision"] for a in it["actions"]},
                         {"approve", "request_changes", "reject", "escalate", "edit", "merge", "add_verbatim", "retag", "comment"})

    def test_correct_tags_refreshes_the_open_case(self):
        it, uid = self.gate_item(prefix="ServiceNow:KB0020204")
        code, r = self.act(user_id=uid, item_id=it["id"], decision="retag", intent="RX.PA.INFO", audience="advocate", comment="status is part of PA info")
        self.assertEqual(code, 200, r)
        _, case = self.call("/api/case/" + it["id"])
        self.assertEqual(case["package"]["tags"]["intent"], "RX.PA.INFO")
        self.assertEqual(case["package"]["tags"]["corrected_by"], uid)
        self.assertEqual(case["status"], "open")                  # still waiting for a decision, now with the right tags
        code, r = self.act(user_id=uid, item_id=it["id"], decision="retag", intent="NOT.AN.INTENT")
        self.assertEqual(code, 409)                               # the classify agent refuses intents outside the taxonomy

    def test_comment_merge_and_verbatim(self):
        it, uid = self.gate_item(prefix="Confluence:AEPLAT/880198")
        code, r = self.act(user_id=uid, item_id=it["id"], decision="comment", comment="Check the 3-day threshold with Pharmacy Ops")
        self.assertEqual(code, 200)
        _, notes = self.call("/api/notes?item=" + it["id"])
        self.assertEqual(notes[-1]["text"], "Check the 3-day threshold with Pharmacy Ops")
        code, r = self.act(user_id=uid, item_id=it["id"], decision="comment", comment="call member Mr. Johnson at 555-201-3344")
        self.assertEqual(code, 422)                               # input guard
        code, sim = self.call("/api/similar?unit_id=" + it["subject"])
        self.assertTrue(sim and all(s["unit_id"] != it["subject"] for s in sim))
        code, r = self.act(user_id=uid, item_id=it["id"], decision="merge", target=sim[0]["unit_id"])
        self.assertEqual(code, 200, r)
        _, case = self.call("/api/case/" + it["id"])
        self.assertEqual((case["status"], case["history"][-1]["reason_code"]), ("rejected", "duplicate"))
        code, r = self.act(user_id="U-KR1", item_id="ServiceNow:KB0010103", decision="add_verbatim", text="Read this.", label="Legal")
        self.assertEqual(code, 403)                               # only Legal supplies Legal verbatim
        code, r = self.act(user_id="U-LG1", item_id="ServiceNow:KB0010103", decision="add_verbatim", text="Read this.", lang="en", label="Legal")
        self.assertEqual(code, 200)
        t = next(t for t in self.call("/api/tickets")[1] if t["ticket_id"] == r["ticket_id"])
        self.assertIn('Verbatim (Legal): "Read this."', t["suggested_text"])

    def test_i_dont_know_goes_to_the_advocate(self):
        code, a = self.call("/api/answer", {"question": "Does my plan cover acupuncture?", "channel": "member_chat"})
        self.assertEqual(a["status"], "abstained")
        self.assertIn("I don't know", a["render"])
        self.assertTrue(a["handoff_id"].startswith("H-"))
        items = self.queue("advocate", "U-ADV1")
        item = next(i for i in items if i["id"] == "handoff|" + a["handoff_id"])
        self.assertEqual(item["title"], a["question_scrubbed"])
        code, r = self.act(user_id="U-ADV1", item_id=item["id"], decision="knowledge_gap", comment="asked often")
        self.assertEqual(code, 200)
        self.assertTrue(any(i["id"] == "ticket|" + r["ticket_id"] for i in self.queue("content_owner", "U-CO1")))
        self.assertFalse(any(i["id"] == item["id"] for i in self.queue("advocate", "U-ADV1")))

    def test_knowledge_graph(self):
        code, g = self.call("/api/graph")
        self.assertEqual(code, 200)
        kinds = {n["kind"] for n in g["nodes"]}
        self.assertTrue({"kb", "intent", "document", "unit"} <= kinds, kinds)
        ids = {n["id"] for n in g["nodes"]}
        self.assertTrue(all(e["src"] in ids and e["dst"] in ids for e in g["edges"]), "every edge joins two listed nodes")
        rels = {e["rel"] for e in g["edges"]}
        self.assertTrue({"from_document", "has_intent", "in_kb"} <= rels, rels)
        unit = next(n for n in g["nodes"] if n["kind"] == "unit")
        self.assertIn(unit["status"], ("serving", "scheduled", "in review", "held", "not indexed", "rejected", "retired", "retire approved"))
        self.assertEqual(sum(g["counts"]["nodes"].values()), len(g["nodes"]))

    def test_flow_and_journey(self):
        code, f = self.call("/api/flow")
        self.assertEqual([s["id"] for s in f["stages"]][:2], ["ingest", "phi"])
        self.assertTrue(any(r["cells"]["ingest"]["state"] == "stop" for r in f["rows"]))       # the quarantined files
        self.assertTrue(any(r["cells"]["governance"]["state"] in ("hold", "ok") for r in f["rows"]))
        code, j = self.call("/api/journey?item_key=ServiceNow:KB0010102")
        self.assertEqual(j[0]["producer"], "ingest")
        self.assertIn("units.indexed_staging", [e["event"] for e in j])

    def test_pipeline_job_streams_its_output(self):
        code, r = self.call("/api/admin/job", {"user_id": "U-ADM1", "kind": "pipeline"})
        self.assertEqual(code, 200)
        import time
        for _ in range(240):
            code, j = self.call(f"/api/jobs/{r['job_id']}?since=0")
            if j["done"]:
                break
            time.sleep(0.5)
        self.assertTrue(j["ok"], j)
        self.assertTrue(any(l.startswith("■ 8 governance") for l in j["lines"]))
        code, _ = self.call("/api/admin/job", {"user_id": "U-KR1", "kind": "pipeline"})
        self.assertEqual(code, 403)
        code, steps = self.call("/api/demo/steps")
        self.assertEqual(len(steps), 17)
        self.assertEqual(steps[0]["id"], "scratch")


if __name__ == "__main__":
    unittest.main()
