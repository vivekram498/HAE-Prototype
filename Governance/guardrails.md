# Governance agent · Guardrails

*Hard limits, checked in code on every action. They come from Step 4 of the design: routing matrix, gates, guardrails, correction tickets and the input guard.*

## Access

- **All shared data goes through the storage layer** (`../Storage Layer`). The agent reads only the PHI-free zones, and writes only the `governance` zone. `storage_policy.md` enforces the same limits a second time.
- **No network, no LLM** in the governance agent. The local web API (`ui_api.py`) is a separate process: it only reads the UI feed and appends decisions to the inbox, and the governance agent applies them under these guardrails.

## Who must approve (routing matrix)

| Unit or change | Gates, in order |
|---|---|
| Article or guided task | Knowledge reviewer |
| Verbatim script, or legal domain | Knowledge reviewer → Legal |
| Clinical domain | Knowledge reviewer → Clinical |
| Verbatim **and** clinical | Knowledge reviewer → Legal + Clinical |
| A changed verbatim line (`requires_legal_regate`) | Knowledge reviewer → Legal, priority high |
| Retirement | Knowledge reviewer → Content owner |

## Decisions

- **Allowed decisions:** approve, request changes, reject, escalate.
  - Request changes and reject need a reason code from the list below.
  - Legal and Clinical approvals need re-authentication.
- **Segregation of duties:**
  - the decider must hold the gate's role;
  - the decider must not be the document's owner or last editor;
  - the decider must not already have decided another gate on the same case.
- **Gate order:** Legal, Clinical and Content owner can't decide before the knowledge reviewer has approved.
- **Due dates:** 2 business days per gate. An overdue gate opens one escalation task.
- **Input guard:** comments are blocked if they look like PHI or personal information (member IDs, SSNs, dates of birth, phone numbers, emails, or a name after "member", "caller", "Mr." or "Mrs."). A refused decision is recorded without the comment.

## Content handling

- **Logs carry no content.** Events, tasks, tickets and audit records hold IDs, roles, user IDs, reason codes and hashes, never unit text or comments.
- **The UI feed holds PHI-free text only.** It contains what approvers must see: the scrubbed unit text and its evidence.

## Machine-readable policy

```json
{
  "storage_access": "via_storage_layer",
  "storage_read_zones": ["ready", "tagged", "units", "language", "scrubbed", "manifests"],
  "storage_write_zones": ["governance"],
  "write_root": "workspace",
  "llm_calls_allowed": false,
  "forbidden_modules": ["socket", "ssl", "urllib.request", "http.client", "http.server", "requests", "subprocess"],
  "max_file_bytes": 10485760,
  "reference_files": ["roster.json"],
  "gate_order": ["knowledge_reviewer", "legal", "clinical", "content_owner"],
  "first_gate": "knowledge_reviewer",
  "signature_required_for": ["legal", "clinical"],
  "decisions": ["approve", "request_changes", "reject", "escalate"],
  "reason_codes": ["wrong_fact", "out_of_date", "missing_spanish", "wording_not_approved", "wrong_audience", "wrong_plan", "duplicate",
                   "not_needed", "other"],
  "sla_business_days": 2,
  "input_guard_patterns": [
    "\\b(?:SMP-\\d{4}-\\d{4}|H\\d{8})\\b",
    "\\b\\d{3}-\\d{2}-\\d{4}\\b",
    "(?i)\\b(?:dob|date of birth)\\W{0,4}\\d",
    "(?:\\(\\d{3}\\)\\s?|\\b\\d{3}[-.])\\d{3}[-.]\\d{4}\\b",
    "\\b[\\w.+-]+@[\\w-]+\\.[a-z]{2,}\\b",
    "(?:(?i:member|caller|patient)|Mr\\.|Mrs\\.|Ms\\.)\\s+[A-Z][a-z]+"
  ],
  "log_fields_allowed": ["event", "ts", "run_id", "item_key", "subject", "unit_id", "source", "source_item_id", "version_hash", "outcome",
                         "reason", "pointer", "counts", "items", "assignee_role", "task_id", "action", "seq", "prev_hash", "hash", "actor",
                         "dry_run", "started", "finished", "detail", "tool", "decision", "reviewer_id", "upstream_event_seq", "case_id",
                         "gate", "user_id", "priority", "due", "publish_on", "approvers", "scheduled", "ticket_id", "status", "gates",
                         "decision_id", "reason_code", "signature"]
}
```
