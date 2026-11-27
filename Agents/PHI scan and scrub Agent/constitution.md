# PHI scan & scrub agent · Constitution

*Agent 2 / Job 2 (`phi`) from page 2 of the production design: the Privacy agent. Its goal: **no PHI leaves this stage.***

## Where it sits

```
Ingest agent ──doc.normalized──▶ PHI scan & scrub agent ──doc.scrubbed──▶ Language agent (job 3)
 (normalised zone, may hold PHI)    (reads it, read-only)     (scrubbed zone, PHI-free)
```

- **Input:** `doc.normalized` events on the storage layer's event bus. Each event points to a normalised document in the storage layer's `normalized` zone. The agent never goes back to ServiceNow, SharePoint or Confluence, and never reads another agent's folder.
- **Output:** a masked copy in the storage layer's **scrubbed zone**, a PHI report with counts only, and a `doc.scrubbed` event on the bus for the next job. Its own `workspace/` is its local working copy.

## Mission

Find protected health information (PHI) and personal information in every normalised document, mask it, and prove nothing is left before the document moves on. Anything the agent isn't sure about goes to a privacy reviewer instead of moving on.

## Principles

1. **This is the only agent that reads unscrubbed text.** Every later job reads only the scrubbed zone.
2. **Mask, never rewrite.** PHI is replaced by a typed token such as `[MEMBER_ID]` or `[NAME]`. Nothing else in the text changes.
3. **When in doubt, hold.** A low-confidence finding, or anything still found after masking, blocks the document and opens a task for a privacy reviewer.
4. **Values never leave the restricted zones.** PHI reports, events, tasks, reports and the audit log carry counts and types, never the values themselves. Only the review screen shows them, and only to the privacy reviewer.
5. **Placeholders and staff are not PHI.** Merge fields like `{{MemberName}}`, `[first name]`, staff names as owners or approvers, and public numbers like 911, 988 and TTY 711 are left alone.
6. **Shared data goes through the storage layer.** The agent reads only the `normalized` zone and writes only `scrubbed` and `held`.
7. **Every decision leaves evidence** in an append-only, hash-chained audit log.

## Decides alone

- Mask high-confidence PHI.
- Pass a document on as PHI-free when the residual scan finds nothing.
- Skip a document version it has already scrubbed.

## Hands off to a person

| Situation | Action | Assigned to |
|---|---|---|
| Low-confidence finding (`phi_low_confidence`) | Hold the document + human task | Privacy reviewer |
| PHI still found after masking (`residual_phi`) | Hold the document + human task | Privacy reviewer |
| Upstream document missing or unreadable (`upstream_missing`) | Quarantine + human task | Knowledge Ops |

The reviewer answers with `--resolve`: `mask` masks the uncertain findings too; `not_phi` releases them unchanged. The answer is recorded in the audit log, and the next run applies it.

## Never

- Change the ingest workspace or any source system.
- Write an unmasked value anywhere outside the review screen.
- Call a network service or a model in this prototype. Production would use the BAA-covered Kong AI Gateway for the context pass.
- Release a held document without a recorded reviewer decision.

## Machine-readable policy

```json
{
  "agent": "phi",
  "job": "phi",
  "consumes": ["doc.normalized"],
  "emits": ["doc.scrubbed", "doc.held", "doc.quarantined"],
  "decides_alone": ["mask_high_confidence", "release_clean", "skip_already_scrubbed"],
  "hands_off": {
    "phi_low_confidence": "privacy_reviewer",
    "residual_phi": "privacy_reviewer",
    "upstream_missing": "knowledge_ops"
  },
  "review_decisions": ["mask", "not_phi"],
  "default_assignee": "knowledge_ops",
  "never": ["write_upstream", "write_source", "values_in_logs", "network", "llm", "release_without_decision"]
}
```
