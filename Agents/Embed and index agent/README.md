# Embed and index agent

Agent 7 / Job 7 (`embed-index`) from page 2 of the production design: **Searchable in staging; served only after approval.**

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
Redainess checks Agent ──units.ready──▶ Embed and index agent ──units.indexed_staging──▶ Governance (Step 4) ──governance.approved──▶ --promote to serving
```

- **Reads** from the [storage layer](../../Storage%20Layer/README.md): `units.ready` events on the event bus, and documents in the `ready` zone.
- **Writes** its local working copy in `workspace/`, then publishes the run into the storage layer: the `manifests` zone, its events, tasks, audit records, run report and its results in the shared stores (vectors and the keyword index (staging only), indexed units, answer-cache purge).
- **Next agent**: [Governance](../../Governance/README.md) (Step 4), whose `governance.approved` events `--promote` acts on, which consumes this agent's events from the bus.
- Same design as every other agent: three boundary files enforced in code, holds and human tasks, reviewer decisions by ID, an append-only hash-chained audit log, and events that carry IDs, counts and pointers only.

## What it does

Chunk every Ready unit (tables and verbatim lines kept whole, a context header added), add likely questions, embed it and upsert it into the **staging** index (vectors + BM25 keyword search). Then re-run the golden questions and block the release if recall drops. Moving to the **serving** index needs a `governance.approved` event.

## Boundaries

| File | Defines |
|---|---|
| [constitution.md](constitution.md) | Mission, principles, what it decides alone, hand-offs (`recall_drop` → knowledge ops), allowed reviewer decisions, what it must never do |
| [skills.md](skills.md) | The 18 skills it may use, and the stand-in for each model in the design |
| [guardrails.md](guardrails.md) | Read-only upstream and which folders, workspace-only writes, no network or LLM, job limits, fields allowed in logs |

## Run it

Run the agents before it first, or run the whole pipeline from `../run_pipeline.py`.

```bash
python3 index_agent.py
```

```bash
python3 index_agent.py --dry-run
```

```bash
python3 index_agent.py --review
```

```bash
python3 index_agent.py --verify-audit
```

```bash
python3 index_agent.py --resolve "<subject>" --decision accept_recall --reviewer <ID>
```

```bash
python3 index_agent.py --search "How much does a Tier 2 generic cost?"
```

```bash
python3 index_agent.py --promote
```

## Result on the sample data

| | |
|---|---|
| Documents indexed into staging | 23 (only units that passed readiness) |
| Golden-set recall@5 | 0.938 over the 16 answerable questions; coverage 0.762 (5 intents have nothing ready yet) |
| Promote to serving | `--promote` after governance approves; scheduled approvals wait for their publish date |
| Recall gate | a drop of more than 0.05 versus the last release blocks the release and goes to Knowledge Ops |

## Workspace (output)

| Path | Contents |
|---|---|
| `manifests/<source>/<item>/<hash>.json` | This agent's result for each document (PHI-free) |
| `events/outbox.jsonl` | `units.indexed_staging` events for the next agent |
| `tasks/human_tasks.jsonl` | Hand-offs, with the role from `constitution.md` |
| `knowledge_store/` | What was processed at which version; holds; reviewer decisions; last release recall |
| `reports/` | Run reports and `recall-*.json` |
| `audit/audit.jsonl` | Append-only, hash-chained decision log |
| `index/staging/chunks.json` | The staging index: chunks, vectors, metadata (never served) |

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
