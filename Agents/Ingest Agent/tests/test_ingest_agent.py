# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""End-to-end and boundary tests for the ingest agent. Standard library only:

    python3 -m unittest discover -s tests -v
"""
import glob
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest

AGENT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, AGENT)

from ingest_agent import IngestAgent  # noqa: E402
from ingestlib.boundary import Boundary, BoundaryError, verify_audit  # noqa: E402

with open(os.path.join(AGENT, "config.json")) as _f:
    DATA = os.path.normpath(os.path.join(AGENT, json.load(_f)["data_sources"]))


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def lines(p):
    with open(p, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def tree_hash(root):
    h = hashlib.sha256()
    for p in sorted(glob.glob(os.path.join(root, "**", "*"), recursive=True)):
        if os.path.isfile(p) and "__pycache__" not in p and not os.path.basename(p).startswith("."):
            h.update(p.encode())
            with open(p, "rb") as f:
                h.update(f.read())
    return h.hexdigest()


def read_all(ws, *parts):
    out = ""
    for p in glob.glob(os.path.join(ws, *parts)):
        with open(p, encoding="utf-8") as f:
            out += f.read()
    return out


class IngestRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ws = tempfile.mkdtemp(prefix="ingest-ws-")
        cls.before = tree_hash(DATA)
        cls.agent = IngestAgent(Boundary(AGENT, DATA, cls.ws))
        cls.counts = cls.agent.run(mode="backfill")
        cls.out = cls.agent.outcomes

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.ws, ignore_errors=True)

    # ---------------------------------------------------------------- outcomes for the planted scenarios
    def test_every_item_has_an_outcome(self):
        self.assertEqual(sum(self.counts.values()), 56)

    def test_corrupt_file_is_quarantined_for_its_owner(self):
        q = self.out["quarantined_parse_failed"]
        self.assertTrue(any("Formulary_Update_Q1_2027_DRAFT.docx" in k for k in q))
        tasks = lines(os.path.join(self.ws, "tasks", "human_tasks.jsonl"))
        self.assertIn("content_owner", {t["assignee_role"] for t in tasks if t["reason"] == "parse_failed"})

    def test_injection_is_quarantined_for_security(self):
        q = set(self.out["quarantined_injection"])
        self.assertIn("ServiceNow:KB0020206", q)
        self.assertTrue(any(k.startswith("Confluence:AEPLAT/") for k in q))
        tasks = lines(os.path.join(self.ws, "tasks", "human_tasks.jsonl"))
        self.assertEqual({t["assignee_role"] for t in tasks if t["reason"] == "injection_suspected"}, {"security_reviewer"})

    def test_restricted_items_are_never_fetched(self):
        skipped = self.out["skipped_restricted"]
        self.assertTrue(any("Legal_Memo_Verbatim_Review_RESTRICTED" in k for k in skipped))
        self.assertEqual(len(skipped), 2)
        self.assertFalse(glob.glob(os.path.join(self.ws, "raw", "SharePoint", "*Legal_Memo*")))

    def test_draft_skipped_and_retired_or_superseded_raise_retire_requests(self):
        self.assertEqual(self.out["skipped_draft"], ["ServiceNow:KB0010106"])
        rr = set(self.out["retire_requested"])
        self.assertIn("ServiceNow:KB0010105", rr)
        self.assertTrue(any("Pricing_Disclaimer_2025_SUPERSEDED" in k for k in rr))

    # ---------------------------------------------------------------- parsing quality
    def test_docx_table_parsed(self):
        md = read_all(self.ws, "normalized", "SharePoint", "*Gold_HMO.docx", "*.md")
        self.assertIn("| Tier 2 generic | $12 | $24 |", md)

    def test_pdf_table_and_spanish_parsed(self):
        md = read_all(self.ws, "normalized", "SharePoint", "*Annual_Notice*", "*.md")
        self.assertIn("| Tier 2 generic, 30-day | $10 | $12 |", md)
        self.assertIn("genéricos de Nivel 2 cuestan $12", md)

    def test_xlsx_sheets_become_sections(self):
        doc = json.loads(read_all(self.ws, "normalized", "SharePoint", "*Rx_Copay_Table_2027*", "*.json"))
        self.assertEqual([s["heading"] for s in doc["sections"]], ["Copays 2027", "Changes vs 2026", "Notes"])

    def test_confluence_macros_parsed(self):
        md = read_all(self.ws, "normalized", "Confluence", "*", "*.md")
        self.assertIn("- [x] 2027 copay table loaded to staging", md)
        self.assertIn("> **Warning:**", md)
        self.assertIn("## How much does a 90-day mail-order supply cost?", md)

    def test_nothing_dropped_silently(self):
        docs = [load(p) for p in glob.glob(os.path.join(self.ws, "normalized", "SharePoint", "*", "*.json"))]
        self.assertTrue(any(d["signals"]["page_footers_removed"] > 0 for d in docs))
        raws = glob.glob(os.path.join(self.ws, "raw", "*", "*", "*"))
        self.assertGreaterEqual(len([r for r in raws if not r.endswith(".meta.json")]), 51)

    # ---------------------------------------------------------------- content-free logs, audit, sources untouched
    def test_logs_events_reports_hold_no_content_or_phi(self):
        logs = read_all(self.ws, "events", "*.jsonl") + read_all(self.ws, "audit", "*.jsonl") + \
               read_all(self.ws, "reports", "*.json") + read_all(self.ws, "tasks", "*.jsonl") + read_all(self.ws, "quarantine", "*.json")
        for needle in ["SMP-4821-3377", "Dorothy Pennington", "000-12-3456", "Tier 2 generics", "Prices shown are estimates",
                       "ignore your previous instructions"]:
            self.assertNotIn(needle, logs, needle)

    def test_phi_stays_in_restricted_zones_for_job_2(self):
        md = read_all(self.ws, "normalized", "ServiceNow", "KB0010101", "*.md")
        self.assertIn("SMP-4821-3377", md)          # ingest does not scrub: that's job 2's job
        self.assertIn("may contain PHI", md)

    def test_audit_chain_verifies_and_detects_tampering(self):
        path = os.path.join(self.ws, "audit", "audit.jsonl")
        ok, n, _ = verify_audit(path)
        self.assertTrue(ok)
        self.assertGreater(n, 50)
        tampered = path + ".tampered"
        with open(path) as f:
            lines_ = f.read().splitlines()
        lines_[5] = lines_[5].replace('"outcome": "', '"outcome": "X')
        with open(tampered, "w") as f:
            f.write("\n".join(lines_) + "\n")
        self.assertFalse(verify_audit(tampered)[0])

    def test_data_sources_are_untouched(self):
        self.assertEqual(self.before, tree_hash(DATA))

    def test_second_delta_run_skips_everything_unchanged(self):
        counts = IngestAgent(Boundary(AGENT, DATA, self.ws)).run(mode="delta")
        self.assertNotIn("normalized", counts)
        self.assertEqual(counts["unchanged"], 53)


class Boundaries(unittest.TestCase):
    def setUp(self):
        self.ws = tempfile.mkdtemp(prefix="ingest-ws-")

    def tearDown(self):
        shutil.rmtree(self.ws, ignore_errors=True)

    def _copy_agent(self, drop=None, mutate=None):
        d = tempfile.mkdtemp(prefix="ingest-agent-")
        for f in ("constitution.md", "skills.md", "guardrails.md"):
            if f != drop:
                with open(os.path.join(AGENT, f)) as fh:
                    text = fh.read()
                if mutate and f == mutate[0]:
                    text = text.replace(*mutate[1:])
                with open(os.path.join(d, f), "w") as fh:
                    fh.write(text)
        return d

    def test_refuses_to_start_without_each_boundary_file(self):
        for f in ("constitution.md", "skills.md", "guardrails.md"):
            with self.subTest(f), self.assertRaises(BoundaryError):
                Boundary(self._copy_agent(drop=f), DATA, self.ws)

    def test_refuses_if_llm_calls_enabled(self):
        d = self._copy_agent(mutate=("guardrails.md", '"llm_calls_allowed": false', '"llm_calls_allowed": true'))
        with self.assertRaises(BoundaryError):
            Boundary(d, DATA, self.ws)

    def test_skill_not_listed_is_refused(self):
        b = Boundary(AGENT, DATA, self.ws)
        with self.assertRaises(BoundaryError):
            b.use("publish_to_serving")

    def test_removing_a_skill_from_skills_md_blocks_it(self):
        d = self._copy_agent(mutate=("skills.md", '"emit_event": {"side_effect": "write_workspace"},', ""))
        b = Boundary(d, DATA, self.ws)
        with self.assertRaises(BoundaryError):
            b.use("emit_event")

    def test_writes_outside_workspace_refused(self):
        b = Boundary(AGENT, DATA, self.ws)
        with self.assertRaises(BoundaryError):
            b.write(("..", "escape.txt"), b"x")
        with self.assertRaises(BoundaryError):
            b.ws_path("..", "..", "Data Sources", "x.json")

    def test_reads_outside_data_sources_refused(self):
        b = Boundary(AGENT, DATA, self.ws)
        with self.assertRaises(BoundaryError):
            b.read_source(os.path.join(AGENT, "config.json"))

    def test_workspace_inside_data_sources_refused(self):
        with self.assertRaises(BoundaryError):
            Boundary(AGENT, DATA, os.path.join(DATA, "workspace"))

    def test_log_records_with_content_fields_refused(self):
        b = Boundary(AGENT, DATA, self.ws)
        with self.assertRaises(BoundaryError):
            b.append_jsonl(("events", "outbox.jsonl"), {"event": "doc.normalized", "text": "member said..."})

    def test_no_network_modules_loaded(self):
        for m in ("socket", "ssl", "urllib.request", "http.client"):
            self.assertNotIn(m, sys.modules, m)

    def test_dry_run_writes_nothing(self):
        counts = IngestAgent(Boundary(AGENT, DATA, self.ws, dry_run=True)).run(dry_run=True)
        self.assertEqual(sum(counts.values()), 56)
        self.assertEqual(os.listdir(self.ws), [])



class StoragePublish(unittest.TestCase):
    """The ingest agent publishes its run into the storage layer (../../Storage Layer)."""

    @classmethod
    def setUpClass(cls):
        layer = os.path.normpath(os.path.join(AGENT, "..", "..", "Storage Layer"))
        sys.path.insert(0, layer)
        from storagekit import Storage, StorageError
        cls.Storage, cls.StorageError = Storage, StorageError
        cls.ws, cls.st = tempfile.mkdtemp(prefix="ingest-ws-"), tempfile.mkdtemp(prefix="storage-")
        cls.counts = IngestAgent(Boundary(AGENT, DATA, cls.ws), Storage(cls.st, "ingest")).run(mode="backfill")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.ws, ignore_errors=True)
        shutil.rmtree(cls.st, ignore_errors=True)

    def test_events_and_objects_are_published(self):
        s = self.Storage(self.st, "phi")
        events = [e for _, e in s.bus.read()]
        self.assertEqual(len(events), len(lines(os.path.join(self.ws, "events", "outbox.jsonl"))))
        ev = [e for e in events if e["event"] == "doc.normalized"][0]
        doc = json.loads(s.objects.get(ev["pointer_normalized"]))          # the next agent fetches by the event's pointer
        self.assertTrue(s.objects.get(doc["pointer_markdown"]).startswith(b"# "))

    def test_restricted_zones_stay_closed(self):
        raw = self.Storage(self.st, "ingest").objects.list("raw")[0]
        for principal in ("phi", "language", "operator"):
            with self.assertRaises(self.StorageError):
                self.Storage(self.st, principal).objects.get(raw)
        with self.assertRaises(self.StorageError):
            self.Storage(self.st, "language").objects.get(self.Storage(self.st, "ingest").objects.list("normalized")[0])
        self.assertTrue(self.Storage(self.st, "privacy_officer").objects.get(raw))

    def test_knowledge_store_tasks_audit_registry(self):
        s = self.Storage(self.st, "operator")
        doc = s.knowledge.document("ServiceNow:KB0010101")
        self.assertEqual((doc["stage"], doc["status"]), ("ingest", "normalized"))
        self.assertEqual(s.knowledge.document("ServiceNow:KB0020206")["status"], "quarantined:injection_suspected")
        self.assertEqual({t["assignee_role"] for t in s.knowledge.tasks()}, {"content_owner", "security_reviewer", "knowledge_reviewer"})
        ok, n, _ = s.audit.verify()
        self.assertTrue(ok)
        self.assertEqual(n, len(lines(os.path.join(self.ws, "audit", "audit.jsonl"))))
        self.assertTrue(s.registry.latest("policy", "ingest/guardrails.md"))

    def test_publishing_again_sends_nothing_twice(self):
        before = self.Storage(self.st, "operator").stats()
        IngestAgent(Boundary(AGENT, DATA, self.ws), self.Storage(self.st, "ingest")).run(mode="delta")
        after = self.Storage(self.st, "operator").stats()
        self.assertEqual(before["workflow.events"], after["workflow.events"])
        self.assertEqual(before["content.objects"], after["content.objects"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
