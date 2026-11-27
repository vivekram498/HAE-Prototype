# Embed and index agent · Guardrails

*Hard limits, checked in code on every action. A breach stops that action and is written to the audit log.*

## Access

- **All shared data goes through the storage layer** (`../../Storage Layer`). The agent reads `units.ready` events from the event bus and objects only from the `ready` zone. It publishes only to the `manifests` zone. `storage_policy.md` there enforces the same limits a second time.
- **It never reads another agent's folder,** or the restricted `raw`, `normalized` and `held` zones.
- **Local writes stay in this agent's `workspace/`** (its working copy). Anything else is refused.
- **Reference data** may be read only from these files in this folder: `taxonomy.json`, `golden_set.json`.
- **No network, no LLM.** Checked at start-up. Skills that need an LLM are refused.

## Content handling

- **Logs carry no content.** Events, tasks, holds, run reports and the audit log may contain only the fields listed below.
- **Input is already PHI-free** (scrubbed by job 2).

## Limits for this job

- `max_chunk_chars`: **900**
- `recall_drop_tolerance`: **0.05**
- `promote_requires_event`: **governance.approved**
- `index_status`: **staging_only**

## Machine-readable policy

```json
{
  "storage_access": "via_storage_layer",
  "storage_read_zones": [
    "ready"
  ],
  "storage_write_zones": [
    "manifests"
  ],
  "write_root": "workspace",
  "llm_calls_allowed": false,
  "forbidden_modules": [
    "socket",
    "ssl",
    "urllib.request",
    "http.client",
    "requests",
    "subprocess"
  ],
  "max_file_bytes": 10485760,
  "reference_files": [
    "taxonomy.json",
    "golden_set.json"
  ],
  "max_chunk_chars": 900,
  "recall_drop_tolerance": 0.05,
  "promote_requires_event": "governance.approved",
  "index_status": "staging_only",
  "log_fields_allowed": [
    "event",
    "ts",
    "run_id",
    "item_key",
    "subject",
    "unit_id",
    "source",
    "source_item_id",
    "version_hash",
    "outcome",
    "reason",
    "pointer",
    "counts",
    "items",
    "assignee_role",
    "task_id",
    "action",
    "seq",
    "prev_hash",
    "hash",
    "actor",
    "dry_run",
    "started",
    "finished",
    "detail",
    "tool",
    "decision",
    "reviewer_id",
    "upstream_event_seq",
    "sections",
    "languages",
    "parity_issues",
    "units",
    "merged",
    "held",
    "ready",
    "not_ready",
    "indexed",
    "recall"
  ]
}
```
