# Storage layer · Access policy

*Who may read or write which zone and store. The storage layer enforces this on every call, separately from each agent's own guardrails, so access is checked twice: once in the agent and once here. In production this is the Kong Gateway plus the MCP servers in front of each store. Locally, it's the `storagekit` client.*

## Rules

- **Zones follow the pipeline.** Each agent writes only its own zone, and reads only the zone of the agent before it.
- **Restricted zones may hold PHI:**
  - **Raw and normalised:** only the ingest agent writes them; only the PHI agent reads `normalized/`; nobody downstream reads either.
  - **Held:** written only by the PHI agent; no agent reads it.
- **Events:** an agent may publish only its own event types, and consume only the events of the agent before it.
- **Shared stores:**
  - **Knowledge store, graph, vector and keyword indexes:** written only by the agents that own that data.
  - **Tasks, audit, logs, memory and registry:** every agent may append; nobody may change history.
  - **Audit log:** append-only. SQLite triggers reject UPDATE and DELETE, and the chain is hash-linked and signed at checkpoints with a local key.
- **Secrets never leave the storage layer.** The signing key is created locally on first use, is readable only by its owner, and is never printed or logged.
- **Serving needs approval.** Vectors are written as staging only. The indexing agent can move a unit to serving only when the event bus holds a `governance.approved` event from the governance principal for that exact unit and version, and its publish date has arrived. The storage layer checks the event itself.
- **The answer engine reads serving vectors only** (it filters on status `serving`), writes the answer log (scrubbed questions, never PHI) and the answer cache, and may open feedback tasks.
- **Operator access** (the `storage.py` command line) can read the PHI-free zones and stores. Reading the restricted zones requires the `privacy_officer` principal.

## Machine-readable policy

```json
{
  "zones": {
    "raw": {"restricted": true, "phi": "may_contain"},
    "normalized": {"restricted": true, "phi": "may_contain"},
    "quarantine": {"restricted": true, "phi": "may_contain"},
    "held": {"restricted": true, "phi": "may_contain"},
    "scrubbed": {"restricted": false, "phi": "free"},
    "language": {"restricted": false, "phi": "free"},
    "units": {"restricted": false, "phi": "free"},
    "tagged": {"restricted": false, "phi": "free"},
    "ready": {"restricted": false, "phi": "free"},
    "manifests": {"restricted": false, "phi": "free"},
    "governance": {"restricted": false, "phi": "free"}
  },
  "principals": {
    "ingest": {"read_zones": [], "write_zones": ["raw", "normalized", "quarantine"],
               "publish": ["doc.normalized", "doc.quarantined", "doc.retire_requested"], "consume_from": [],
               "write_stores": ["knowledge.documents"]},
    "phi": {"read_zones": ["normalized"], "write_zones": ["scrubbed", "held"],
            "publish": ["doc.scrubbed", "doc.held", "doc.quarantined"], "consume_from": ["ingest"],
            "write_stores": ["knowledge.documents"]},
    "language": {"read_zones": ["scrubbed"], "write_zones": ["language"],
                 "publish": ["doc.language_checked", "doc.held", "unit.held"], "consume_from": ["phi"],
                 "write_stores": ["knowledge.documents", "graph"]},
    "dedupe": {"read_zones": ["language"], "write_zones": ["units"],
               "publish": ["units.deduped", "unit.held", "doc.held"], "consume_from": ["language"],
               "write_stores": ["knowledge.units", "graph"]},
    "classify": {"read_zones": ["units"], "write_zones": ["tagged"],
                 "publish": ["units.tagged", "unit.held", "doc.held"], "consume_from": ["dedupe"],
                 "write_stores": ["knowledge.units", "graph"]},
    "readiness": {"read_zones": ["tagged"], "write_zones": ["ready"],
                  "publish": ["units.ready", "doc.held", "unit.held"], "consume_from": ["classify"],
                  "write_stores": ["knowledge.units", "knowledge.documents"]},
    "embed-index": {"read_zones": ["ready"], "write_zones": ["manifests"],
                    "publish": ["units.indexed_staging", "units.promoted", "units.retired", "doc.held", "unit.held"],
                    "consume_from": ["readiness", "governance"],
                    "write_stores": ["knowledge.units", "knowledge.documents", "vectors", "keyword", "cache"]},
    "governance": {"read_zones": ["scrubbed", "language", "units", "tagged", "ready", "manifests"], "write_zones": ["governance"],
                   "publish": ["governance.approved", "governance.changes_requested", "governance.rejected", "governance.retire_approved",
                               "governance.escalated", "doc.held", "unit.held"],
                   "consume_from": ["ingest", "readiness", "embed-index"],
                   "write_stores": ["knowledge.documents", "knowledge.units", "graph"]},
    "answer-engine": {"read_zones": [], "write_zones": [], "publish": [], "consume_from": [],
                      "write_stores": ["answer_log", "cache"]},
    "orchestrator": {"read_zones": [], "write_zones": [], "publish": [],
                     "consume_from": ["ingest", "phi", "language", "dedupe", "classify", "readiness", "embed-index", "governance"], "write_stores": []},
    "operator": {"read_zones": ["scrubbed", "language", "units", "tagged", "ready", "manifests", "governance"], "write_zones": [], "publish": [],
                 "consume_from": ["ingest", "phi", "language", "dedupe", "classify", "readiness", "embed-index", "governance"], "write_stores": []},
    "privacy_officer": {"read_zones": ["raw", "normalized", "quarantine", "held", "scrubbed"], "write_zones": [], "publish": [],
                        "consume_from": ["ingest", "phi"], "write_stores": []}
  },
  "append_for_all_agents": ["tasks", "audit", "logs", "metrics", "memory.own", "registry"],
  "worm_tables": ["audit"],
  "embedding_model": "feature-hash-512-v1",
  "audit_checkpoint_every": 200,
  "retention": {"raw_days": 30, "audit_years": 6, "operational_logs_days": 90}
}
```
