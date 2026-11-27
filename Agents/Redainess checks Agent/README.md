# Readiness checks agent

Agent 6 / Job 6 (`readiness`) from page 2 of the production design: **Only current, complete units move on.**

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
Classify and tag Agent ──units.tagged──▶ Redainess checks Agent ──units.ready──▶ Embed and index agent
```

- **Reads** from the [storage layer](../../Storage%20Layer/README.md): `units.tagged` events on the event bus, and documents in the `tagged` zone.
- **Writes** its local working copy in `workspace/`, then publishes the run into the storage layer: the `ready` zone, its events, tasks, audit records, run report and its results in the shared stores (freshness, review dates and Ready status per unit in the knowledge store).
- **Next agent**: [Embed and index agent](../Embed%20and%20index%20agent/README.md), which consumes this agent's events from the bus.
- Same design as every other agent: three boundary files enforced in code, holds and human tasks, reviewer decisions by ID, an append-only hash-chained audit log, and events that carry IDs, counts and pointers only.

## What it does

Check every tagged unit: label its **freshness** from the review, valid-to and effective dates (Current, Due soon, Expired, No date, or Scheduled for a future effective date); detect **drift** against the last Ready version; and run the **readiness checklist**: PHI clean, not a duplicate, date valid, tags set, source of record, EN/ES parity and complete. Only Ready units move on.

## Boundaries

| File | Defines |
|---|---|
| [constitution.md](constitution.md) | Mission, principles, what it decides alone, hand-offs (`not_ready` → content owner), allowed reviewer decisions, what it must never do |
| [skills.md](skills.md) | The 16 skills it may use, and the stand-in for each model in the design |
| [guardrails.md](guardrails.md) | Read-only upstream and which folders, workspace-only writes, no network or LLM, job limits, fields allowed in logs |

## Run it

Run the agents before it first, or run the whole pipeline from `../run_pipeline.py`.

```bash
python3 readiness_agent.py
```

```bash
python3 readiness_agent.py --dry-run
```

```bash
python3 readiness_agent.py --review
```

```bash
python3 readiness_agent.py --verify-audit
```

```bash
python3 readiness_agent.py --resolve "<subject>" --decision recertify --reviewer <ID>
```

## Result on the sample data

| | |
|---|---|
| Ready | 56 units |
| Not ready → owner | 16 documents: undated pages, 3 expired (vaccines, early-refill, PA escalation), Spanish parity failures |
| Freshness | current 15 · due soon 23 · scheduled (effective 1 Jan 2027) 22 · expired 3 · no date 9 |
| Re-certification | an owner's `recertify` decision makes an undated document ready on the next run |

## Workspace (output)

| Path | Contents |
|---|---|
| `ready/<source>/<item>/<hash>.json` | This agent's result for each document (PHI-free) |
| `events/outbox.jsonl` | `units.ready`, `doc.held` events for the next agent |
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
