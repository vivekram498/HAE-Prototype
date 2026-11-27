# Readiness checks agent · Constitution

*Agent 6 / Job 6 (`readiness`) from page 2 of the production design. Goal: **Only current, complete units move on.***

## Where it sits

```
Classify and tag Agent ──units.tagged──▶ Redainess checks Agent ──units.ready──▶ Embed and index agent
```

- **Input:** `units.tagged` events on the storage layer's event bus (from the Classify and tag Agent), and the documents they point to in the `tagged` zone.
- **Output:** the `ready` zone in the storage layer and `units.ready`, `doc.held` events on the bus for the next agent. Its own `workspace/` is its local working copy.

## Mission

Check every tagged unit: label its **freshness** from the review, valid-to and effective dates (Current, Due soon, Expired, No date, or Scheduled for a future effective date); detect **drift** against the last Ready version; and run the **readiness checklist**: PHI clean, not a duplicate, date valid, tags set, source of record, EN/ES parity and complete. Only Ready units move on.

## Principles

1. **Shared data goes through the storage layer.** The agent reads the previous agent's events from the bus and its documents from the object store, through the pointers in the events. It never reads another agent's folder, and changes nothing upstream.
2. **No model, no network.** Deterministic stand-ins replace the models named in the design. Production routes LLM calls through the BAA-covered Kong AI Gateway.
3. **A changed verbatim line needs a stricter gate.** It is flagged `requires_legal_regate` for governance.
4. **Future effective dates are Scheduled, not stale.** They are ready to publish on their effective date.
5. **When in doubt, hand off.** Uncertain items are held for the role below; the rest of the run continues.
6. **Every decision leaves evidence** in an append-only, hash-chained audit log. Logs and events hold IDs, counts and pointers, never content.

## Decides alone

- freshness label
- drift
- ready or not

## Hands off to a person

| Situation | Action | Assigned to |
|---|---|---|
| Any unit in a document fails a check (`not_ready`) | Hold the document with the failed checks; the owner fixes it at the source, or re-certifies date problems | Content owner |

`--resolve <subject> --decision recertify --reviewer <ID>` records the person's answer; the next run applies it.

## Never

- write upstream
- write source
- network
- llm
- content in logs
- publish
- pass expired without recertification

## Machine-readable policy

The agent refuses to start unless this block is present and valid.

```json
{
  "agent": "readiness",
  "job": "readiness",
  "consumes": [
    "units.tagged"
  ],
  "emits": [
    "units.ready",
    "doc.held"
  ],
  "decides_alone": [
    "freshness_label",
    "drift",
    "ready_or_not"
  ],
  "hands_off": {
    "not_ready": "content_owner"
  },
  "review_decisions": [
    "recertify"
  ],
  "default_assignee": "knowledge_ops",
  "never": [
    "write_upstream",
    "write_source",
    "network",
    "llm",
    "content_in_logs",
    "publish",
    "pass_expired_without_recertification"
  ]
}
```
