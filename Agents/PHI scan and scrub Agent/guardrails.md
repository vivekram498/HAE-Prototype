# PHI scan & scrub agent · Guardrails

*Hard limits, checked in code on every action. They come from the production design: Step 2 job 2, Step 3 (Privacy agent and guardrails), Step 4's input guard, the storage layer, and Step 7 (PHI detector assurance and incident response).*

## Access

- **All shared data goes through the storage layer** (`../../Storage Layer`). The agent reads `doc.normalized` events from the event bus and objects only from the `normalized` zone. It writes only the `scrubbed` and `held` zones. `storage_policy.md` there enforces the same limits a second time.
- **It never touches another agent's folder,** and never the `raw` zone.
- **Writes stay in this agent's workspace.** Anything else is refused.
- **No network, no LLM** in this prototype. Checked at start-up.

## What counts as PHI here

Identifiers from the HIPAA Safe Harbor list that appear in knowledge content:

- **Always high-confidence:**
  - member IDs (`SMP-####-####`, legacy `H########`);
  - SSNs next to "SSN" or "social";
  - dates of birth next to "DOB", "date of birth" or "born";
  - email addresses.
- **High-confidence with context, otherwise low:** these become high-confidence when the same sentence also has a strong identifier.
  - names after a cue such as "member", "caller", "patient", "Mr.", "Mrs." or "Ms.", or just before "Member ID";
  - phone numbers;
  - street addresses;
  - dates;
  - towns or cities linked to a named person.
- **Not PHI:**
  - merge fields such as `{{MemberName}}` and `[first name]`;
  - "Member Services" and "Member ID" as labels;
  - 911, 988, TTY 711 and extensions;
  - dollar amounts;
  - staff named as owners or approvers.

## Decisions

- **Confidence threshold 0.85.** At or above it, the finding is masked automatically. Below it, the whole document is held for a privacy reviewer.
- **Residual scan.** After masking, the text is scanned again. Any finding blocks the document.
- **Held documents produce no scrubbed output** until a reviewer decision is recorded.

## Content handling

- **No values in logs.** Events, PHI reports, tasks, holds, run reports and the audit log may contain only the fields listed below. They hold types, counts, IDs, hashes and pointers, never a found value or a text snippet.
- **The scrubbed zone must be PHI-free.** Tests scan every file the agent writes for the planted PHI values.

## Machine-readable policy

```json
{
  "storage_access": "via_storage_layer",
  "storage_read_zones": ["normalized"],
  "storage_write_zones": ["scrubbed", "held"],
  "write_root": "workspace",
  "llm_calls_allowed": false,
  "forbidden_modules": ["socket", "ssl", "urllib.request", "http.client", "requests", "subprocess"],
  "max_file_bytes": 10485760,
  "confidence_threshold": 0.85,
  "block_on_residual": true,
  "mask_tokens": {
    "MEMBER_ID": "[MEMBER_ID]", "SSN": "[SSN]", "DOB": "[DOB]", "DATE": "[DATE]", "PHONE": "[PHONE]",
    "EMAIL": "[EMAIL]", "NAME": "[NAME]", "ADDRESS": "[ADDRESS]", "LOCATION": "[LOCATION]"
  },
  "not_phi": ["911", "988", "711"],
  "log_fields_allowed": [
    "event", "ts", "run_id", "item_key", "source", "source_item_id", "version_hash", "outcome", "reason",
    "pointer_normalized", "pointer_scrubbed", "phi_counts", "low_confidence", "sections", "assignee_role", "task_id",
    "action", "seq", "prev_hash", "hash", "actor", "counts", "items", "dry_run", "started", "finished", "detail",
    "tool", "decision", "reviewer_id", "upstream_event_seq"
  ]
}
```
