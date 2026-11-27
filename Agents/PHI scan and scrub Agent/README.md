# PHI scan & scrub agent

Agent 2 / Job 2 (`phi`) from page 2 of the production design: the **Privacy agent**. Its goal is that no PHI leaves this stage.

**Nothing to install.** Standard-library Python 3.9 or later. No network calls and no LLM in this prototype.

<!-- contents -->
**Contents**

- [How it relates to the ingest agent](#how-it-relates-to-the-ingest-agent)
- [Boundaries](#boundaries)
- [How it decides](#how-it-decides)
- [Run it](#run-it)
- [Result on the sample data](#result-on-the-sample-data)
- [Workspace (output)](#workspace-output)
- [Tests](#tests)

<!-- /contents -->

## How it relates to the ingest agent

It follows the same design as the [Ingest Agent](../Ingest%20Agent/README.md): the same three boundary files enforced in code, the same workspace layout, the same hash-chained audit log, and logs that hold IDs and counts only. The two agents talk only through events and pointers, as the event bus does in Step 3 of the design:

```
Data Sources ──▶ Ingest Agent ──doc.normalized──▶ PHI scan & scrub Agent ──doc.scrubbed──▶ Language Agent (job 3)
                  workspace/normalized              workspace/scrubbed
                  (restricted: may hold PHI)        (PHI-free)
```

- **Reads** from the [storage layer](../../Storage%20Layer/README.md): `doc.normalized` events on the event bus, and documents in the restricted `normalized` zone. It is refused the `raw` zone, by its own guardrails and by the storage policy.
- **Writes** its local working copy in `workspace/`, then publishes the run into the storage layer: the `scrubbed` zone (PHI-free), its events, tasks, audit records, run report and document status.
- **Ignores** the ingest agent's other events: `doc.quarantined` and `doc.retire_requested` aren't its job.
- **Order matters:** run the ingest agent first.
- **Next agent:** the [Language Agent](../Language%20Agent/README.md) consumes `doc.scrubbed` from the bus and reads the `scrubbed` zone.

## Boundaries

| File | Defines |
|---|---|
| [constitution.md](constitution.md) | Mission, principles, what it decides alone (mask high-confidence PHI), hand-offs (privacy reviewer, Knowledge Ops), the reviewer's allowed decisions, what it must never do |
| [skills.md](skills.md) | The tools named in the design (`presidio.scan`, `deid_ner`, `llm_context_check`, `mask`, `quarantine`) and their standard-library versions here |
| [guardrails.md](guardrails.md) | Read-only upstream, which zones it may read, what counts as PHI, the 0.85 confidence threshold, block on anything left after masking, mask tokens, fields allowed in logs |

## How it decides

1. **Scan:**
   - pattern recognisers for member IDs, SSNs, dates of birth, phone numbers, emails and street addresses;
   - a name recogniser that uses cues such as "member …", "caller …", "Mrs. …", or a name just before "Member ID".
2. **Context check:** in a sentence with a strong identifier, linked names, phone numbers, dates and places become high-confidence. Dates with no person attached are not PHI. This step stands in for the design's LLM context pass, which in production would go through the BAA-covered Kong AI Gateway.
3. **Decide:**
   - Everything at or above **0.85** is masked with a typed token: `[NAME]`, `[MEMBER_ID]`, `[DOB]`, `[DATE]`, `[PHONE]`, `[SSN]`, `[LOCATION]`.
   - Anything below 0.85 **holds the whole document** for a privacy reviewer.
4. **Residual scan:** the masked text is scanned again, and anything found blocks the document.

**Not masked:**
- merge fields such as `{{MemberName}}` and `[first name]`;
- "Member Services" and "Member ID" as labels;
- 911, 988, TTY 711 and phone extensions;
- prices;
- approval dates;
- staff named as owners.

## Run it

From this folder, after running the ingest agent:

```bash
python3 phi_agent.py --dry-run
```

```bash
python3 phi_agent.py
```

```bash
python3 phi_agent.py --review
```

```bash
python3 phi_agent.py --resolve "Confluence:CCOPS/880156" --decision mask --reviewer PRIV-07
```

```bash
python3 phi_agent.py --verify-audit
```

- `--dry-run` shows what would happen and writes nothing.
- With no options, it processes new `doc.normalized` events. Versions it has already handled are skipped.
- `--review` is the privacy reviewer's view of held documents. It shows the uncertain values **on screen only**; they are never written to a file.
- `--resolve` records the reviewer's decision: `mask` masks the uncertain findings too, and `not_phi` releases them unchanged. The reviewer is recorded by ID, not name, and the next run applies the decision.
- `--verify-audit` checks the audit log's hash chain.

## Result on the sample data

| Outcome | Count |
|---|---|
| Scrubbed | 47 (5 contain masked PHI: `KB0010101`, `KB0020202`, `UM-12`, `SOP-102`, and after review `FAQ-202`) |
| Held for the privacy reviewer | 1: `FAQ-202`, "Mrs. Alvarez in Tucson" (a surname and a city, no member ID) |
| Ignored upstream events | 3 `doc.quarantined`, 2 `doc.retire_requested` |

After the reviewer records a decision, `FAQ-202` is scrubbed too, and the next run finds all 48 unchanged.

## Workspace (output)

| Path | Contents |
|---|---|
| `scrubbed/<source>/<item>/` | `<hash>.md` masked Markdown and `<hash>.json`: metadata, sections with PHI counts per section, and a `phi_report` with counts by type, never values. **PHI-free: the only zone later jobs read.** |
| `held/` | One note per held document: reason, counts by type, task ID |
| `knowledge_store/items.json` | Status and version per item; `review_decisions.json` holds reviewer decisions |
| `events/outbox.jsonl` | `doc.scrubbed` / `doc.held` / `doc.quarantined`, with counts and pointers only |
| `tasks/human_tasks.jsonl` | Hand-offs to the privacy reviewer or Knowledge Ops |
| `reports/run-*.json`, `audit/audit.jsonl` | Run counts, and the append-only, hash-chained decision log |

## Tests

```bash
python3 -m unittest discover -s tests -v
```

22 tests. Each run first runs the real ingest agent into a temporary folder, so the hand-off between the two agents is tested end to end:
- all 48 normalised documents are scrubbed or held;
- none of the 14 planted PHI values appears in any file the agent writes;
- masks are typed and in the right place, with no over-masking;
- logs hold counts, not values;
- the ingest workspace is unchanged after a run;
- the reviewer sees values on screen only, must be recorded by ID, and their decision releases the held document;
- the audit chain verifies;
- the detector unit tests pass;
- the boundaries hold:
  - it won't start without each boundary file, with LLM calls enabled, with an invalid threshold, or without an upstream workspace;
  - it can't read the raw zone or `Data Sources`, or write outside its workspace;
  - log records with value fields are refused;
  - unlisted skills are refused;
  - a dry run writes nothing;
  - no network modules are loaded.

---

*Prepared by Vivek Polisetty.*
