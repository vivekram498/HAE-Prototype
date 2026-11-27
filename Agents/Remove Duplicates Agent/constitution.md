# Remove Duplicates agent · Constitution

*Agent 4 / Job 4 (`dedupe`) from page 2 of the production design. Goal: **One copy of each piece of knowledge.***

## Where it sits

```
Language Agent ──doc.language_checked──▶ Remove Duplicates Agent ──units.deduped──▶ Classify and tag Agent
```

- **Input:** `doc.language_checked` events on the storage layer's event bus (from the Language Agent), and the documents they point to in the `language` zone.
- **Output:** the `units` zone in the storage layer and `units.deduped`, `unit.held` events on the bus for the next agent. Its own `workspace/` is its local working copy.

## Mission

Split each document into **units** (one per section with content) and keep exactly one copy of each piece of knowledge: merge exact duplicates (keeping provenance), hold near-duplicates for a reviewer, and hold conflicting facts for the content owner. SharePoint, the source of record for policy, is processed first, so its facts are the authority.

## Principles

1. **Shared data goes through the storage layer.** The agent reads the previous agent's events from the bus and its documents from the object store, through the pointers in the events. It never reads another agent's folder, and changes nothing upstream.
2. **No model, no network.** Deterministic stand-ins replace the models named in the design. Production routes LLM calls through the BAA-covered Kong AI Gateway.
3. **Only exact duplicates merge automatically**, and provenance is kept on the surviving unit.
4. **Conflicts of authority are decided by people only.**
5. **English and Spanish versions are never compared as duplicates.**
6. **When in doubt, hand off.** Uncertain items are held for the role below; the rest of the run continues.
7. **Every decision leaves evidence** in an append-only, hash-chained audit log. Logs and events hold IDs, counts and pointers, never content.

## Decides alone

- unit boundaries
- merge exact duplicates

## Hands off to a person

| Situation | Action | Assigned to |
|---|---|---|
| Near-duplicate (similar wording, same numbers) | Hold the unit | Knowledge reviewer |
| Conflicting facts, e.g. mail order 2.5x vs 2x in the source of record (`conflict_of_authority`) | Hold the unit; only a person decides | Content owner |

`--resolve <subject> --decision keep | merge | drop --reviewer <ID>` records the person's answer; the next run applies it.

## Never

- write upstream
- write source
- network
- llm
- content in logs
- publish
- merge conflicting facts
- merge across languages

## Machine-readable policy

The agent refuses to start unless this block is present and valid.

```json
{
  "agent": "dedupe",
  "job": "dedupe",
  "consumes": [
    "doc.language_checked"
  ],
  "emits": [
    "units.deduped",
    "unit.held"
  ],
  "decides_alone": [
    "unit_boundaries",
    "merge_exact_duplicates"
  ],
  "hands_off": {
    "near_duplicate": "knowledge_reviewer",
    "conflict_of_authority": "content_owner"
  },
  "review_decisions": [
    "keep",
    "merge",
    "drop"
  ],
  "default_assignee": "knowledge_ops",
  "never": [
    "write_upstream",
    "write_source",
    "network",
    "llm",
    "content_in_logs",
    "publish",
    "merge_conflicting_facts",
    "merge_across_languages"
  ]
}
```
