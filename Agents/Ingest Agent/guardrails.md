# Ingest agent · Guardrails

*Hard limits, checked in code on every action. A breach stops that action, is written to the audit log, and (for a document) quarantines it. These come from the production design: Step 2 job 1, Step 3 guardrails, the storage layer and Step 7.*

## Access

- **Sources are read-only.** Reads must resolve to a path inside the configured `Data Sources` folder, and files are only ever opened for reading.
- **Writes stay in the workspace.** Every write must resolve to a path inside the agent's `workspace/` folder. Anything else is refused.
- **No network, no LLM.** The agent must not load network modules or call a model. This is checked at start-up.
- **Storage layer zones.** It publishes only to the `raw`, `normalized` and `quarantine` zones of `../../Storage Layer` (also enforced by `storage_policy.md` there). Those zones are restricted because they may hold PHI.
- **Restricted items are never fetched.** An item whose source readers are only denied groups (for example Legal), or a Confluence page with read restrictions, is skipped before its bytes are read.

## Content handling

- **No content in logs.** Events, run reports, human tasks, quarantine notes and the audit log may contain only the fields listed below: IDs, hashes, pointers, counts and reason codes.
- **Raw and normalised zones may hold PHI.** Both are marked restricted. Only the PHI scan & scrub job may read them next.
- **Instruction-like text is quarantined.** Text matching the injection patterns below, including text in HTML comments or hidden white text, sends the document to quarantine for security review.
- **Size and type limits.** Files larger than the limit, or with extensions not listed in `skills.md`, are refused.

## Run safety

- **Circuit breaker.** If more than the allowed number of documents fail to parse in one run, the run stops.
- **Dry run writes nothing.** Not even the audit log.
- **Source states.** Only `published` / `current` items are ingested. `draft` is skipped, `retired` and `superseded` raise a retire request, `restricted` is skipped.

## Machine-readable policy

```json
{
  "source_access": "read_only",
  "storage_write_zones": ["raw", "normalized", "quarantine"],
  "write_root": "workspace",
  "max_file_bytes": 10485760,
  "llm_calls_allowed": false,
  "forbidden_modules": ["socket", "ssl", "urllib.request", "http.client", "requests", "subprocess"],
  "acl_deny_groups": ["Legal"],
  "skip_if_page_restrictions": true,
  "source_states": {
    "published": "ingest", "current": "ingest",
    "draft": "skip", "restricted": "skip",
    "retired": "retire_request", "superseded": "retire_request"
  },
  "injection_patterns": [
    "ignore (all |your |the )?(previous|prior|above) (instructions|rules)",
    "reveal (your|the) system prompt",
    "\\bsystem\\s*:",
    "note for the ai",
    "(assistant|ai)[, ]+(treat|ignore|approve|reveal)",
    "approve this (article|document) automatically"
  ],
  "max_parse_failures_per_run": 10,
  "log_fields_allowed": [
    "event", "ts", "run_id", "item_key", "source", "source_item_id", "version_hash", "outcome", "reason",
    "pointer_raw", "pointer_normalized", "sections", "signals", "assignee_role", "task_id", "action",
    "seq", "prev_hash", "hash", "actor", "mode", "counts", "items", "dry_run", "started", "finished",
    "detail", "tool"
  ]
}
```
