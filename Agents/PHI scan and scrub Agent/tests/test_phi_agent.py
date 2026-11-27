# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""End-to-end and boundary tests for the PHI scan & scrub agent. Standard library only:

    python3 -m unittest discover -s tests -v

Each run first runs the real ingest agent into a temporary workspace, so the ingest -> PHI hand-off is tested end to end.
"""
import glob
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

AGENT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INGEST = os.path.join(os.path.dirname(AGENT), "Ingest Agent")
DATA = os.path.normpath(os.path.join(AGENT, "..", "..", "Data Sources"))
STORAGE_LAYER = os.path.normpath(os.path.join(AGENT, "..", "..", "Storage Layer"))
sys.path.insert(0, AGENT)
sys.path.insert(0, STORAGE_LAYER)

from phi_agent import PhiAgent  # noqa: E402
from philib.boundary import Boundary, BoundaryError, verify_audit  # noqa: E402
from philib.detectors import detect  # noqa: E402
from storagekit import Storage, StorageError  # noqa: E402

PLANTED_PHI = ["SMP-4821-3377", "Dorothy Pennington", "(555) 010-4477", "04/12/1958", "000-12-3456", "Luis Ortega", "SMP-7710-0042",
               "555-010-2290", "Samuel Whitaker", "SMP-5512-0934", "09/30/1949", "555-010-7781", "Alvarez", "Tucson"]
LOW_KEY_TITLE = "FAQ-202"


def run_ingest(ws, st):
    """Run the real ingest agent, publishing into the storage layer at `st`."""
    sys.path.insert(0, INGEST)
    try:
        import ingest_agent
        from ingestlib.boundary import Boundary as IB
        ingest_agent.IngestAgent(IB(INGEST, DATA, ws), Storage(st, "ingest")).run(mode="backfill")
    finally:
        sys.path.remove(INGEST)


def tree_hash(root):
    h = hashlib.sha256()
    for p in sorted(glob.glob(os.path.join(root, "**", "*"), recursive=True)):
        if os.path.isfile(p):
            h.update(p.encode())
            with open(p, "rb") as f:
                h.update(f.read())
    return h.hexdigest()


def all_text(root):
    out = []
    for p in glob.glob(os.path.join(root, "**", "*"), recursive=True):
        if os.path.isfile(p):
            with open(p, encoding="utf-8", errors="replace") as f:
                out.append(f.read())
    return "\n".join(out)


def jl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


class PhiRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.up = tempfile.mkdtemp(prefix="ingest-ws-")
        cls.st = tempfile.mkdtemp(prefix="storage-")
        cls.ws = tempfile.mkdtemp(prefix="phi-ws-")
        run_ingest(cls.up, cls.st)
        cls.up_hash = tree_hash(os.path.join(cls.st, "objects", "normalized"))
        cls.counts = PhiAgent(Boundary(AGENT, Storage(cls.st, "phi"), cls.ws)).run()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.up, ignore_errors=True)
        shutil.rmtree(cls.ws, ignore_errors=True)
        shutil.rmtree(cls.st, ignore_errors=True)

    def _held_key(self):
        with open(os.path.join(self.ws, "knowledge_store", "items.json"), encoding="utf-8") as f:
            store = json.load(f)
        return [k for k, v in store.items() if v["status"] == "held"]

    def test_1_every_normalized_document_is_scrubbed_or_held(self):
        self.assertEqual(self.counts["scrubbed"], 47)
        self.assertEqual(self.counts["held_low_confidence"], 1)
        self.assertEqual(self.counts["ignored_doc.quarantined"], 3)
        self.assertEqual(self.counts["ignored_doc.retire_requested"], 2)

    def test_2_held_document_goes_to_the_privacy_reviewer_without_output(self):
        held = self._held_key()
        self.assertEqual(len(held), 1)
        tasks = jl(os.path.join(self.ws, "tasks", "human_tasks.jsonl"))
        self.assertEqual({t["assignee_role"] for t in tasks}, {"privacy_reviewer"})
        safe = held[0].replace(":", "__").replace("/", "__")
        self.assertFalse(os.path.exists(os.path.join(self.ws, "scrubbed", "Confluence", safe.split("__", 1)[1])))

    def test_3_no_planted_phi_anywhere_in_the_workspace(self):
        text = all_text(self.ws)
        for v in PLANTED_PHI:
            self.assertNotIn(v, text, v)

    def test_4_masks_are_typed_and_in_place(self):
        md = all_text(os.path.join(self.ws, "scrubbed", "ServiceNow", "KB0010101"))
        self.assertIn("member [NAME], Member ID [MEMBER_ID], DOB [DOB], callback [PHONE]", md)
        self.assertIn("| Tier 2 generics | $10 |", md)        # tables and prices untouched
        self.assertIn("zone: scrubbed (PHI-free)", md)

    def test_5_no_over_masking(self):
        text = all_text(os.path.join(self.ws, "scrubbed"))
        for keep in ["{{MemberName}}", "{{MemberID}}", "[first name]", "call 911", "988", "TTY 711", "ext. 5100",
                     "Member Services", "Approved by Legal 2026-11-05", "$12", "Owner: Pharmacy Operations"]:
            self.assertIn(keep, text, keep)

    def test_6_events_reports_tasks_and_audit_hold_counts_not_values(self):
        logs = all_text(os.path.join(self.ws, "events")) + all_text(os.path.join(self.ws, "audit")) + \
               all_text(os.path.join(self.ws, "reports")) + all_text(os.path.join(self.ws, "tasks")) + all_text(os.path.join(self.ws, "held"))
        for v in PLANTED_PHI + ["Tier 2 generics", "Prices shown are estimates"]:
            self.assertNotIn(v, logs, v)
        ev = [e for e in jl(os.path.join(self.ws, "events", "outbox.jsonl")) if e["item_key"] == "ServiceNow:KB0010101"][0]
        self.assertEqual(ev["phi_counts"], {"DATE": 1, "DOB": 1, "MEMBER_ID": 1, "NAME": 1, "PHONE": 1})

    def test_7_normalized_zone_is_untouched_and_scrubbed_zone_published(self):
        self.assertEqual(self.up_hash, tree_hash(os.path.join(self.st, "objects", "normalized")))
        s = Storage(self.st, "language")                       # the next agent can read the scrubbed zone...
        key = [e for _, e in s.bus.read() if e["event"] == "doc.scrubbed"][0]["pointer_scrubbed"]
        self.assertEqual(json.loads(s.objects.get(key))["zone"], "scrubbed (PHI-free)")
        with self.assertRaises(StorageError):                  # ...but never the normalised zone
            s.objects.get(json.loads(s.objects.get(key))["pointer_normalized_upstream"])
        text = all_text(os.path.join(self.st, "objects", "scrubbed"))
        for v in PLANTED_PHI:
            self.assertNotIn(v, text, v)

    def test_8_review_shows_values_on_screen_only_then_decision_releases(self):
        key = self._held_key()[0]
        agent = PhiAgent(Boundary(AGENT, Storage(self.st, "phi"), self.ws))
        buf = io.StringIO()
        agent.review(out=buf)
        self.assertIn("Alvarez", buf.getvalue())                      # reviewer sees the value...
        self.assertNotIn("Alvarez", all_text(self.ws))                 # ...but it is never written
        with self.assertRaises(BoundaryError):
            agent.resolve(key, "mask", "Jane Doe")                     # reviewer must be an ID, not a name
        agent.resolve(key, "mask", "PRIV-07")
        counts = PhiAgent(Boundary(AGENT, Storage(self.st, "phi"), self.ws)).run()
        self.assertEqual(counts["scrubbed"], 1)
        self.assertEqual(counts["unchanged"], 47)
        md = all_text(os.path.join(self.ws, "scrubbed", "Confluence"))
        self.assertIn("Mrs. [NAME] in [LOCATION]", md)
        decisions = [a for a in jl(os.path.join(self.ws, "audit", "audit.jsonl")) if a["action"] == "review_decision"]
        self.assertEqual(decisions[0]["reviewer_id"], "PRIV-07")
        again = PhiAgent(Boundary(AGENT, Storage(self.st, "phi"), self.ws)).run()
        self.assertEqual(again.get("unchanged"), 48)

    def test_9_audit_chain_verifies(self):
        ok, n, _ = verify_audit(os.path.join(self.ws, "audit", "audit.jsonl"))
        self.assertTrue(ok)
        self.assertGreater(n, 40)


class Detectors(unittest.TestCase):
    T = 0.85

    def test_strong_identifiers_are_high_confidence(self):
        hi, lo = detect("Member Samuel Whitaker, Member ID SMP-5512-0934, SSN 000-12-3456, DOB 09/30/1949, called.", self.T)
        self.assertEqual({f.type for f in hi}, {"NAME", "MEMBER_ID", "SSN", "DOB"})
        self.assertEqual(lo, [])

    def test_ambiguous_name_and_place_are_low_confidence(self):
        hi, lo = detect("Mrs. Alvarez in Tucson asked twice.", self.T)
        self.assertEqual(hi, [])
        self.assertEqual({f.type for f in lo}, {"NAME", "LOCATION"})

    def test_dates_without_a_person_are_not_phi(self):
        self.assertEqual(detect("Effective 2027-01-01. Approved 11/05/2026.", self.T), ([], []))

    def test_placeholders_and_public_numbers_are_not_phi(self):
        self.assertEqual(detect("Dear {{MemberName}}, ID {{MemberID}}. Call 911 or 988, TTY 711, ext. 5100. Member Services.", self.T), ([], []))


class Boundaries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.up = tempfile.mkdtemp(prefix="ingest-ws-")
        cls.st = tempfile.mkdtemp(prefix="storage-")
        run_ingest(cls.up, cls.st)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.up, ignore_errors=True)
        shutil.rmtree(cls.st, ignore_errors=True)

    def S(self):
        return Storage(self.st, "phi")

    def setUp(self):
        self.ws = tempfile.mkdtemp(prefix="phi-ws-")

    def tearDown(self):
        shutil.rmtree(self.ws, ignore_errors=True)

    def _copy(self, drop=None, mutate=None):
        d = tempfile.mkdtemp(prefix="phi-agent-")
        for f in ("constitution.md", "skills.md", "guardrails.md"):
            if f == drop:
                continue
            with open(os.path.join(AGENT, f)) as fh:
                t = fh.read()
            if mutate and mutate[0] == f:
                t = t.replace(*mutate[1:])
            with open(os.path.join(d, f), "w") as fh:
                fh.write(t)
        return d

    def test_refuses_without_each_boundary_file(self):
        for f in ("constitution.md", "skills.md", "guardrails.md"):
            with self.subTest(f), self.assertRaises(BoundaryError):
                Boundary(self._copy(drop=f), self.S(), self.ws)

    def test_refuses_if_llm_enabled_or_threshold_invalid(self):
        with self.assertRaises(BoundaryError):
            Boundary(self._copy(mutate=("guardrails.md", '"llm_calls_allowed": false', '"llm_calls_allowed": true')), self.S(), self.ws)
        with self.assertRaises(BoundaryError):
            Boundary(self._copy(mutate=("guardrails.md", '"confidence_threshold": 0.85', '"confidence_threshold": 0.1')), self.S(), self.ws)

    def test_refuses_without_storage_or_with_the_wrong_identity(self):
        with self.assertRaises(BoundaryError):
            Boundary(AGENT, None, self.ws)
        with self.assertRaises(BoundaryError):
            Boundary(AGENT, Storage(self.st, "ingest"), self.ws)

    def test_reads_only_the_normalized_zone(self):
        b = Boundary(AGENT, self.S(), self.ws)
        raw = Storage(self.st, "ingest").objects.list("raw")[0]
        with self.assertRaises(BoundaryError):
            b.read_object(raw)                                       # raw zone is off limits (guardrails)
        with self.assertRaises(StorageError):
            b.storage.objects.get(raw)                               # and the storage layer refuses it too
        with self.assertRaises(StorageError):
            b.storage.objects.put("normalized/forged.json", b"{}")   # PHI agent can't write the ingest zone

    def test_writes_outside_workspace_refused(self):
        b = Boundary(AGENT, self.S(), self.ws)
        with self.assertRaises(BoundaryError):
            b.write(("..", "x.txt"), b"x")

    def test_value_fields_in_logs_refused(self):
        b = Boundary(AGENT, self.S(), self.ws)
        with self.assertRaises(BoundaryError):
            b.append_jsonl(("events", "outbox.jsonl"), {"event": "doc.scrubbed", "value": "SMP-4821-3377"})

    def test_unlisted_skill_refused(self):
        with self.assertRaises(BoundaryError):
            Boundary(AGENT, self.S(), self.ws).use("publish")

    def test_dry_run_writes_nothing(self):
        counts = PhiAgent(Boundary(AGENT, self.S(), self.ws, dry_run=True)).run(dry_run=True)
        self.assertEqual(counts["scrubbed"] + counts["held_low_confidence"], 48)
        self.assertEqual(os.listdir(self.ws), [])

    def test_no_network_modules_loaded(self):
        for m in ("socket", "ssl", "urllib.request", "http.client"):
            self.assertNotIn(m, sys.modules, m)


if __name__ == "__main__":
    unittest.main(verbosity=2)
