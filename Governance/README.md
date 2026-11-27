# Governance (Step 4)

The governance layer from Step 4 of the production design: **AI prepares the evidence, people decide.**

**Nothing to install.** Standard-library Python 3.9 or later. The governance agent makes no network calls and uses no LLM. The case summary is a labelled template built from the agents' evidence.

<!-- contents -->
**Contents**

- [Where it sits](#where-it-sits)
- [The jobs it performs](#the-jobs-it-performs)
- [Run it](#run-it)
- [For the web UI (to be built later)](#for-the-web-ui-to-be-built-later)
- [Tests](#tests)

<!-- /contents -->

## Where it sits

```
Embed and index agent ──units.indexed_staging──▶ Governance agent ──governance.approved──▶ Embed and index agent --promote ──▶ serving
Ingest agent ──────────doc.retire_requested────▶       │    ▲     ──governance.retire_approved──▶ removed from the index
                                                       ▼    │
                                         ui_feed/ (JSON)    inbox/decisions.jsonl
                                               ▲                  ▲
                                               └── ui_api.py ─────┘   (local JSON API for the web UI, 127.0.0.1 only)
```

- **Reads** from the [storage layer](../Storage%20Layer/README.md):
  - indexing, readiness and ingest events from the bus;
  - Ready documents from the `ready` zone;
  - unit tags and readiness from the knowledge store;
  - where-used links from the graph;
  - a retrieval preview from the keyword index.

  It reads only PHI-free zones.
- **Writes** the storage layer's `governance` zone (review packages), `governance.*` events, approval status on each unit, tasks, and audit records.
- **People decide** through the inbox. Decisions come from the web API (`ui_api.py`) or the command line (`decide`), and the governance agent validates and applies them under its own guardrails.

## The jobs it performs

| # | Job (design, Step 4) | What happens here |
|---|---|---|
| 1 | Assemble review package | One case per Ready unit and version, containing: the exact text that will go live, with its hash; a diff and number changes against the last approved version; the source link and owner; the readiness, dedupe, language and classification evidence; where used (same intent, must-read disclaimers, merged duplicates); a retrieval preview; and a **template summary**, labelled as not AI-generated. A newer version supersedes an open case. |
| 2 | Route and assign | Gates come from the routing matrix in [guardrails.md](guardrails.md). Each gate is assigned to the least-loaded person with the role who isn't an author or editor of the document. Priority, a due date (2 business days) and a task are set per gate. |
| 3–5 | Knowledge reviewer, Legal, Clinical | Decisions are approve, request changes, reject or escalate. The rules: gate order (reviewer first); role check; maker ≠ checker; one person per case; a reason code for reject and request changes; **re-authentication to sign** for Legal and Clinical; and the **input guard** on comments. |
| 6 | Decide and publish | When every gate is approved, it publishes `governance.approved`, with a future effective date making it **scheduled**. `index_agent.py --promote` moves it to serving only once the storage layer finds that event and the publish date has arrived. Retirement: reviewer, then content owner, then `governance.retire_approved`, then removal from the index. |
| 7 | Audit and evidence | Every case, decision, refusal, signature and ticket goes into the agent's hash-chained audit log and the storage layer's append-only audit log. |
| 8 | Fix at the source | "Request changes" opens a **correction ticket** (`workspace/tickets/tickets.jsonl`) for the source owner. It records the source system, item, link, the version that was pulled, the reason code, the requested change, a due date, and who asked. |
| — | Due dates | An overdue gate opens one escalation task for Knowledge Ops. |

The boundary files: [constitution.md](constitution.md) (mission, principles, hand-offs), [skills.md](skills.md) (the 20 skills it may use), [guardrails.md](guardrails.md) (the routing matrix, decision rules, reason codes and input guard). [roster.json](roster.json) lists the fictional reviewers and their roles.

## Run it

The whole pipeline, including governance and promote, from the `Prototype` folder:

```bash
python3 run_prototype.py --fresh
```

Governance on its own, from this folder:

```bash
python3 governance_agent.py
```

```bash
python3 governance_agent.py queue --user U-KR1
```

```bash
python3 governance_agent.py show GC-xxxxxxxx
```

```bash
python3 governance_agent.py decide GC-xxxxxxxx --gate knowledge_reviewer --user U-KR1 --decision approve
```

```bash
python3 governance_agent.py decide GC-xxxxxxxx --gate legal --user U-LG2 --decision approve --reauth
```

```bash
python3 governance_agent.py decide GC-xxxxxxxx --gate knowledge_reviewer --user U-KR1 --decision request_changes --reason-code out_of_date --comment "Superseded by the 2027 table"
```

```bash
python3 governance_agent.py dashboard
```

Then promote what's approved, from `../Agents/Embed and index agent`:

```bash
python3 index_agent.py --promote
```

- With no command, the agent processes new events and inbox decisions, escalates overdue gates, and refreshes `ui_feed/`.
- `queue` shows open cases, optionally for one role (`--role legal`) or one user.
- `show` displays a case: what will go live, the evidence, and the gates.
- `decide` records a decision. Legal and Clinical approvals need `--reauth`.
- `verify-audit` checks the agent's audit chain.

## For the web UI (to be built later)

The agent **pushes** a UI-ready feed to `ui_feed/` on every run:

| File | Contents |
|---|---|
| `queue.json` | Every case: status, priority, gates (status, assignee, due date), overdue flag, publish date |
| `cases/<case_id>.json` | The full review package and decision history |
| `dashboard.json` | Cases by status, pending by gate, overdue, median hours to approve, rejections by reason, scheduled publishes |
| `roster.json` | Users and roles, for a sign-in picker |
| `decision_contract.json` | The fields a decision needs |
| `decision_results.json` | Recent decisions: accepted, or refused with the reason |
| `meta.json` | Feed version, as-of date, case count |

`ui_api.py` serves the same feed as a local JSON API and accepts decisions. It listens on `127.0.0.1:8765` only, and allows browser calls from `localhost` origins. Start it from the `Prototype` folder:

```bash
python3 run_prototype.py --api
```

| Method | Path | |
|---|---|---|
| GET | `/api` | Index of endpoints |
| GET | `/api/queue?role=&user=` | Review queue |
| GET | `/api/cases/<case_id>` | Review package |
| GET | `/api/dashboard`, `/api/roster`, `/api/meta`, `/api/decision_contract`, `/api/decision_results` | Feed files |
| POST | `/api/decisions` | `{case_id, gate, user_id, decision, reason_code?, comment?, reauth?}` |

How a decision is handled:
- The API checks the request's shape and runs the input guard. A comment that looks like PHI gets **422**.
- A valid decision is appended to the inbox, then the governance agent runs **as a separate process** to apply it. The response includes whether it was accepted, or why it was refused.
- The agent itself never loads networking code; its guardrails forbid it.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

14 tests. They run the real pipeline into a temporary storage layer, then check:
- cases are opened for every Ready unit and retirement;
- the routing matrix;
- the contents of the review package;
- gate order, roles, signatures, reason codes and the input guard;
- maker ≠ checker, and one person per case;
- a scheduled approval promotes only on its publish date, then the case shows as published;
- correction tickets;
- retirement removes the document from the index;
- overdue gates escalate once;
- the UI feed is complete and PHI-free;
- the API handlers;
- storage access limits;
- the boundary files;
- the real API server on localhost (run last, because it loads networking modules).

---

*Prepared by Vivek Polisetty.*
