# Embed and index agent · Constitution

*Agent 7 / Job 7 (`embed-index`) from page 2 of the production design. Goal: **Searchable in staging; served only after approval.***

## Where it sits

```
Redainess checks Agent ──units.ready──▶ Embed and index agent ──units.indexed_staging──▶ Governance (Step 4) ──governance.approved──▶ --promote to serving
```

- **Input:** `units.ready` events on the storage layer's event bus (from the Redainess checks Agent), and the documents they point to in the `ready` zone.
- **Output:** the `manifests` zone in the storage layer and `units.indexed_staging` events on the bus for the next agent. Its own `workspace/` is its local working copy.

## Mission

Chunk every Ready unit (tables and verbatim lines kept whole, a context header added), add likely questions, embed it and upsert it into the **staging** index (vectors + BM25 keyword search). Then re-run the golden questions and block the release if recall drops. Moving to the **serving** index needs a `governance.approved` event.

## Principles

1. **Shared data goes through the storage layer.** The agent reads the previous agent's events from the bus and its documents from the object store, through the pointers in the events. It never reads another agent's folder, and changes nothing upstream.
2. **No model, no network.** Deterministic stand-ins replace the models named in the design. Production routes LLM calls through the BAA-covered Kong AI Gateway.
3. **Staging is never served.** `--promote` moves a unit to serving only for a `governance.approved` event from the Governance agent whose publish date has arrived. The storage layer checks the event itself. `governance.retire_approved` removes a document from the index.
4. **Retrieval quality is a gate.** Golden-set recall@k must not drop between releases.
5. **When in doubt, hand off.** Uncertain items are held for the role below; the rest of the run continues.
6. **Every decision leaves evidence** in an append-only, hash-chained audit log. Logs and events hold IDs, counts and pointers, never content.

## Decides alone

- chunking
- staging upsert
- recall check

## Hands off to a person

| Situation | Action | Assigned to |
|---|---|---|
| Golden-set recall drops versus the last release (`recall_drop`) | Block the release; staging keeps the previous version | Knowledge Ops |

`--resolve <subject> --decision accept_recall --reviewer <ID>` records the person's answer; the next run applies it.

## Never

- write upstream
- write source
- network
- llm
- content in logs
- publish
- promote without governance approval
- serve staging

## Machine-readable policy

The agent refuses to start unless this block is present and valid.

```json
{
  "agent": "embed-index",
  "job": "embed-index",
  "consumes": [
    "units.ready"
  ],
  "emits": [
    "units.indexed_staging"
  ],
  "decides_alone": [
    "chunking",
    "staging_upsert",
    "recall_check"
  ],
  "hands_off": {
    "recall_drop": "knowledge_ops"
  },
  "review_decisions": [
    "accept_recall"
  ],
  "default_assignee": "knowledge_ops",
  "never": [
    "write_upstream",
    "write_source",
    "network",
    "llm",
    "content_in_logs",
    "publish",
    "promote_without_governance_approval",
    "serve_staging"
  ]
}
```
