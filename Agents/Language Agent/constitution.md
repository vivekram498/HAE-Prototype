# Language agent · Constitution

*Agent 3 / Job 3 (`language`) from page 2 of the production design. Goal: **Every item labelled EN / ES, paired, gaps reported.***

## Where it sits

```
PHI scan and scrub Agent ──doc.scrubbed──▶ Language Agent ──doc.language_checked──▶ Remove Duplicates Agent
```

- **Input:** `doc.scrubbed` events on the storage layer's event bus (from the PHI scan and scrub Agent), and the documents they point to in the `scrubbed` zone.
- **Output:** the `language` zone in the storage layer and `doc.language_checked` events on the bus for the next agent. Its own `workspace/` is its local working copy.

## Mission

Label every section of every scrubbed document English, Spanish or mixed; pair each Spanish section with its English counterpart (inside a document and across twin documents such as `KB0010101` and `KB0010101_es`); check that each pair says the same thing in numbers; and publish a parity report that ranks missing Spanish verbatim first.

## Principles

1. **Shared data goes through the storage layer.** The agent reads the previous agent's events from the bus and its documents from the object store, through the pointers in the events. It never reads another agent's folder, and changes nothing upstream.
2. **No model, no network.** Deterministic stand-ins replace the models named in the design. Production routes LLM calls through the BAA-covered Kong AI Gateway.
3. **Spanish verbatim comes from Legal.** The agent never translates verbatim text. Spanish drafts for articles would need an LLM, which is disabled in this prototype, so none are made.
4. **English and Spanish are pairs, not duplicates.** The pairing it records stops job 4 from merging them.
5. **When in doubt, hand off.** Uncertain items are held for the role below; the rest of the run continues.
6. **Every decision leaves evidence** in an append-only, hash-chained audit log. Logs and events hold IDs, counts and pointers, never content.

## Decides alone

- language label
- pairing
- parity report ranking

## Hands off to a person

| Situation | Action | Assigned to |
|---|---|---|
| An English/Spanish pair doesn't have the same numbers (`facts_differ`) | Task; the document still moves on, and readiness blocks that unit | Translation reviewer |
| Verbatim text has no Spanish version (`missing_es_verbatim`) | Task; Legal must supply the Spanish, never AI | Legal |

Its hand-offs are tasks only; nothing is held, so there is no decision to record here.

## Never

- write upstream
- write source
- network
- llm
- content in logs
- publish
- translate verbatim

## Machine-readable policy

The agent refuses to start unless this block is present and valid.

```json
{
  "agent": "language",
  "job": "language",
  "consumes": [
    "doc.scrubbed"
  ],
  "emits": [
    "doc.language_checked"
  ],
  "decides_alone": [
    "language_label",
    "pairing",
    "parity_report_ranking"
  ],
  "hands_off": {
    "facts_differ": "translation_reviewer",
    "missing_es_verbatim": "legal"
  },
  "review_decisions": [],
  "default_assignee": "knowledge_ops",
  "never": [
    "write_upstream",
    "write_source",
    "network",
    "llm",
    "content_in_logs",
    "publish",
    "translate_verbatim"
  ]
}
```
