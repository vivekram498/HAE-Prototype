# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Storage layer tests (standard library only):  python3 -m unittest discover -s tests -v"""
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from storagekit import MODEL_ID, Storage, StorageError, embed  # noqa: E402
from storagekit.core import Keyword  # noqa: E402


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="storage-")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def S(self, who):
        return Storage(self.d, who)

    # ------------------------------------------------------------------ policy
    def test_unknown_principal_refused(self):
        with self.assertRaises(StorageError):
            self.S("someone")

    def test_zones_follow_the_pipeline(self):
        self.S("ingest").objects.put("normalized/a.json", b"{}")
        self.assertEqual(self.S("phi").objects.get("normalized/a.json"), b"{}")
        for who in ("language", "dedupe", "operator"):
            with self.assertRaises(StorageError):
                self.S(who).objects.get("normalized/a.json")
        with self.assertRaises(StorageError):
            self.S("phi").objects.put("normalized/b.json", b"{}")
        with self.assertRaises(StorageError):
            self.S("language").objects.put("scrubbed/x.json", b"{}")

    def test_events_publish_and_consume_rules(self):
        self.S("ingest").bus.publish({"event": "doc.normalized", "item_key": "K"})
        with self.assertRaises(StorageError):
            self.S("ingest").bus.publish({"event": "doc.scrubbed", "item_key": "K"})          # not ingest's event type
        self.assertEqual(len(self.S("phi").bus.read()), 1)
        self.assertEqual(self.S("language").bus.read(), [])                                 # language consumes from phi only
        with self.assertRaises(StorageError):
            self.S("language").bus.read(["ingest"])

    def test_publish_is_idempotent_and_offsets_track_lag(self):
        ev = {"event": "doc.normalized", "item_key": "K", "run_id": "r1"}
        self.S("ingest").bus.publish(ev)
        self.S("ingest").bus.publish(ev)
        self.assertEqual(len(self.S("phi").bus.read()), 1)
        self.S("ingest").bus.publish({"event": "doc.normalized", "item_key": "K2"})
        self.S("phi").bus.commit("ingest", 1)
        self.assertEqual(self.S("operator").bus.lag()["phi"]["lag"], 1)

    def test_store_write_rights(self):
        with self.assertRaises(StorageError):
            self.S("language").knowledge.upsert_unit("U#s1", lang="en")
        with self.assertRaises(StorageError):
            self.S("dedupe").vectors.upsert("c", [0.0] * 4, MODEL_ID)
        with self.assertRaises(StorageError):
            self.S("operator").knowledge.upsert_document("K", title="x")
        with self.assertRaises(StorageError):
            self.S("phi").memory.put("k", 1, agent="ingest")                             # memory is per agent

    # ------------------------------------------------------------------ integrity
    def test_object_tampering_is_detected(self):
        self.S("ingest").objects.put("raw/a.bin", b"original")
        with open(os.path.join(self.d, "objects", "raw", "a.bin"), "wb") as f:
            f.write(b"tampered")
        with self.assertRaises(StorageError):
            self.S("privacy_officer").objects.get("raw/a.bin")

    def test_audit_is_append_only_chained_and_signed(self):
        s = self.S("ingest")
        for i in range(5):
            s.audit.append("ingest-agent", "x", {"i": i})
        s.audit.checkpoint()
        self.assertEqual(s.audit.verify(), (True, 5, None))
        with self.assertRaises(sqlite3.DatabaseError):
            s.db["logs.db"].x("UPDATE audit SET action='y' WHERE seq=2")
        with self.assertRaises(sqlite3.DatabaseError):
            s.db["logs.db"].x("DELETE FROM audit")
        raw = sqlite3.connect(os.path.join(self.d, "logs.db"))                           # someone bypasses the triggers...
        raw.execute("DROP TRIGGER audit_no_update")
        raw.execute("UPDATE audit SET record='{\"i\": 99}' WHERE seq=3")
        raw.commit()
        raw.close()
        self.assertFalse(self.S("operator").audit.verify()[0])                           # ...and the chain shows it

    def test_audit_actor_must_be_the_principal(self):
        with self.assertRaises(StorageError):
            self.S("phi").audit.append("ingest-agent", "forge", {})

    def test_signing_key_is_private(self):
        self.S("ingest").audit.append("ingest-agent", "x", {})
        self.S("ingest").audit.checkpoint()
        key = os.path.join(self.d, "secrets", "audit_signing.key")
        self.assertTrue(os.path.isfile(key))
        if os.name == "posix":     # Windows has no Unix permission bits; the key stays in the user's own folder there
            self.assertEqual(oct(os.stat(key).st_mode & 0o777), "0o600")

    # ------------------------------------------------------------------ stores
    def test_knowledge_documents_units_tasks(self):
        self.S("ingest").knowledge.upsert_document("K", title="T", status="normalized")
        self.S("dedupe").knowledge.upsert_unit("K#s1", item_key="K", lang="en", dedupe_status="unique")
        self.S("classify").knowledge.upsert_unit("K#s1", intent="RX.COST.TIER", plans=["GOLD-HMO"])
        u = self.S("operator").knowledge.units("K")[0]
        self.assertEqual((u["dedupe_status"], u["intent"], json.loads(u["plans"])), ("unique", "RX.COST.TIER", ["GOLD-HMO"]))
        self.S("phi").knowledge.open_task({"task_id": "T-1", "item_key": "K", "reason": "phi_low_confidence", "assignee_role": "privacy_reviewer"}, "phi")
        self.assertEqual(self.S("operator").knowledge.tasks("privacy_reviewer")[0]["task_id"], "T-1")

    def test_graph(self):
        g = self.S("classify").graph
        g.edge("K#s1", "has_intent", "intent:RX.COST.TIER")
        g.edge("intent:RX.COST.TIER", "must_read", "disclaimer:Pricing disclaimer")
        self.assertEqual(self.S("operator").graph.neighbors("intent:RX.COST.TIER", direction="in")[0]["node"], "K#s1")
        with self.assertRaises(StorageError):
            self.S("readiness").graph.edge("a", "b", "c")

    def test_vectors_keyword_and_hybrid_search(self):
        s = self.S("embed-index")
        for cid, text in [("A#s1~c1", "Tier 2 generic drugs cost $12 for a 30-day supply"), ("B#s1~c1", "Dental cleanings twice a year")]:
            s.vectors.upsert(cid, embed(text), MODEL_ID, "staging", item_key=cid.split("#")[0], unit_id=cid.split("~")[0], audience="member")
            s.keyword.upsert(cid, text)
        self.assertEqual(s.vectors.search(embed("generic drug cost"), 1, model=MODEL_ID)[0][1], "A#s1~c1")
        self.assertEqual(s.keyword.search("dental cleanings")[0][1], "B#s1~c1")
        with self.assertRaises(StorageError):
            s.vectors.search(embed("x"), 1, model="another-model")
        with self.assertRaises(StorageError):
            s.vectors.upsert("C~c1", embed("x"), MODEL_ID, "serving")      # serving needs governance approval

    def test_keyword_fallback_without_fts5(self):
        s = self.S("embed-index")
        s.keyword.upsert("A~c1", "mail order delivery takes five to seven days")
        s.fts = False
        self.assertEqual(Keyword(s).search("mail order")[0][1], "A~c1")

    def test_cache_purge(self):
        s = self.S("embed-index")
        s.cache.put("q1", "K#s1", "v1", {"answer": "x"})
        self.assertEqual(s.cache.purge_item("K"), 1)
        self.assertIsNone(s.cache.get("q1"))

    def test_embedding_matches_the_index_agent(self):
        agent = os.path.join(HERE, "..", "Agents", "Embed and index agent")
        sys.path.insert(0, agent)
        from agentkit.text import embed as agent_embed
        self.assertEqual(agent_embed("How much does a Tier 2 generic cost?"), embed("How much does a Tier 2 generic cost?"))

    def test_cli_status_runs(self):
        import io
        import contextlib
        import storage as cli
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(cli.main(["status", "--data", self.d]), 0)
        self.assertIn("Audit chain", buf.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)
