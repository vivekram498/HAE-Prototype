# Knowledge and Search / Answer Engine · Prototype

A runnable prototype of the production design (see [Designs and architecture diagrams](#designs-and-architecture-diagrams)). It has made-up source documents, the seven pipeline agents (Steps 2 and 3), governance (Step 4), the Answer Engine (Step 5), the storage layer they all share, and a web UI for customers, reviewers and admins.

**Documents in this repository**

| Document | What it covers |
|---|---|
| [README](README.md) (this page) | Download, prerequisites, how to launch, how to test step by step, the designs, and what's inside |
| [Technical specification](TECHNICAL-SPEC.md) | Every feature and option in tables, and the tools, models and tech stack behind the back end and front end |
| [Designs, roadmaps and tradeoffs](Designs,%20Roadmaps,%20tradeoffs%20presentation/README.md) | The architecture diagrams, the interactive architecture page and the presentation |
| [Web UI](UI/README.md) | Every tab, the governance actions and the files behind the page |
| [Notice](NOTICE.md) · [License](LICENSE) | Authorship, and what others may do with this work |

<!-- contents -->
**Contents**

- [Download](#download)
  - [Prerequisites](#prerequisites)
- [Start here: double-click](#start-here-double-click)
- [How to test the prototype, step by step](#how-to-test-the-prototype-step-by-step)
- [Run it from a terminal](#run-it-from-a-terminal)
- [Designs and architecture diagrams](#designs-and-architecture-diagrams)
- [Guardrails: production design and prototype](#guardrails-production-design-and-prototype)
- [What's inside](#whats-inside)
- [How the parts connect](#how-the-parts-connect)
- [Generated output](#generated-output)

<!-- /contents -->

## Download

**[⬇ Download the prototype (zip)](https://github.com/vivekram498/HAE-Prototype/archive/refs/heads/main.zip)**, or on GitHub click **Code › Download ZIP**. Unzip it anywhere (it unzips as `HAE-Prototype-main`), then follow [Start here: double-click](#start-here-double-click) below. The download has no generated data: ▶ Run Pipeline (step 1 in the browser) builds it, in about a minute.

With git: `git clone https://github.com/vivekram498/HAE-Prototype.git`

### Prerequisites

**The only thing to install is [Python 3.9 or later](https://www.python.org/downloads/).** Everything else comes with Python or is already on your computer:

| Need | Details |
|---|---|
| **Python 3.9+** | Only its standard library is used, including SQLite. No packages, so there is nothing to `pip install`. If SQLite's full-text search (FTS5) is missing, a built-in keyword search is used instead. |
| **A web browser** | Chrome, Edge, Firefox, Safari 14+, Opera or Brave, from about 2020 on. |
| **Nothing else** | No internet connection, accounts, API keys or AI services. Everything runs on your computer (127.0.0.1). |

Setup notes:

- **Windows:** when you install Python from python.org, tick **"Add python.exe to PATH"**, or `Launch Prototype.bat` won't find it.
- **Mac:** a recent macOS may already have Python 3.9+ through Apple's command-line developer tools. If not, the launcher opens the python.org download page.
- **Linux:** a few stripped-down Python builds leave out the `sqlite3` module. The launcher checks for it first and tells you if it's missing.
- **First launch** opens in a few seconds with every tab empty; ▶ Run Pipeline then builds the data in about a minute. Unzip to a normal folder such as Downloads or Documents, because Windows limits how long file paths can be.

## Start here: double-click

**Needs only Python 3.9 or later**, free from [python.org](https://www.python.org/downloads/). Everything else is the standard library, including SQLite. No packages, no internet, no accounts and no other setup. Share the whole `Prototype` folder (zip it, unzip it anywhere), then:

| Computer | Double-click | First time only |
|---|---|---|
| **Mac** | `Launch Prototype.command` | If macOS says it "cannot be opened because it is from an unidentified developer", right-click the file, choose **Open**, then **Open** again. If it says you "don't have access privileges" (some zip tools drop the permission), open Terminal in the folder and run `python3 launch_prototype.py` instead. |
| **Windows** | `Launch Prototype.bat` | If Windows shows "Windows protected your PC", click **More info**, then **Run anyway**. When you install Python, tick **Add python.exe to PATH**. |

A small window opens, then the prototype opens in your web browser. It starts empty: nothing is built or approved yet, so the other tabs show a banner pointing to step 1. **Start with the ▶ Run Pipeline tab**: it's the trigger step that fills every other tab with data. Click **▶ Start pipeline** to watch it build everything from the raw files, in about a minute. Then follow [How to test the prototype](#how-to-test-the-prototype-step-by-step).

The small window is the prototype's live command-line view: a line for everything the page sets off (answers, "I don't know" hand-offs, governance decisions, pipeline runs, pipeline steps). Keep it open while you use the prototype, and close it to stop. If the prototype is already running, double-clicking again just opens the browser.

- **Python missing:** the launcher says so and opens the Python download page.
- **Port 8080 busy:** the launcher uses the next free port.
- **Runs locally only:** the prototype runs on your computer (127.0.0.1); nothing is sent anywhere.

**Browsers:** Chrome, Edge, Firefox, Safari, Opera or Brave, any version from about 2020 on (Safari 14 or later, macOS Big Sur or later). Very old browsers, such as Internet Explorer and the original Edge, get a message asking for a current browser.

**Operating systems:** macOS and Windows 10 or 11. Linux also works with `python3 launch_prototype.py`. Unzip to a normal folder such as Downloads or Documents. Windows limits path length, and the deepest file is about 170 characters inside `Prototype`.

## How to test the prototype, step by step

Every tab gets its data from the pipeline, so **Run Pipeline is always step 1**. Until it has run, the other tabs show a banner saying so, with a button to go there.

| Step | Where | What to do | What you'll see |
|---|---|---|---|
| **1. Run the pipeline** | **▶ Run Pipeline** tab (opens first) | Click **▶ Start pipeline** and wait about a minute, until the "Pipeline complete" message. Or use **Run next step** to go one step at a time. | 17 steps with live output: the raw files, each of the 7 agents (with a table of where every file is), review cases, an answer before and after approval, the team's approvals, one answer on 7 channels, "I don't know" handed to an advocate, Legal adding a missing disclaimer, the guardrails, and the dashboard. The banner on the other tabs turns green. |
| **2. Ask questions** | **Customer › Member chat** | Click the **Try asking** questions, then the **guardrails** examples (acupuncture, a member ID, an injection attempt). | Cited answers with the approver and effective date; an honest "I don't know" with related topics and a hand-off to an advocate; PHI masked. Try **All channels** to see one answer on every channel. |
| **3. Work a review queue** | **Governance › My queue** | Pick **Acting as: Sam Okafor** (knowledge reviewer, top right). Open an item, read its tabs, then **Approve**, or try **Request changes**, **Edit content**, **Merge into…**, **Correct tags** or **Comment**. | The governance agent checks each decision. Approving promotes the unit to serving straight away. |
| **4. Sign as Legal or Clinical** | **Governance › My queue** | Switch to **Morgan Blake** (Legal) or **Dr. Lena Ruiz** (Clinical). Approve the next gate and tick the re-authentication box. | Gate order and maker-checker are enforced: trying out of order is refused. |
| **5. Handle hand-offs and tickets** | **Governance › Advocate desktop** and **Tickets** | As **Jamie Cruz** (advocate), close or report the hand-offs from step 2. As **Pat Rivera** (author), open a ticket and **Edit at source**. | An edited source becomes a new version that goes through review again. |
| **6. See the knowledge graph** | **Knowledge graph** tab | Search for `RX.COST.TIER`, click nodes, and filter by node or link type. | How knowledge bases, intents, disclaimers, documents and units connect; units coloured by status. |
| **7. Check the numbers and tools** | **Admin** tab, acting as **Robin Hale** (admin) | **Dashboard** › Run evaluation; **Pipeline** › click a file for its journey; **Performance** › try the confidence floor; **Reports**; **CLI** › type `help`. | Accuracy, correct "I don't know", consistency, queues, PHI masked, the audit chain; every file's progress through the pipeline. |
| **8. Start again** | **▶ Run Pipeline** › **⟲ Start over** | Rebuilds everything from an empty system. | All decisions, tickets and hand-offs are cleared, and the pipeline runs again. |

## Run it from a terminal

The same tools are available from a terminal. Run these from inside the `Prototype` folder (on Windows, type `py` instead of `python3`):

```bash
python3 run_prototype.py --fresh
```

```bash
python3 launch_prototype.py
```

```bash
python3 run_prototype.py --status
```

```bash
python3 run_prototype.py --search "How much does a Tier 2 generic cost?" --audience member
```

```bash
python3 run_prototype.py --doc "ServiceNow:KB0010101"
```

```bash
python3 run_prototype.py --test
```

- `--fresh` builds everything from scratch (about 10 seconds), then approves the baseline library so the channels can answer. Add `--empty` to leave nothing approved. Without `--fresh`, a run processes only new or changed items.
- `launch_prototype.py` (or `run_prototype.py --ui`) is what the double-click files run. It starts the web UI and opens your browser. Add `--no-browser` or `--port 9000` if needed. The UI has a guided **Run Pipeline** tab (step 1), customer channels (chat, all channels side by side, IVR, SMS, email, portal, other AI agents), governance queues for every role (approve, request changes, reject, escalate, edit, merge, add verbatim, correct tags, comment; plus review cases, tickets, the advocate desktop and activity), and admin (dashboard, pipeline with a per-file flow view and live output, performance, cost, reports, and a CLI that runs these same commands from the browser). See [UI](UI/README.md).
- `--status` shows the human task queue across all agents, plus the storage summary.
- `--search` runs hybrid search on the staging index.
- `--doc` follows one document through every agent.
- `--ask "question" --channel sms` asks the Answer Engine from the command line.
- `--test` runs every test suite: the storage layer, seven agents, governance, Answer Engine, web UI and launchers, 227 tests.
- `--reset-sources` undoes source edits made in the UI. Run `--fresh` after it.
- `--queue --user U-KR1` shows a reviewer's governance queue in the terminal.

## Designs and architecture diagrams

[![Solution architecture](Designs,%20Roadmaps,%20tradeoffs%20presentation/images/1-solution-architecture.png)](Designs,%20Roadmaps,%20tradeoffs%20presentation/)

The architecture, roadmap and tradeoffs are in the **[Designs, Roadmaps, tradeoffs presentation](Designs,%20Roadmaps,%20tradeoffs%20presentation/)** folder: the two architecture diagrams (solution architecture and production design) as PNG and SVG, the interactive architecture page, and the presentation (problem brief, service design, prototype, roadmap, tradeoffs). All are view-only formats.

**How to view the architecture diagrams**

- **Right here on GitHub (quickest):** open the [Designs, Roadmaps, tradeoffs presentation](Designs,%20Roadmaps,%20tradeoffs%20presentation/) folder. Its page shows both diagrams. Click one to see it full size, or open the SVG version to zoom in without blur: [solution architecture](Designs,%20Roadmaps,%20tradeoffs%20presentation/images/1-solution-architecture.svg) · [production design](Designs,%20Roadmaps,%20tradeoffs%20presentation/images/2-production-design.svg).
- **Interactive page, with tabs and zoom:** download the repository ([above](#download)), open the folder and double-click `Solution and production Architecture.html`. It opens in your browser with no internet needed. GitHub itself shows HTML files as code, not as a page, so this one has to be opened from your computer.
- **The presentation:** `Design Roadmap tradeoffs.pptx` in the same folder opens in PowerPoint, Keynote or Google Slides.

## Guardrails: production design and prototype

The production design sets the guardrails for the real service. The prototype builds the ones it can with standard-library Python and made-up data, and enforces them in code, with tests. Where the prototype does less, the table says what stands in for the real thing.

| Area | Guardrail | Production design | Prototype |
|---|---|---|---|
| **Sources and triggers** | Sources are read-only | Connectors read through MCP servers; nothing is written back to ServiceNow, SharePoint or Confluence | ✅ Ingest opens source files read-only, and only inside `Data Sources/` |
| | One secured front door | Webhooks enter through Kong Gateway: IP allow-list, rate limits, mTLS, signature and source check; debounce and idempotency key | ⚪ Not built: runs on one computer with no network; pipeline runs start from the UI or the command line |
| | Restricted items never fetched | Source permissions respected; restricted items skipped | ✅ Items readable only by denied groups (for example Legal) and restricted Confluence pages are skipped before their bytes are read |
| | Retirements need approval | Removed or archived source items raise a retire request; nothing is auto-deleted from serving | ✅ Retirements go through the knowledge reviewer, then the content owner |
| **PHI and privacy** | PHI never past ingest | PHI scrub (Presidio, de-identification NER, LLM context check on a BAA endpoint) before any other job | ✅ Pattern- and context-based PHI agent masks at confidence 0.85 or above and holds the whole document for a privacy reviewer below it |
| | PHI only in the raw zone | Encrypted raw zone, readable only by jobs 1–2, short retention | ✅ Raw and normalised zones are restricted in the storage layer; only the PHI agent reads them |
| | Input guard | Blocks PHI typed by people anywhere they type: comments, edits, verbatim, feedback, tickets, search | ✅ Comments, verbatim text, source edits and CLI commands are refused if they look like PHI |
| | No content in logs | Run reports and answer logs hold IDs, counts and pointers only | ✅ Events, tasks, holds, run reports and audit logs carry only IDs, hashes, counts and reason codes; questions are scrubbed before logging |
| **Agents and AI** | Content-injection guard | Source text is data, never instructions | ✅ Documents with instructions aimed at an AI (including hidden text) are quarantined for security review |
| | No agent can publish | AI prepares, people decide; no agent approves, signs or publishes | ✅ Agents index to staging only; only governance approval promotes a unit to serving |
| | Agents stay in their lane | Kong per-agent identity, per-agent MCP tool allow-list, rate limits, every call audited | ✅ Each agent has its own `constitution.md`, `guardrails.md` and `skills.md`, reads only its storage zones and writes only its workspace |
| | Approved model endpoints only | Kong AI Gateway: BAA endpoints, pinned models, PII sanitiser, prompt guard, token limits | ⚪ No LLM calls at all; each agent checks at start-up that it has no network or model access |
| | Confidence decides alone or hands off | Thresholds per agent; below them, a person decides; max retries, then a person | ✅ Every agent holds uncertain items for a person (PHI, translation, duplicates, tags, readiness) |
| | AI may narrow audience, never widen it | Only a reviewer can make content member-facing | ✅ Classification needs two methods to agree; tags are corrected only by a reviewer |
| | Freshness and drift | Expired or undated units go to the owner; regulated fact changes get a stricter gate; recall drop blocks the release | ✅ Readiness labels Current, Due soon, Scheduled or Expired and holds stale units; the embed agent checks recall on a golden set |
| **Governance** | Maker-checker | The author can't approve; one person can't hold two gates on the same version | ✅ Enforced on every decision: an editor can't approve, and one person per case |
| | Required gates | Knowledge reviewer on every unit; Legal for verbatim and legal; Clinical for clinical | ✅ Deterministic routing: reviewer first, then Legal and Clinical where needed |
| | Signed approvals | Legal and Clinical sign with re-authentication (e-signature), stored with the version hash | ✅ Legal and Clinical approvals need re-authentication (simulated sign-in) |
| | Reasons required | Reject and request changes need a reason | ✅ Reason codes required |
| | Byte-for-byte verbatim | Approvers see exactly what goes live; Spanish verbatim supplied by Legal, never AI-translated | ✅ Verbatim is copied exactly; no machine translation anywhere |
| | Emergency withdraw | Any approver can pull a unit at once; putting it back needs the normal gates | ⚪ Not built; a unit leaves serving only through an approved retirement |
| | Tamper-evident audit | Immutable audit log kept 6 years | ✅ Hash-chained audit log per agent and an append-only audit log in the storage layer |
| **Answers** | Approved content only | Retrieval returns published units only | ✅ Serving units only, plus fully approved units scheduled for a later date, which always say "Starting <date>:" |
| | Audience per channel | Each channel authenticates and gets only its audience's content | ✅ Member channels see member content only; advocate-only content stays on the advocate desktop |
| | Question scrub and injection guard | PHI scrub of the question first; instructions in the question refused | ✅ Both, before anything is stored or searched |
| | Abstain rather than guess | Coverage guard, confidence floor, and conflicting units mean abstain and hand off to a person | ✅ "I don't know" below the confidence floor (default 0.25), with no matching unit, a missing disclaimer or no approved Spanish; hand-off to an advocate |
| | Extractive, never generated | Answers copied from the approved unit; an LLM may only pick sentence IDs, validated against the unit | ✅ Fully extractive: no LLM |
| | Must-read disclaimers | Attached from the knowledge graph, byte-identical | ✅ Attached from the knowledge graph; abstains if a disclaimer isn't approved yet |
| | Same answer on every channel | Channels may format but never rephrase; nightly cross-channel consistency test | ✅ One unit and version on all 7 channels; consistency is measured in the Admin tab |
| | Citation on every answer | Target 100% citation | ✅ Every answer shows its unit, version and approver |
| **Operations** | Settings within limits | Changes reviewed like code (pull request plus golden-set run) | ✅ Settings change only inside the ranges in `guardrails.md`, and only by admin or knowledge-ops users |
| | Quality is measured | Golden-set accuracy, correct abstention, wrong-answer feedback, consistency, SLA breaches | ✅ Golden-set evaluation, correct abstention, consistency and the floor trade-off in the Admin tab |

✅ built and tested in the prototype · ⚪ in the production design only

## What's inside

| Folder | What it is |
|---|---|
| [Data Sources](Data%20Sources/README.md) | 56 made-up documents shaped like ServiceNow records, SharePoint files (Word, PDF, Excel, CSV) and Confluence pages, with planted test scenarios. `_generator/` rebuilds them. |
| [Agents](Agents/README.md) | The seven pipeline agents (ingest → PHI scrub → language → dedupe → classify → readiness → embed & index), each with its own `constitution.md`, `skills.md` and `guardrails.md`, plus the orchestrator `run_pipeline.py` |
| [Governance](Governance/README.md) | Step 4: review cases, routing, gates (reviewer, Legal, Clinical), approvals, correction tickets, a UI-ready JSON feed and a local JSON API for the web UI. Approval is what lets the index agent promote a unit to serving. |
| [Answer Engine](Answer%20Engine/README.md) | Step 5. It answers from serving (approved) units only and is extractive, never generated. It attaches must-read disclaimers, renders the answer per channel, abstains when unsure, scrubs PHI, and logs every answer. It also has evaluation and a confidence-floor sweep. |
| [UI](UI/README.md) | The local web page: Run Pipeline, Customer, Governance, Knowledge graph and Admin tabs (the Admin tab includes the pipeline flow view and a CLI). Every human-in-the-loop step is a button that calls the real agents. |
| `Launch Prototype.command` / `.bat`, `launch_prototype.py` | Double-click launchers for Mac and Windows, and the cross-platform script they run. |
| [Storage Layer](Storage%20Layer/README.md) | Every data store from the design on SQLite and local files: zones, knowledge store, graph, vectors, keyword index, cache, event bus, memory, audit log, logs, registry, secrets. `storage.py` is the operator command line. |

## How the parts connect

```
Data Sources ──▶ Ingest ─┐
                         ▼
               ┌──────────────────────── Storage Layer ─────────────────────────┐
               │ zones (raw · normalized · scrubbed · … ) · event bus · knowledge │
               │ store · graph · vectors · keyword · audit · logs · registry      │
               └──────────────────────────────────────────────────────────────────┘
                  ▲ ▼        ▲ ▼          ▲ ▼        ▲ ▼          ▲ ▼          ▲ ▼
                 PHI     Language     Dedupe    Classify    Readiness    Embed & index ⇄ Governance
                                                                                  │ serving units
                                                                                  ▼
                                    Web UI ⇄ Answer Engine ──▶ chat · IVR · SMS · email · portal · AI agents · advocate
```

The web UI is where people make the decisions the agents hold for: reviewers, Legal, Clinical, authors, content owners, privacy, translation and security. Each button calls that agent's own command, and the pipeline then carries the decision downstream.

Each agent reads its input from the storage layer (events on the bus, documents in the previous agent's zone) and publishes its results back. Access is checked twice: by the agent's own guardrails, and by the storage layer's policy.

## Generated output

`Agents/*/workspace/`, `Governance/workspace/`, `Governance/ui_feed/`, `Governance/inbox/`, `Answer Engine/workspace/`, `UI/workspace/` and `Storage Layer/data/` are generated. `--fresh` clears them and rebuilds. Everything in the prototype is fictional: no real member, provider or claims data.

---

*Prepared by Vivek Polisetty.*
