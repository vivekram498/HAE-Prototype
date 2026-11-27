# Classify and tag agent

Agent 5 / Job 5 (`classify`) from page 2 of the production design: **Each unit typed and tagged: intent, audience, applicability.**

**Nothing to install.** Standard-library Python 3.9 or later. No network calls and no LLM: each model named in the design has a deterministic stand-in (see [skills.md](skills.md)).

<!-- contents -->
**Contents**

- [Where it sits](#where-it-sits)
- [What it does](#what-it-does)
- [Boundaries](#boundaries)
- [Run it](#run-it)
- [Result on the sample data](#result-on-the-sample-data)
- [Workspace (output)](#workspace-output)
- [Tests](#tests)

<!-- /contents -->

## Where it sits

```
Remove Duplicates Agent ──units.deduped──▶ Classify and tag Agent ──units.tagged──▶ Redainess checks Agent
```

- **Reads** from the [storage layer](../../Storage%20Layer/README.md): `units.deduped` events on the event bus, and documents in the `units` zone.
- **Writes** its local working copy in `workspace/`, then publishes the run into the storage layer: the `tagged` zone, its events, tasks, audit records, run report and its results in the shared stores (unit tags in the knowledge store; intent, knowledge base and must-read edges in the graph).
- **Next agent**: [Redainess checks Agent](../Redainess%20checks%20Agent/README.md), which consumes this agent's events from the bus.
- Same design as every other agent: three boundary files enforced in code, holds and human tasks, reviewer decisions by ID, an append-only hash-chained audit log, and events that carry IDs, counts and pointers only.

## What it does

Give every unique unit a **type** (article, guided task or verbatim script), an **intent** from the taxonomy and its knowledge base, a **domain** (legal and clinical add approval gates later), an **audience** (member, advocate or internal) and its **applicability** (plans, states, plan year).

## Boundaries

| File | Defines |
|---|---|
| [constitution.md](constitution.md) | Mission, principles, what it decides alone, hand-offs (`low_confidence` → author, `applicability_unconfirmed` → author), allowed reviewer decisions, what it must never do |
| [skills.md](skills.md) | The 14 skills it may use, and the stand-in for each model in the design |
| [guardrails.md](guardrails.md) | Read-only upstream and which folders, workspace-only writes, no network or LLM, job limits, fields allowed in logs |

## Run it

Run the agents before it first, or run the whole pipeline from `../run_pipeline.py`.

```bash
python3 classify_agent.py
```

```bash
python3 classify_agent.py --dry-run
```

```bash
python3 classify_agent.py --review
```

```bash
python3 classify_agent.py --verify-audit
```

```bash
python3 classify_agent.py --resolve "<subject>" --decision accept --reviewer <ID>
```

```bash
python3 classify_agent.py --retag "<unit_id>" --intent RX.PA.INFO --audience advocate --reviewer <ID>
```

`--retag` records a person's tag correction (Governance › Correct tags). The intent must be in the taxonomy and the audience can only narrow from what the source allows. The next run re-tags the document, and an open review case for the unit refreshes to show the corrected tags.

## Result on the sample data

| | |
|---|---|
| Units tagged | 72: 44 articles, 15 guided tasks, 13 verbatim scripts |
| Held: low confidence → author | 5 (genuinely ambiguous, e.g. a "Do not" list, an appeal letter template) |
| Held: applicability unconfirmed → author | 3, including FAQ-203 ($1,500 dental, Gold only, no plan named) |
| Audience | member / advocate from the source; runbooks and Knowledge Ops pages internal; no Confluence page widened to member |

## Workspace (output)

| Path | Contents |
|---|---|
| `tagged/<source>/<item>/<hash>.json` | This agent's result for each document (PHI-free) |
| `events/outbox.jsonl` | `units.tagged`, `unit.held` events for the next agent |
| `tasks/human_tasks.jsonl` | Hand-offs, with the role from `constitution.md` |
| `knowledge_store/` | What was processed at which version; holds; reviewer decisions |
| `reports/` | Run reports |
| `audit/audit.jsonl` | Append-only, hash-chained decision log |

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Each run builds the real upstream chain (ingest → PHI → … → this agent) in a temporary folder, then checks this agent's behaviour on the planted scenarios and its boundaries:
- it won't start without each boundary file, or with LLM calls enabled;
- unlisted skills are refused;
- it can't read the raw zone, another agent's zone than the one before it, or anything outside the storage layer;
- writes outside the workspace and log records with content are refused;
- the upstream zone in the storage layer is unchanged after a run, and the run is published to the storage layer;
- a dry run writes nothing;
- the audit chain verifies;
- a second run finds everything unchanged.

---

*Prepared by Vivek Polisetty.*
