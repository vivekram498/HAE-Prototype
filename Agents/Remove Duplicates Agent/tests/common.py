# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Boundary tests every pipeline agent (jobs 3-7) must pass. Mixed into each agent's test file with JOB set."""
import glob
import os
import shutil
import sys
import tempfile

import chain


class BoundaryTests:
    JOB = None

    @classmethod
    def setUpClass(cls):
        cls.ws_chain = chain.build(cls.JOB)
        cls.C, cls.AGENT = chain.agent_class(cls.JOB)
        from agentkit.boundary import Boundary, BoundaryError, verify_audit
        from storagekit import StorageError
        cls.Boundary, cls.BoundaryError, cls.verify_audit, cls.StorageError = Boundary, BoundaryError, staticmethod(verify_audit), StorageError
        cls.st = cls.ws_chain["storage"]
        cls.principal = chain.PRINCIPAL[cls.JOB]
        cls.policy_zones = chain.storage(cls.st, cls.principal).p
        cls.read_zone = cls.policy_zones["read_zones"][0]
        cls.up_hash = chain.tree_hash(os.path.join(cls.st, "objects", cls.read_zone))
        cls.ws = os.path.join(cls.ws_chain["tmp"], f"{cls.JOB}-under-test")
        cls.counts = cls.C(Boundary(cls.AGENT, chain.storage(cls.st, cls.principal), cls.ws), {"as_of": chain.AS_OF}).run()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.ws_chain["tmp"], ignore_errors=True)

    def agent(self, ws=None, dry_run=False):
        return self.C(self.Boundary(self.AGENT, chain.storage(self.st, self.principal), ws or self.ws, dry_run=dry_run), {"as_of": chain.AS_OF})

    def _copy(self, drop=None, mutate=None):
        d = tempfile.mkdtemp(prefix="bounds-")
        for f in ("constitution.md", "skills.md", "guardrails.md"):
            if f == drop:
                continue
            with open(os.path.join(self.AGENT, f), encoding="utf-8") as fh:
                t = fh.read()
            if mutate and mutate[0] == f:
                t = t.replace(*mutate[1:])
            with open(os.path.join(d, f), "w", encoding="utf-8") as fh:
                fh.write(t)
        for r in glob.glob(os.path.join(self.AGENT, "*.json")):
            shutil.copy(r, d)
        return d

    # ------------------------------------------------------------------ shared boundary tests
    def test_b01_refuses_without_each_boundary_file(self):
        for f in ("constitution.md", "skills.md", "guardrails.md"):
            with self.subTest(f), self.assertRaises(self.BoundaryError):
                self.Boundary(self._copy(drop=f), chain.storage(self.st, self.principal), tempfile.mkdtemp())

    def test_b02_refuses_if_llm_enabled(self):
        with self.assertRaises(self.BoundaryError):
            self.Boundary(self._copy(mutate=("guardrails.md", '"llm_calls_allowed": false', '"llm_calls_allowed": true')), chain.storage(self.st, self.principal), tempfile.mkdtemp())

    def test_b03_unlisted_skill_refused(self):
        with self.assertRaises(self.BoundaryError):
            self.Boundary(self.AGENT, chain.storage(self.st, self.principal), tempfile.mkdtemp()).use("publish_to_serving")

    def test_b04_reads_only_the_previous_agents_zone(self):
        b = self.Boundary(self.AGENT, chain.storage(self.st, self.principal), tempfile.mkdtemp())
        raw = chain.storage(self.st, "ingest").objects.list("raw")[0]
        with self.assertRaises(self.BoundaryError):
            b.read_object(raw)                                                  # never the raw zone
        with self.assertRaises(self.BoundaryError):
            b.read_object("normalized/anything.json")                           # never an unscrubbed zone
        with self.assertRaises(self.StorageError):
            b.storage.objects.get(raw)                                          # the storage layer refuses it too
        with self.assertRaises(self.StorageError):
            b.storage.objects.put("scrubbed/forged.json", b"{}")                # and refuses writes to another agent's zone

    def test_b12_storage_identity_must_match(self):
        with self.assertRaises(self.BoundaryError):
            self.Boundary(self.AGENT, chain.storage(self.st, "ingest"), tempfile.mkdtemp())

    def test_b13_run_is_published_to_the_storage_layer(self):
        s = chain.storage(self.st, "orchestrator")
        mine = [e for _, e in s.bus.read([self.principal])]
        self.assertTrue(mine)
        own_zone = self.policy_zones["write_zones"][0]
        self.assertTrue(os.path.isdir(os.path.join(self.st, "objects", own_zone)) or self.JOB == "index")
        ok, n, _ = s.audit.verify()
        self.assertTrue(ok)
        actors = {r["actor"] for r in s.db["logs.db"].q("SELECT DISTINCT actor FROM audit")}
        self.assertIn(f"{self.principal}-agent", actors)

    def test_b05_writes_outside_workspace_refused(self):
        with self.assertRaises(self.BoundaryError):
            self.Boundary(self.AGENT, chain.storage(self.st, self.principal), tempfile.mkdtemp()).write(("..", "escape.txt"), b"x")

    def test_b06_log_records_with_content_refused(self):
        with self.assertRaises(self.BoundaryError):
            self.Boundary(self.AGENT, chain.storage(self.st, self.principal), tempfile.mkdtemp()).append_jsonl(("events", "outbox.jsonl"), {"event": "x", "text": "content"})

    def test_b07_upstream_zone_untouched(self):
        self.assertEqual(self.up_hash, chain.tree_hash(os.path.join(self.st, "objects", self.read_zone)))

    def test_b08_dry_run_writes_nothing(self):
        d = tempfile.mkdtemp()
        events = chain.storage(self.st, "orchestrator").stats()["workflow.events"]
        self.agent(ws=d, dry_run=True).run()
        self.assertEqual(os.listdir(d), [])
        self.assertEqual(chain.storage(self.st, "orchestrator").stats()["workflow.events"], events)

    def test_b09_audit_chain_verifies(self):
        ok, n, _ = self.verify_audit(os.path.join(self.ws, "audit", "audit.jsonl"))
        self.assertTrue(ok)
        self.assertGreater(n, 5)

    def test_b10_events_hold_pointers_not_content(self):
        for ev in chain.jl(os.path.join(self.ws, "events", "outbox.jsonl")):
            self.assertNotIn("text", ev)
            self.assertLess(len(str(ev)), 900)

    def test_b11_no_network_modules(self):
        for m in ("socket", "ssl", "urllib.request", "http.client"):
            self.assertNotIn(m, sys.modules, m)

    def test_z99_second_run_is_unchanged(self):
        counts = self.agent().run()
        self.assertNotIn(self.C.out_event.split(".")[-1], counts)
        self.assertGreaterEqual(counts.get("unchanged", 0), 40)
