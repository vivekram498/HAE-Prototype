# PHI scan & scrub agent · Skills

*The only tools this agent may use. The design names `presidio.scan()`, `deid_ner()`, `llm_context_check()`, `mask()` and `quarantine()`. This prototype provides standard-library versions of each, so nothing needs installing:*

| Design tool | Prototype skill | How it works here |
|---|---|---|
| `presidio.scan()` | `phi.scan` | Pattern recognisers (Presidio-style) for member IDs, SSNs, phone numbers, emails, dates and street addresses |
| `deid_ner()` | `phi.scan` (name recogniser) | Names found from context cues ("member …", "caller …", "Mrs. …", a name just before "Member ID") |
| `llm_context_check()` | `phi.context_check` | Deterministic sentence-level context. A finding becomes high-confidence when the same sentence has a strong identifier. Production swaps in an LLM pass through the BAA-covered Kong AI Gateway. |
| `mask()` | `phi.mask` | Replaces each finding with a typed token, e.g. `[MEMBER_ID]` |
| `quarantine()` | `hold` / `quarantine` | Holds the document for a privacy reviewer, or quarantines it if upstream is broken |

## All skills

| Skill | What it does | Side effect |
|---|---|---|
| `events.read_upstream` | Read `doc.normalized` events from the storage layer's event bus (producer: ingest) | Reads storage layer |
| `normalized.read` | Read the normalised document an event points to, from the storage layer's `normalized` zone | Reads storage layer |
| `phi.scan` | Find candidate PHI with a type, position and confidence | None |
| `phi.context_check` | Raise or lower confidence using the surrounding sentence | None |
| `phi.mask` | Replace findings with typed tokens | None |
| `phi.residual_scan` | Re-scan masked text; anything found blocks the document | None |
| `save_scrubbed` | Write the masked document and its PHI report (counts only) to the scrubbed zone | Writes workspace |
| `update_store` | Record which document versions are scrubbed or held | Writes workspace |
| `emit_event` | Append `doc.scrubbed` / `doc.held` / `doc.quarantined` to the outbox | Writes workspace |
| `hold` | Hold a document for a privacy reviewer | Writes workspace |
| `quarantine` | Quarantine a document whose upstream copy is missing | Writes workspace |
| `open_human_task` | Create a task for the role named in `constitution.md` | Writes workspace |
| `review.show` | Show a held document's findings to the privacy reviewer, on screen only | None |
| `review.record_decision` | Record the reviewer's `mask` / `not_phi` decision | Writes workspace |
| `write_run_report` | Write counts and IDs for the run | Writes workspace |
| `storage.publish` | Publish the run into the storage layer: scrubbed objects, events, tasks, audit records, run report, document status | Writes storage layer (`scrubbed`, `held` zones only) |

## Machine-readable policy

```json
{
  "agent": "phi",
  "skills": {
    "events.read_upstream": {"side_effect": "read_storage"},
    "normalized.read": {"side_effect": "read_storage"},
    "phi.scan": {"side_effect": "none"},
    "phi.context_check": {"side_effect": "none"},
    "phi.mask": {"side_effect": "none"},
    "phi.residual_scan": {"side_effect": "none"},
    "save_scrubbed": {"side_effect": "write_workspace"},
    "update_store": {"side_effect": "write_workspace"},
    "emit_event": {"side_effect": "write_workspace"},
    "hold": {"side_effect": "write_workspace"},
    "quarantine": {"side_effect": "write_workspace"},
    "open_human_task": {"side_effect": "write_workspace"},
    "review.show": {"side_effect": "none"},
    "review.record_decision": {"side_effect": "write_workspace"},
    "write_run_report": {"side_effect": "write_workspace"},
    "storage.publish": {"side_effect": "write_storage"}
  },
  "formats": {"storage": [".json", ".md"]}
}
```
