# Readiness checks agent · Skills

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
| `tagged.read` | Read a tagged document — read-only | read storage |
| `readiness.extract_dates` | Review, valid-to and effective dates from metadata or the text | none |
| `readiness.diff_sections` | Compare with the last Ready version of the unit | none |
| `readiness.explain_change` | Which numbers changed ($10 → $12), or wording only | none |
| `readiness.run_checks` | The readiness checklist | none |
| `readiness.byte_compare` | Byte-for-byte check of verbatim text | none |

## Models in the design and what this prototype uses

| Design (page 2, job 6) | Prototype stand-in (standard library) |
|---|---|
| Dates: dateparser / Duckling + small LLM | Metadata fields + ISO dates found in the text |
| Drift: section hashes + embeddings | Section hashes |
| Change explainer, completeness rubric: LLM | Number diff + structural rules |
| Verbatim: byte compare (no model, by design) | Byte compare |

## Machine-readable policy

```json
{
  "agent": "readiness",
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
    "tagged.read": {
      "side_effect": "read_storage"
    },
    "readiness.extract_dates": {
      "side_effect": "none"
    },
    "readiness.diff_sections": {
      "side_effect": "none"
    },
    "readiness.explain_change": {
      "side_effect": "none"
    },
    "readiness.run_checks": {
      "side_effect": "none"
    },
    "readiness.byte_compare": {
      "side_effect": "none"
    }
  }
}
```
