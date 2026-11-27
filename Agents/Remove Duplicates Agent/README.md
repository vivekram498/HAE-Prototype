# Remove Duplicates agent

Agent 4 / Job 4 (`dedupe`) from page 2 of the production design: **One copy of each piece of knowledge.**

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
Language Agent ──doc.language_checked──▶ Remove Duplicates Agent ──units.deduped──▶ Classify and tag Agent
```

- **Reads** from the [storage layer](../../Storage%20Layer/README.md): `doc.language_checked` events on the event bus, and documents in the `language` zone.
- **Writes** its local working copy in `workspace/`, then publishes the run into the storage layer: the `units` zone, its events, tasks, audit records, run report and its results in the shared stores (units in the knowledge store; merge, near-duplicate and conflict edges in the graph).
- **Next agent**: [Classify and tag Agent](../Classify%20and%20tag%20Agent/README.md), which consumes this agent's events from the bus.
- Same design as every other agent: three boundary files enforced in code, holds and human tasks, reviewer decisions by ID, an append-only hash-chained audit log, and events that carry IDs, counts and pointers only.

## What it does

Split each document into **units** (one per section with content) and keep exactly one copy of each piece of knowledge: merge exact duplicates (keeping provenance), hold near-duplicates for a reviewer, and hold conflicting facts for the content owner. SharePoint, the source of record for policy, is processed first, so its facts are the authority.

## Boundaries

| File | Defines |
|---|---|
| [constitution.md](constitution.md) | Mission, principles, what it decides alone, hand-offs (`near_duplicate` → knowledge reviewer, `conflict_of_authority` → content owner), allowed reviewer decisions, what it must never do |
| [skills.md](skills.md) | The 16 skills it may use, and the stand-in for each model in the design |
| [guardrails.md](guardrails.md) | Read-only upstream and which folders, workspace-only writes, no network or LLM, job limits, fields allowed in logs |

## Run it

Run the agents before it first, or run the whole pipeline from `../run_pipeline.py`.

```bash
python3 dedupe_agent.py
```

```bash
python3 dedupe_agent.py --dry-run
```

```bash
python3 dedupe_agent.py --review
```

```bash
python3 dedupe_agent.py --verify-audit
```

```bash
python3 dedupe_agent.py --resolve "<subject>" --decision keep --reviewer <ID>
```

## Result on the sample data

| | |
|---|---|
| Units created | about 90 from 47 documents (one per section with content) |
| Exact duplicates merged | 3: the vaccines FAQ into `KB0010104`, and both sheets of the 2026 copay table copy |
| Conflicts of authority → content owner | 3: FAQ-201 (2.5x, 7–10 days) and the 2023 grid (2.5x) vs the mail-order policy (2x, 5–7 days) |
| Near-duplicates → knowledge reviewer | 4, including the paraphrased disclaimer `KB0030304` and the 2026 disclaimer superseded by 2027 |
| Not duplicates, correctly | 2026 vs 2027 copay tables (different plan years), Gold vs Silver summaries (different plans), EN vs ES |

## Workspace (output)

| Path | Contents |
|---|---|
| `units/<source>/<item>/<hash>.json` | This agent's result for each document (PHI-free) |
| `events/outbox.jsonl` | `units.deduped`, `unit.held` events for the next agent |
| `tasks/human_tasks.jsonl` | Hand-offs, with the role from `constitution.md` |
| `knowledge_store/` | What was processed at which version; holds; reviewer decisions; fact authority and unit registry |
| `reports/` | Run reports and `merge_log.jsonl` |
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
