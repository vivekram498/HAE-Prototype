# Language agent

Agent 3 / Job 3 (`language`) from page 2 of the production design: **Every item labelled EN / ES, paired, gaps reported.**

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
PHI scan and scrub Agent ──doc.scrubbed──▶ Language Agent ──doc.language_checked──▶ Remove Duplicates Agent
```

- **Reads** from the [storage layer](../../Storage%20Layer/README.md): `doc.scrubbed` events on the event bus, and documents in the `scrubbed` zone.
- **Writes** its local working copy in `workspace/`, then publishes the run into the storage layer: the `language` zone, its events, tasks, audit records, run report and its results in the shared stores (document status and the translation graph).
- **Next agent**: [Remove Duplicates Agent](../Remove%20Duplicates%20Agent/README.md), which consumes this agent's events from the bus.
- Same design as every other agent: three boundary files enforced in code, holds and human tasks, reviewer decisions by ID, an append-only hash-chained audit log, and events that carry IDs, counts and pointers only.

## What it does

Label every section of every scrubbed document English, Spanish or mixed; pair each Spanish section with its English counterpart (inside a document and across twin documents such as `KB0010101` and `KB0010101_es`); check that each pair says the same thing in numbers; and publish a parity report that ranks missing Spanish verbatim first.

## Boundaries

| File | Defines |
|---|---|
| [constitution.md](constitution.md) | Mission, principles, what it decides alone, hand-offs (`facts_differ` → translation reviewer, `missing_es_verbatim` → legal), allowed reviewer decisions, what it must never do |
| [skills.md](skills.md) | The 16 skills it may use, and the stand-in for each model in the design |
| [guardrails.md](guardrails.md) | Read-only upstream and which folders, workspace-only writes, no network or LLM, job limits, fields allowed in logs |

## Run it

Run the agents before it first, or run the whole pipeline from `../run_pipeline.py`.

```bash
python3 language_agent.py
```

```bash
python3 language_agent.py --dry-run
```

```bash
python3 language_agent.py --review
```

```bash
python3 language_agent.py --verify-audit
```

## Result on the sample data

| | |
|---|---|
| Documents language-checked | 47 (48 after the privacy reviewer releases FAQ-202) |
| Facts differ → translation reviewer | 1: `KB0010101` English vs its Spanish twin (the Spanish omits the Tier 5 row) |
| Missing Spanish verbatim → Legal | 4: identity verification, appeal rights, appeal letter template, call-recording disclosure |
| Spanish summaries checked as summaries | Coverage summary and annual notice: their facts all appear in the English, so no task |

## Workspace (output)

| Path | Contents |
|---|---|
| `language/<source>/<item>/<hash>.json` | This agent's result for each document (PHI-free) |
| `events/outbox.jsonl` | `doc.language_checked` events for the next agent |
| `tasks/human_tasks.jsonl` | Hand-offs, with the role from `constitution.md` |
| `knowledge_store/` | What was processed at which version; holds; reviewer decisions |
| `reports/` | Run reports and `parity_report.md` |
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
