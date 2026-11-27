# Ingest agent

Agent 1 / Job 1 (`ingest`) from page 2 of the production design. It reads ServiceNow, SharePoint and Confluence items from `../../Data Sources` (read-only), keeps an untouched copy of each original (raw zone), writes clean sectioned Markdown (normalised zone), and emits `doc.normalized` for the next job, PHI scan & scrub.

**Storage layer:** at the end of each run the agent publishes into the [storage layer](../../Storage%20Layer/README.md): raw and normalised objects (restricted zones), its events on the bus, tasks, audit records, run report and document records. Use `--no-storage` to skip publishing.

**Next job:** the [PHI scan & scrub agent](../PHI%20scan%20and%20scrub%20Agent/README.md) consumes `doc.normalized` from the bus and reads the `normalized` zone. It is refused the `raw` zone.

**Nothing to install.** Standard-library Python 3.9 or later. No network calls and no LLM: ingestion runs before the PHI scrub, so no model may see the text yet.

<!-- contents -->
**Contents**

- [Boundaries](#boundaries)
- [Run it](#run-it)
- [What it does with each item](#what-it-does-with-each-item)
- [Workspace (output)](#workspace-output)
- [Tests](#tests)

<!-- /contents -->

## Boundaries

The agent loads three files at start-up and **refuses to run** if any is missing or its JSON policy block is invalid. Every read, write, skill call and log record is checked against them in code (`ingestlib/boundary.py`).

| File | Defines |
|---|---|
| [constitution.md](constitution.md) | Mission, principles, what it decides alone, who it hands off to, what it must never do |
| [skills.md](skills.md) | The only tools it may use, and the formats it can parse |
| [guardrails.md](guardrails.md) | Read-only sources, workspace-only writes, no network or LLM, restricted-item rules, source states, injection patterns, circuit breaker, which fields logs may contain |

## Run it

From this folder:

```bash
python3 ingest_agent.py --dry-run
```

```bash
python3 ingest_agent.py --mode backfill
```

```bash
python3 ingest_agent.py
```

```bash
python3 ingest_agent.py --verify-audit
```

- `--dry-run` shows what would happen and writes nothing, not even the audit log.
- `--mode backfill` is the first run or a rebuild: it re-processes everything.
- With no options it does a **delta** run: only new or changed items, by content hash.
- `--verify-audit` checks the audit log's hash chain.
- Scope options: `--source ServiceNow|SharePoint|Confluence` (repeatable) and `--item KB0010101`.

## What it does with each item

| Source says / agent finds | Outcome |
|---|---|
| Published (ServiceNow `published`, SharePoint `Published`, Confluence `current`) | Fetch → raw copy → parse → sections → normalised Markdown + JSON → `doc.normalized` |
| Unchanged since the last run (same content hash) | Skipped (`unchanged`) |
| `draft` | Skipped |
| `retired` / `superseded`, or gone from the source | `doc.retire_requested` + task for the knowledge reviewer (nothing is deleted) |
| Readers only in a denied group (e.g. Legal) or Confluence read restrictions | Skipped **before** fetching: bytes are never read |
| File can't be parsed | Quarantined + task for the content owner |
| Text that looks like instructions to an AI (including hidden text and HTML comments) | Quarantined + task for the security reviewer |

Parsers (no installs): HTML, Confluence storage XHTML (info/warning/note panels, expand sections, task lists), Word `.docx`, PDF text, Excel `.xlsx` (one section per sheet), CSV.

## Workspace (output)

Everything is written under `workspace/`, never anywhere else.

| Path | Contents |
|---|---|
| `raw/<source>/<item>/` | Original bytes + source metadata, named by content hash. **Restricted: may contain PHI.** |
| `normalized/<source>/<item>/` | `<hash>.md` sectioned Markdown and `<hash>.json` (metadata, sections with IDs and hashes, signals). **Restricted until job 2.** |
| `knowledge_store/items.json` | Status, version hash and pointers per item, so delta runs can skip unchanged items |
| `events/outbox.jsonl` | `doc.normalized`, `doc.quarantined`, `doc.retire_requested`: IDs, hashes and pointers only |
| `tasks/human_tasks.jsonl` | Hand-offs, with the role from `constitution.md` |
| `quarantine/` | One note per quarantined item: reason and pointer only |
| `reports/run-*.json` | Counts and item IDs per outcome |
| `audit/audit.jsonl` | Append-only, hash-chained log of every decision |

The agent removes markup, hidden text, HTML comments and PDF page footers from the normalised copy, but never silently: each removal is counted in the document's `signals`, and the raw copy keeps the original. PHI in the source (for example the editor note in `KB0010101`) is left in place for job 2 to scrub. Both zones are marked restricted for that reason.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

25 tests, each run against a temporary workspace:
- every one of the 56 sample documents gets an outcome, and each planted scenario lands where it should;
- Word, PDF, Excel and Confluence parsing quality;
- events, reports, tasks and the audit log contain no content or PHI;
- the audit chain verifies and detects tampering;
- `Data Sources` is byte-for-byte unchanged after a run;
- a second delta run skips everything;
- the boundaries hold:
  - it won't start without each boundary file, or with LLM calls enabled;
  - unlisted skills are refused, and removing a skill from `skills.md` blocks it;
  - writes outside the workspace and reads outside `Data Sources` are refused;
  - log records with content fields are refused;
  - no network modules are loaded;
  - a dry run writes nothing.

---

*Prepared by Vivek Polisetty.*
