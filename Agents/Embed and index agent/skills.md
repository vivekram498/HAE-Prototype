# Embed and index agent · Skills

*The only tools this agent may use. Anything else is refused at run time and the refusal is audited. A skill whose side effect is `llm` is refused while LLM calls are disabled.*

| Skill | What it does | Side effect |
|---|---|---|
| `events.read_upstream` | Read the previous agent's events from the storage layer's event bus | read storage |
| `storage.publish` | Publish this run into the storage layer: output objects, events, tasks, audit records, run report, and results in the shared stores | write storage |
| `save_output` | Write this agent's result for each document to its own zone | write workspace |
| `update_store` | Record what was processed at which version, so re-runs skip unchanged work | write workspace |
| `emit_event` | Append an event for the next agent: IDs, counts and a pointer only | write workspace |
| `hold` | Hold a unit or document for a person | write workspace |
| `open_human_task` | Create a task for the role named in constitution.md | write workspace |
| `review.show` | Show held items to the reviewer | none |
| `review.record_decision` | Record the reviewer's decision (by ID) for the next run to apply | write workspace |
| `write_run_report` | Write counts and IDs for the run | write workspace |
| `ready.read` | Read a readiness-checked document — read-only | read storage |
| `index.chunk` | Chunk a unit at paragraph boundaries; tables and verbatim kept whole | none |
| `index.add_questions` | Add likely questions (taxonomy utterances; stand-in for LLM-written questions) | none |
| `index.embed` | Feature-hashing vector (stand-in for a multilingual embedding model) | none |
| `index.upsert_staging` | Write the staging index | write workspace |
| `index.run_golden_set` | Recall@k of the golden questions on hybrid search | none |
| `index.search_staging` | Hybrid search: BM25 + vectors, fused with reciprocal rank fusion | none |
| `index.promote` | Promote staging to serving (and retire), only on governance.approved / governance.retire_approved; the storage layer re-checks the event | write storage |

## Models in the design and what this prototype uses

| Design (page 2, job 7) | Prototype stand-in (standard library) |
|---|---|
| Embeddings: BGE-M3 / multilingual-e5 / Cohere / Titan | Feature-hashing vectors (512 dims) |
| Re-ranker: Cohere Rerank / bge-reranker | Reciprocal rank fusion of BM25 and vectors |
| Vector DB: pgvector / OpenSearch / Azure AI Search | `index/staging/chunks.json` |
| Question generation: small LLM | Taxonomy utterances |

## Machine-readable policy

```json
{
  "agent": "embed-index",
  "skills": {
    "events.read_upstream": {
      "side_effect": "read_storage"
    },
    "storage.publish": {
      "side_effect": "write_storage"
    },
    "save_output": {
      "side_effect": "write_workspace"
    },
    "update_store": {
      "side_effect": "write_workspace"
    },
    "emit_event": {
      "side_effect": "write_workspace"
    },
    "hold": {
      "side_effect": "write_workspace"
    },
    "open_human_task": {
      "side_effect": "write_workspace"
    },
    "review.show": {
      "side_effect": "none"
    },
    "review.record_decision": {
      "side_effect": "write_workspace"
    },
    "write_run_report": {
      "side_effect": "write_workspace"
    },
    "ready.read": {
      "side_effect": "read_storage"
    },
    "index.chunk": {
      "side_effect": "none"
    },
    "index.add_questions": {
      "side_effect": "none"
    },
    "index.embed": {
      "side_effect": "none"
    },
    "index.upsert_staging": {
      "side_effect": "write_workspace"
    },
    "index.run_golden_set": {
      "side_effect": "none"
    },
    "index.search_staging": {
      "side_effect": "none"
    },
    "index.promote": {
      "side_effect": "write_storage"
    }
  }
}
```
