# Web UI

One local web page for the whole prototype: a guided demo, the customer channels, the human-in-the-loop queues, and admin. Standard-library Python 3.9+, plain HTML/CSS/JavaScript, no packages, no internet, no build step.

Double-click **Launch Prototype.command** (Mac) or **Launch Prototype.bat** (Windows) in the `Prototype` folder. You can also run:

```bash
python3 ../launch_prototype.py
```

The launcher starts the server on this computer only (127.0.0.1, port 8080 or the next free one) and opens your browser. It builds nothing: a first launch starts empty, and the ▶ Run Pipeline tab (step 1) builds the knowledge base from the raw files and approves the baseline library. `python3 run_prototype.py --fresh` does the same from a terminal.

**The launcher window is the CLI view.** It shows one line for everything the page sets off: answers and "I don't know" hand-offs, governance decisions (accepted or refused, and why), promotions to serving, tag corrections, source edits, pipeline runs and demo steps. Keep it open while you use the UI, and close it to stop.

**Browsers:** current Chrome, Edge, Firefox, Safari (14 or later), Opera or Brave. No framework and no newer-only syntax (a test checks every script). Very old browsers get a message instead of a blank page.

Pick who you are with the **Acting as** menu (top right). The 16 people in `users.json` are fictional, and each has the roles from the governance roster. Queues, buttons and permissions follow that choice. In production this would come from single sign-on.

<!-- contents -->
**Contents**

- [The baseline library](#the-baseline-library)
- [Tabs](#tabs)
- [Governance actions](#governance-actions)
  - [Example round trip (also step 15 of Run Pipeline)](#example-round-trip-also-step-15-of-run-pipeline)
- [Putting things back](#putting-things-back)
- [Files](#files)

<!-- /contents -->

## The baseline library

A clean build has nothing approved, so every channel would say "I don't know". `seed.py` plays the fictional team through the **real** components, so the prototype starts the way a running knowledge base would:

- content owners re-certify some expired or undated documents and authors confirm some tags (the agents' own `--resolve`), and the pipeline carries them on;
- reviewers, Legal and Clinical approve most review cases through the governance agent's inbox (gate order, maker-checker and re-authentication all apply), and approved units are promoted to serving;
- a curated set is **left for you**: cases at the reviewer gate, two at Legal, a crisis script at Clinical, one case sent back with "request changes" (a ticket), and every pipeline hold the team didn't settle;
- some sample customer questions run through the channels, one piece of feedback is recorded, and the golden-set evaluation runs, so the dashboard has data.

The launcher, **Admin › Pipeline › Rebuild from scratch + baseline** and `python3 run_prototype.py --fresh` all do this. Use **Rebuild empty** or `--fresh --empty` to start with nothing approved.

## Tabs

| Tab | Sub-tab | What you can do |
|---|---|---|
| **▶ Run Pipeline** (step 1) | | The trigger step: until it has run, every other tab shows a banner saying so. 17 steps from an empty system to answers on every channel, each running the real components with live output: raw files, the seven agents one by one (with a per-file flow table after each), review cases, an answer before and after approval, the team's queues, one answer on seven channels, "I don't know" handed to an advocate, Legal adding a missing disclaimer end to end, guardrails tried for real, and the dashboard. **Start pipeline** runs them in order; you can also step through or rerun one. |
| **Customer** | Member chat | A chat assistant. Answers show their source, version, approver, confidence and effective date, with feedback buttons. "I don't know" shows related approved topics and the advocate hand-off. The side panel explains why. |
| | All channels | Ask once and see all seven channel renderings side by side, with a check that they use the same unit and version. |
| | IVR / voice | A call: what the caller says, the spoken reply, the SSML, and playback with your browser's voice. |
| | SMS | A phone with the text thread, within the SMS character limit. |
| | Email | The member's email and the drafted reply. |
| | Member portal | A help center: search, the article with its citation, and "Was this helpful?". |
| | Other AI agents | The MCP-style tool call and the structured answer contract another agent receives. |
| **Governance** | My queue | Work for the role you pick. Each item opens with its evidence (content, tags, readiness checks, duplicates, Spanish parity, retrieval rank, where used, gates and history, discussion) and every action for it (below). |
| | Review cases | Every case by status, with its gates. Click one for the full package and history. |
| | Tickets | Correction tickets, knowledge-gap tickets and merge tickets, with their status. Authors and content owners work them here or in their queue. |
| | Advocate desktop | The hand-off queue (every "I don't know" from a customer channel), search of approved knowledge with the lines to read exactly, and the citation. Close a hand-off, or report a knowledge gap to the content owner. |
| | Activity | Decisions (accepted and refused), comments, tickets and hand-offs, newest first. |
| **Knowledge graph** | | The graph the agents build in the storage layer: knowledge bases, intents, must-read disclaimers, source documents and knowledge units, linked by "in knowledge base", "answers intent", "part of document", "must be read with", "Spanish version of", "near duplicate of", "merged into" and "conflicts with". Units are coloured by status (serving, scheduled, in review, held). Pan, zoom, drag nodes, search, filter by node or link type, and click a node to see its details and every connection. |
| **Admin** | Dashboard | Answer quality (golden-set accuracy, correct "I don't know", consistency, wrong-topic, policy abstentions), knowledge (documents, units, serving, scheduled, staging, freshness), usage (questions, answer rate, hand-offs, latency, cache), governance and safety (open cases, queues, tickets, PHI masked, input-guard blocks, audit chain), charts, and the golden set question by question. |
| | Pipeline | Run the pipeline, rebuild (with or without the baseline) or run all tests, with output streaming live. Below it, a CLI-style table shows **where every raw file is**, stage by stage (✔ done, ⏸ waiting for a person, ✖ quarantined, ◆ scheduled). Click a file to see its whole journey, event by event, including people's decisions. |
| | Performance | Answer Engine settings within the guardrails, the confidence-floor trade-off on the golden set, latency, and each agent's last run time. |
| | Cost & usage | Usage by channel, storage contents, and an illustrative LLM cost (the prototype itself makes no LLM calls). |
| | Reports | CSV downloads: answer log, task queue, decisions, tickets, units. IDs and scrubbed questions only. |
| | CLI | A terminal for the prototype's own tools (`prototype --status`, `storage search "…"`, `governance queue --role legal`, `answers ask "…" --channel sms`, `phi --review`, …) with history, Tab completion, quick commands and `help`. |

Everyone can view Admin. Running the pipeline, changing settings and the CLI need an **admin** or **knowledge ops** user, for example Robin Hale. The server enforces this.

**How the CLI is kept safe:** no shell (the line is split into arguments and run as `python <script> …`); only the prototype's scripts and their own options (path options, server options and `storage reset` are refused); decisions are always recorded as you; every command is logged (who, when, command, exit code, never the output) in `workspace/cli_history.jsonl`.

## Governance actions

On a review case:

| Action | What happens |
|---|---|
| **Approve** (Legal and Clinical: **Approve & sign**, with re-authentication) | The governance agent checks gate order, maker-checker and re-auth. When every gate is done, the unit is promoted to serving (or scheduled for its effective date) and the channels answer from it straight away. |
| **Request changes** / **Reject** | Needs a reason code. Request changes opens a correction ticket for the author. |
| **Escalate** | Adds Knowledge Ops; the gate stays pending. |
| **Edit content** | For ServiceNow and Confluence: you edit the source (simulated: the local `Data Sources` copy, with a backup), the version bumps, the pipeline picks it up and the new version becomes a new case. You are now an editor, so someone else must approve it. SharePoint files are Word/PDF/Excel, so there it becomes a **suggested edit** ticket. |
| **Merge into…** | Pick a similar unit. The case closes as a duplicate, and the author gets a ticket to fold in any facts only this unit has. |
| **Add verbatim** | English or Spanish wording that must be read exactly. Only Legal (or Clinical, for clinical wording) can supply it; AI never writes or translates it. It goes to the author as a ticket with the exact snippet. |
| **Correct tags** | Intent (from the taxonomy) and audience. The classify agent records the correction (`--retag`), the pipeline re-tags the unit and the open case refreshes with the corrected tags. Audience can only narrow from what the source allows. |
| **Comment** | Adds to the case's discussion for the author and the next reviewer. |

Pipeline holds have the owning agent's own decisions (keep / merge / drop, accept a tag suggestion, re-certify, mask / not PHI, accept a recall drop), plus **Correct tags**, **Fix at source (ticket)** and, for authors and content owners, **Edit at source**. A settled hold flows all the way on: the next agents pick the item up again (same source version) and a review case opens.

All comments, verbatim and edits pass the PHI input guard: a member ID, phone number or "Mr. Johnson" is refused.

### Example round trip (also step 15 of Run Pipeline)

1. Ask "How much is my over-the-counter allowance?" The engine says it doesn't know: the OTC answer needs Legal's "OTC order disclaimer", which no source has.
2. As **Morgan Blake** (Legal), add the disclaimer as verbatim, in English and Spanish, on `ServiceNow:KB0010103`.
3. As **Pat Rivera** (author), open the ticket and **Edit at source**: the snippet is already added at the end.
4. The pipeline re-runs and the new version is a new review case. A reviewer approves, then Legal signs.
5. Ask again: the OTC answer comes back with the disclaimer read in full.

## Putting things back

- **Rebuild from scratch** (Admin › Pipeline, or `python3 run_prototype.py --fresh`) clears every decision, ticket, hand-off and serving unit, then re-approves the baseline library. It does not undo source edits.
- `python3 run_prototype.py --reset-sources` restores every source document edited in the UI to the shipped version (the Run Pipeline tab's first step does this too). Run `--fresh` after it. The agents' tests expect the shipped documents, so `--test` warns if sources were edited.

## Files

| File | What it is |
|---|---|
| `server.py` | A local HTTP server (`http.server`) that serves `static/` and the `/api/*` routes. |
| `api.py` | Everything behind the page. It calls the Answer Engine, the governance agent and the pipeline agents' own command lines; one lock serialises actions; it logs each action to the launcher window. |
| `jobs.py` | Background jobs with live output (pipeline runs, rebuilds, tests, demo steps), shown on the page and in the launcher window. |
| `api.py` · `graph_view()` | The Knowledge graph tab's data: every node and edge from the storage layer, with labels and unit status. |
| `flow.py` | Where every raw file is in the pipeline, and one file's journey, from the storage layer's event bus, the holds and the cases. |
| `demo.py` | The 17 Run Pipeline steps. |
| `seed.py` | The baseline library, through the real agents and governance. |
| `sources.py` | The simulated source-system edit, with backups and restore. |
| `cli.py` | The Admin CLI's allowlist and parser. |
| `users.json` | Fictional people and their roles. |
| `static/` | `index.html`, `styles.css`, and `app.js` (core), `customer.js`, `governance.js`, `admin.js`, `demo.js`, `graph.js`: plain JavaScript, no framework. |
| `workspace/` | Generated: tickets, task status, hand-offs, comments, CLI history and source backups. |
| `tests/test_ui.py` | Starts the server in a temporary copy of the prototype and drives every endpoint and action type, including tag correction, merge, verbatim, hand-offs, the flow view, the knowledge graph, live jobs, the CLI and the browser-compatibility check (24 tests). |
| `tests/test_launcher.py` | First launch starts empty (nothing built or approved, chat says "I don't know") and serves the UI; a second launch reuses it; the Mac and Windows launchers are well-formed (5 tests). |

---

*Prepared by Vivek Polisetty.*
