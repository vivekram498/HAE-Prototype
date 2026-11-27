# Governance agent · Skills

*The only tools the governance agent may use. Anything else is refused and audited.*

| Skill | What it does | Side effect |
|---|---|---|
| `events.read_upstream` | Read events from the storage layer's bus (indexing, readiness and ingest agents) | Reads storage layer |
| `ready.read` | Read a Ready document (unit text, readiness evidence) from the `ready` zone | Reads storage layer |
| `knowledge.read` | Read unit tags, readiness and approval status from the knowledge store | Reads storage layer |
| `graph.where_used` | Find other units with the same intent, must-read disclaimers, merges and conflicts | Reads storage layer |
| `index.retrieval_preview` | Check which likely questions retrieve the unit in staging (keyword search) | Reads storage layer |
| `case.assemble` | Build the review package and the labelled template summary | None |
| `case.route` | Decide gates, assignees, priority and due date | None |
| `decision.validate` | Check role, gate order, segregation of duties, reason code, signature and the input guard | None |
| `decision.apply` | Record a person's decision on a gate | Writes workspace |
| `ticket.open` | Open a correction ticket for the source owner | Writes workspace |
| `save_output` | Save a review package to the `governance` zone | Writes workspace |
| `emit_event` | Append a `governance.*` event for the bus | Writes workspace |
| `open_human_task` | Create a task for the role named in `constitution.md` | Writes workspace |
| `hold` | Hold a case (escalation) | Writes workspace |
| `ui.export` | Write the UI-ready JSON feed to `ui_feed/` | Writes workspace |
| `update_store` | Record cases and offsets | Writes workspace |
| `write_run_report` | Counts and IDs for the run | Writes workspace |
| `storage.publish` | Publish the run into the storage layer: packages, events, tasks, audit records, approval status | Writes storage layer (`governance` zone only) |
| `review.show` | List cases on screen | None |
| `review.record_decision` | Not used: people's decisions arrive through the inbox | Writes workspace |

## Machine-readable policy

```json
{
  "agent": "governance",
  "skills": {
    "events.read_upstream": {"side_effect": "read_storage"},
    "ready.read": {"side_effect": "read_storage"},
    "knowledge.read": {"side_effect": "read_storage"},
    "graph.where_used": {"side_effect": "read_storage"},
    "index.retrieval_preview": {"side_effect": "read_storage"},
    "case.assemble": {"side_effect": "none"},
    "case.route": {"side_effect": "none"},
    "decision.validate": {"side_effect": "none"},
    "decision.apply": {"side_effect": "write_workspace"},
    "ticket.open": {"side_effect": "write_workspace"},
    "save_output": {"side_effect": "write_workspace"},
    "emit_event": {"side_effect": "write_workspace"},
    "open_human_task": {"side_effect": "write_workspace"},
    "hold": {"side_effect": "write_workspace"},
    "ui.export": {"side_effect": "write_workspace"},
    "update_store": {"side_effect": "write_workspace"},
    "write_run_report": {"side_effect": "write_workspace"},
    "storage.publish": {"side_effect": "write_storage"},
    "review.show": {"side_effect": "none"},
    "review.record_decision": {"side_effect": "write_workspace"}
  }
}
```
