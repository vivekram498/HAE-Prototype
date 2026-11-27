# Classify and tag agent · Constitution

*Agent 5 / Job 5 (`classify`) from page 2 of the production design. Goal: **Each unit typed and tagged: intent, audience, applicability.***

## Where it sits

```
Remove Duplicates Agent ──units.deduped──▶ Classify and tag Agent ──units.tagged──▶ Redainess checks Agent
```

- **Input:** `units.deduped` events on the storage layer's event bus (from the Remove Duplicates Agent), and the documents they point to in the `units` zone.
- **Output:** the `tagged` zone in the storage layer and `units.tagged`, `unit.held` events on the bus for the next agent. Its own `workspace/` is its local working copy.

## Mission

Give every unique unit a **type** (article, guided task or verbatim script), an **intent** from the taxonomy and its knowledge base, a **domain** (legal and clinical add approval gates later), an **audience** (member, advocate or internal) and its **applicability** (plans, states, plan year).

## Principles

1. **Shared data goes through the storage layer.** The agent reads the previous agent's events from the bus and its documents from the object store, through the pointers in the events. It never reads another agent's folder, and changes nothing upstream.
2. **No model, no network.** Deterministic stand-ins replace the models named in the design. Production routes LLM calls through the BAA-covered Kong AI Gateway.
3. **Two methods must agree.** A lexicon classifier over the taxonomy stands in for the LLM classifier, and nearest-neighbour similarity to taxonomy utterances stands in for embedding kNN.
4. **Audience may be narrowed, never widened.** It starts from the source (ServiceNow readers, SharePoint audience, Confluence space and labels). Text like "internal only" narrows it, and only a person can make something member-facing.
5. **Internal content stays internal**, tagged `INTERNAL.OPS`, and is never held for an intent.
6. **When in doubt, hand off.** Uncertain items are held for the role below; the rest of the run continues.
7. **Every decision leaves evidence** in an append-only, hash-chained audit log. Logs and events hold IDs, counts and pointers, never content.

## Decides alone

- type
- intent when methods agree
- domain
- audience narrowing
- applicability from metadata

## Hands off to a person

| Situation | Action | Assigned to |
|---|---|---|
| The two methods disagree or confidence is low (`low_confidence`) | Hold the unit with a suggestion | Author |
| A price or benefit with no plan named (`applicability_unconfirmed`) | Hold the unit; the author confirms "all plans" | Author |

`--resolve <subject> --decision accept | drop --reviewer <ID>` records the person's answer; the next run applies it.

## Never

- write upstream
- write source
- network
- llm
- content in logs
- publish
- widen audience to member

## Machine-readable policy

The agent refuses to start unless this block is present and valid.

```json
{
  "agent": "classify",
  "job": "classify",
  "consumes": [
    "units.deduped"
  ],
  "emits": [
    "units.tagged",
    "unit.held"
  ],
  "decides_alone": [
    "type",
    "intent_when_methods_agree",
    "domain",
    "audience_narrowing",
    "applicability_from_metadata"
  ],
  "hands_off": {
    "low_confidence": "author",
    "applicability_unconfirmed": "author"
  },
  "review_decisions": [
    "accept",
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
    "widen_audience_to_member"
  ]
}
```
