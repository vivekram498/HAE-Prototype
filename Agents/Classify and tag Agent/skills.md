# Classify and tag agent · Skills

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
| `units.read` | Read a deduplicated document's units — read-only | read storage |
| `classify.lexicon` | Score intents by taxonomy keywords (stand-in for the LLM classifier) | none |
| `classify.knn_intent` | Nearest intent by vector similarity to taxonomy utterances (stand-in for embedding kNN) | none |
| `classify.set_tags` | Attach type, intent, KB, domain, audience and applicability | none |

## Models in the design and what this prototype uses

| Design (page 2, job 5) | Prototype stand-in (standard library) |
|---|---|
| Zero/few-shot LLM with the taxonomy in the prompt | Keyword lexicon from `taxonomy.json` |
| Embedding kNN over taxonomy utterances | Feature-hashing vectors + cosine |
| Custom later: SetFit, then DeBERTa-v3 / ModernBERT | Not used |

## Machine-readable policy

```json
{
  "agent": "classify",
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
    "units.read": {
      "side_effect": "read_storage"
    },
    "classify.lexicon": {
      "side_effect": "none"
    },
    "classify.knn_intent": {
      "side_effect": "none"
    },
    "classify.set_tags": {
      "side_effect": "none"
    }
  }
}
```
