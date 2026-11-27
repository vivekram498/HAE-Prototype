# Remove Duplicates agent · Skills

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
| `language.read` | Read a language-checked document — read-only | read storage |
| `dedupe.hash_lookup` | Exact duplicate check on normalised text | none |
| `dedupe.topic_facts` | Compare facts such as the mail-order multiplier and delivery days with the source of record | none |
| `dedupe.similar_search` | Find the most similar unit (word-pair shingles, Jaccard) | none |
| `dedupe.judge_pair` | Decide near-duplicate vs conflicting numbers | none |
| `dedupe.merge` | Merge an exact duplicate into the surviving unit and log it | write workspace |

## Models in the design and what this prototype uses

| Design (page 2, job 4) | Prototype stand-in (standard library) |
|---|---|
| Exact: normalised SHA-256 hash | Normalised-text checksum |
| Near: MinHash / LSH + embeddings | Word-pair shingles and Jaccard similarity |
| Pair judge: general-purpose LLM | Numbers compared; facts compared against the source of record |

## Machine-readable policy

```json
{
  "agent": "dedupe",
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
    "language.read": {
      "side_effect": "read_storage"
    },
    "dedupe.hash_lookup": {
      "side_effect": "none"
    },
    "dedupe.topic_facts": {
      "side_effect": "none"
    },
    "dedupe.similar_search": {
      "side_effect": "none"
    },
    "dedupe.judge_pair": {
      "side_effect": "none"
    },
    "dedupe.merge": {
      "side_effect": "write_workspace"
    }
  }
}
```
