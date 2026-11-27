# Storage layer

The data stores from the storage layer on page 2 of the production design, built locally on **SQLite and plain files**. **Nothing to install:** standard-library Python 3.9 or later. Data is created on first use under `data/`, and the pipeline regenerates all of it.

Every agent exchanges data **only through this layer**. It publishes its run here, and the next agent reads its input from here. No agent reads another agent's folder.

<!-- contents -->
**Contents**

- [The stores](#the-stores)
- [Who may do what](#who-may-do-what)
- [How an agent uses it](#how-an-agent-uses-it)
- [Operator command line](#operator-command-line)
- [Tests](#tests)

<!-- /contents -->

## The stores

| Design store (page 2) | Here | File |
|---|---|---|
| Raw + normalised zones (object storage, may hold PHI) | Files under `data/objects/raw`, `normalized` and `quarantine`, marked restricted | `content.db` index |
| Scrubbed zone and later zones (PHI-free) | `data/objects/scrubbed`, `language`, `units`, `tagged`, `ready`, `manifests` | `content.db` index |
| Knowledge store (PostgreSQL) | Documents, units (every tag, status and readiness result), **central human task queue** | `knowledge.db` |
| Knowledge graph (Neo4j / Neptune) | Nodes and edges: `translation_of`, `merged_into`, `near_duplicate_of`, `conflicts_with`, `has_intent`, `in_kb`, `must_read`, `from_document` | `retrieval.db` |
| Vector DB (staging + serving) | Vectors with metadata; **only staging may be written** (serving needs `governance.approved`) | `retrieval.db` |
| Keyword index (BM25) | SQLite FTS5 (`bm25()`); falls back to a pure-Python BM25 if this Python's SQLite lacks FTS5 | `retrieval.db` |
| Answer cache | Keyed by unit + version; purged when a document is re-indexed | `retrieval.db` |
| Event bus + dead-letter queue | Ordered events per producer, consumer offsets (lag), dead letters; publishing the same event twice is a no-op | `workflow.db` |
| Workflow state + agent memory | Each agent's state snapshots; an agent can write only its own | `workflow.db` |
| Audit log (immutable) | Append-only (SQLite triggers reject UPDATE and DELETE), hash-chained, with HMAC-signed checkpoints | `logs.db` |
| Operational logs, metrics, answer log | Run reports, per-run counts, and an answer log ready for the answer engine | `logs.db` |
| Model + prompt registry | Every agent's boundary files and reference data, versioned by hash | `platform.db` |
| Secrets + keys | A local audit-signing key, owner-only permissions, never printed or logged | `data/secrets/` |

## Who may do what

[storage_policy.md](storage_policy.md) holds a JSON policy, enforced on every call by `storagekit`. Combined with each agent's own `guardrails.md`, access is checked twice.

| Principal | Reads zone | Writes zone | Consumes events from | Writes stores |
|---|---|---|---|---|
| `ingest` | — | `raw`, `normalized`, `quarantine` | — | documents |
| `phi` | `normalized` | `scrubbed`, `held` | ingest | documents |
| `language` | `scrubbed` | `language` | phi | documents, graph |
| `dedupe` | `language` | `units` | language | units, graph |
| `classify` | `units` | `tagged` | dedupe | units, graph |
| `readiness` | `tagged` | `ready` | classify | units, documents |
| `embed-index` | `ready` | `manifests` | readiness | units, documents, vectors (staging), keyword, cache |
| `operator` (the CLI) | PHI-free zones | — | all | — |
| `privacy_officer` | restricted zones | — | ingest, phi | — |

Every agent may also append to tasks, the audit log, logs and metrics, write its own memory, and register its policies. Nobody can change history.

## How an agent uses it

```python
from storagekit import Storage
s = Storage("../../Storage Layer/data", principal="language")   # created on first use
for seq, event in s.bus.read():                                  # events from the previous agent (phi)
    doc = s.objects.get_json(event["pointer_scrubbed"])          # the document the event points to
```

At the end of a run, each agent calls `storagekit.publish_run(...)`. That puts its new output objects in its zone, its events on the bus, its tasks in the queue, its audit records in the central audit log, its run report and metrics in the logs, and its policies in the registry. It then **projects** its results into the shared stores. Publishing is incremental: nothing is sent twice.

## Operator command line

From this folder:

```bash
python3 storage.py status
```

```bash
python3 storage.py doc "ServiceNow:KB0010101"
```

```bash
python3 storage.py search "how much does a tier 2 generic cost" --audience member
```

```bash
python3 storage.py tasks
```

```bash
python3 storage.py audit
```

- `status` shows every store's counts, zones, consumer offsets and lag, and the audit chain.
- `doc` shows one document's lineage across all seven agents: its events, units, tags, readiness and graph links.
- `search` runs hybrid search over the **staging** index: vectors plus keyword, fused with reciprocal rank fusion.
- `tasks` shows the central human task queue from every agent, by role.
- `audit` verifies the hash chain and the signed checkpoints.
- Also available: `events`, `graph <node>`, `registry`, `metrics`, and `reset --yes`, which deletes `data/`; the pipeline rebuilds it.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

16 tests:
- **Policy:** zones follow the pipeline, event and store rights are enforced, and memory is per agent.
- **Integrity:**
  - a changed object fails its checksum;
  - the audit log rejects UPDATE and DELETE;
  - an audit record edited by bypassing the triggers breaks the chain;
  - only an agent can write its own audit records;
  - the signing key is owner-only.
- **Stores:** documents, units, tasks, graph, vectors (staging only, model must match), keyword search with and without FTS5, cache purge, and that the embedding is identical to the index agent's.
- **Command line:** `status` runs.

---

*Prepared by Vivek Polisetty.*
