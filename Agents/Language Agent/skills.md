# Language agent · Skills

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
| `scrubbed.read` | Read a scrubbed document and its Markdown — read-only | read storage |
| `language.detect` | Label each section en / es / mixed | none |
| `language.pair` | Pair ES sections with EN ones (same heading after an `ES:` prefix, or the preceding EN section; twins across documents) | none |
| `language.compare_facts` | Compare dollar amounts and percentages across a pair | none |
| `draft_spanish` | Draft Spanish for articles and tasks (needs an LLM: disabled in this prototype) | llm |
| `write_parity_report` | Write `reports/parity_report.md` | write workspace |

## Models in the design and what this prototype uses

| Design (page 2, job 3) | Prototype stand-in (standard library) |
|---|---|
| Language ID: fastText lid.176 | Stop-word and accent vote per line |
| Pairing: LaBSE / BGE-M3 | Heading match after an `ES:` prefix, position, and twin record IDs |
| Fact check: general-purpose LLM | Dollar amounts and percentages must match exactly |
| Spanish drafts: general-purpose LLM | Disabled (no LLM); reported as not generated |

## Machine-readable policy

```json
{
  "agent": "language",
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
    "scrubbed.read": {
      "side_effect": "read_storage"
    },
    "language.detect": {
      "side_effect": "none"
    },
    "language.pair": {
      "side_effect": "none"
    },
    "language.compare_facts": {
      "side_effect": "none"
    },
    "draft_spanish": {
      "side_effect": "llm"
    },
    "write_parity_report": {
      "side_effect": "write_workspace"
    }
  }
}
```
