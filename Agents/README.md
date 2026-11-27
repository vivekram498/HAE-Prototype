# Knowledge pipeline agents (Steps 2 and 3 of the production design)

Seven agents, one per pipeline job, plus an orchestrator that runs them in order. **Nothing to install:** standard-library Python 3.9 or later. No network calls and no LLM: wherever the design names a model, each agent uses a deterministic stand-in, listed in its `skills.md`.

<!-- contents -->
**Contents**

- [How they relate](#how-they-relate)
- [Run the whole pipeline](#run-the-whole-pipeline)
- [Result on the sample data (fresh run)](#result-on-the-sample-data-fresh-run)

<!-- /contents -->

## How they relate

```
Data Sources (ServiceNow · SharePoint · Confluence, read-only)
   │
   ▼
1 Ingest Agent ───────────── doc.normalized ──────────▶ 2 PHI scan and scrub Agent
   raw/ + normalized/ (may hold PHI)                       scrubbed/ (PHI-free from here on)
                                                              │ doc.scrubbed
                                                              ▼
5 Classify and tag Agent ◀── units.deduped ── 4 Remove Duplicates Agent ◀── doc.language_checked ── 3 Language Agent
   tagged/                                       units/                                              language/
   │ units.tagged
   ▼
6 Redainess checks Agent ── units.ready ──▶ 7 Embed and index agent ── units.indexed_staging ──▶ Governance (Step 4)
                                              ▲ --promote (serving) ◀── governance.approved ──┘
   ready/                                    index/staging/ (never served)
```

Each agent follows the same design rules:

- **Everything goes through the [storage layer](../Storage%20Layer/README.md).** Each agent consumes the previous agent's events from the storage event bus, reads the documents they point to from the previous agent's zone, and publishes its own zone, events, tasks, audit records and results back. No agent reads another agent's folder. Access is checked twice: by the agent's guardrails and by `storage_policy.md`. Events carry IDs, counts and pointers, never content.
- **Three boundary files, enforced in code.** Each agent's `constitution.md`, `skills.md` and `guardrails.md` hold a JSON policy block. The agent refuses to start without all three, and checks every read, write, skill call and log record against them.
- **Hand-offs to people.** Uncertain items are held for a named role (the human task queue in the design). Each agent offers `--review` to see what's held and `--resolve <subject> --decision … --reviewer <ID>` to answer. The next run applies the decision, and the change flows on to the agents downstream.
- **Evidence.** Every agent keeps an append-only, hash-chained audit log (`--verify-audit`) and skips work it has already done at the same version.
- **Independently deployable.** Jobs 3–7 each carry their own copy of the shared `agentkit/` code. Ingest and PHI have their own libraries.

| # | Agent | Consumes | Emits | Hands off to |
|---|---|---|---|---|
| 1 | [Ingest Agent](Ingest%20Agent/README.md) | Data Sources | `doc.normalized` | content owner, security reviewer, knowledge reviewer |
| 2 | [PHI scan and scrub Agent](PHI%20scan%20and%20scrub%20Agent/README.md) | `doc.normalized` | `doc.scrubbed` | privacy reviewer |
| 3 | [Language Agent](Language%20Agent/README.md) | `doc.scrubbed` | `doc.language_checked` | translation reviewer, Legal |
| 4 | [Remove Duplicates Agent](Remove%20Duplicates%20Agent/README.md) | `doc.language_checked` | `units.deduped` | knowledge reviewer, content owner |
| 5 | [Classify and tag Agent](Classify%20and%20tag%20Agent/README.md) | `units.deduped` | `units.tagged` | author |
| 6 | [Redainess checks Agent](Redainess%20checks%20Agent/README.md) | `units.tagged` | `units.ready` | content owner |
| 7 | [Embed and index agent](Embed%20and%20index%20agent/README.md) | `units.ready` | `units.indexed_staging` | Knowledge Ops |

## Run the whole pipeline

From this folder:

```bash
python3 run_pipeline.py --fresh
```

```bash
python3 run_pipeline.py
```

```bash
python3 run_pipeline.py --status
```

```bash
python3 run_pipeline.py --test
```

- `--fresh` deletes every agent's workspace and the storage layer's data (generated output only) and runs from scratch.
- With no options, it runs every agent once. Each one processes only new or changed items.
- `--status` shows the human task queue (from the storage layer's knowledge store), holds, and a storage summary.
- `--test` runs the storage layer's and every agent's test suite: 227 tests in total, including the storage layer, governance, the Answer Engine, the web UI and the launchers.

`run_pipeline.py` is the **orchestrator** from Step 3. It runs the seven agents, then [Governance](../Governance/README.md) and `--promote`. It fixes the order, stops if an agent fails (a bad *document* is quarantined inside its agent, and the run continues), and collects every agent's hand-offs into one view. It doesn't do any agent's work itself.

## Result on the sample data (fresh run)

| Stage | Outcome |
|---|---|
| 1 Ingest | 48 normalised · 2 quarantined for injection · 1 corrupt file quarantined · 2 retire requests · 3 skipped (draft, restricted) |
| 2 PHI | 47 scrubbed (all planted PHI masked) · 1 held for the privacy reviewer (FAQ-202) |
| 3 Language | 47 checked · 1 facts-differ task · 4 missing-Spanish-verbatim tasks for Legal |
| 4 Remove Duplicates | 80 unique units · 3 exact duplicates merged · 3 conflicts of authority · 4 near-duplicates held |
| 5 Classify and tag | 72 units tagged (44 articles, 15 guided tasks, 13 verbatim) · 8 held for the author |
| 6 Readiness | 56 units Ready · 16 documents not ready (expired, undated, Spanish parity) |
| 7 Embed and index | 23 documents in the staging index · golden-set recall@5 0.938 |
| 8 Governance | 58 review cases (56 units, 2 retirements), each routed to its gates · people decide through the CLI or the local API |
| 9 Promote | Only units with `governance.approved` (and a publish date that has arrived) move to serving |

The whole run takes about 4 seconds. After a person resolves a hold (for example the PHI reviewer releasing FAQ-202), the next run carries that one document through every downstream agent, and everything else is reported unchanged.

---

*Prepared by Vivek Polisetty.*
