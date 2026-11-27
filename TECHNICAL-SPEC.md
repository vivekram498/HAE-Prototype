# Technical specification

**Knowledge & Search / Answer Engine prototype** · prepared by **Vivek Polisetty**

What the prototype does and what it is built with. For how to run it, see the [README](README.md); for the architecture diagrams, see [Designs, Roadmaps, tradeoffs presentation](Designs,%20Roadmaps,%20tradeoffs%20presentation/).

**At a glance:** Python 3.9+ standard library only (no packages, no internet, no LLM calls) · runs on macOS, Windows and Linux · 56 made-up source documents · 7 pipeline agents, a governance agent and an Answer Engine over one shared storage layer · a local web UI with 5 tabs (Run Pipeline first) · 227 automated tests.

---

<!-- contents -->
**Contents**

- [1 · Features and options](#1--features-and-options)
  - [1.1 Launch and run](#11-launch-and-run)
  - [1.2 Pipeline agents (Steps 2–3 of the production design)](#12-pipeline-agents-steps-23-of-the-production-design)
  - [1.3 Governance (Step 4)](#13-governance-step-4)
  - [1.4 Answer Engine (Step 5)](#14-answer-engine-step-5)
  - [1.5 Web UI](#15-web-ui)
  - [1.6 Security, privacy and compliance controls](#16-security-privacy-and-compliance-controls)
  - [1.7 Testing](#17-testing)
- [2 · Tools, models and tech stack](#2--tools-models-and-tech-stack)
  - [2.1 Back end](#21-back-end)
  - [2.2 Front end](#22-front-end)
  - [2.3 Models and algorithms](#23-models-and-algorithms)
  - [2.4 Tools used to build it](#24-tools-used-to-build-it)
- [3 · Web API](#3--web-api)
- [4 · Data](#4--data)

<!-- /contents -->

## 1 · Features and options

### 1.1 Launch and run

| Feature | What it does | Options | Where |
|---|---|---|---|
| Double-click launchers | Find Python 3.9+, build on first run, approve the baseline library, start the web UI and open the browser | Mac `Launch Prototype.command`, Windows `Launch Prototype.bat` | Prototype root |
| Launcher (any OS) | Same as the double-click files, from a terminal; reuses a copy that is already running; picks the next free port if 8080 is busy | `--port`, `--no-browser` | `launch_prototype.py` |
| Live CLI log | The launcher window shows each agent's line during the build, then one line per answer, hand-off, decision, promotion, edit, pipeline run and demo step | – | `launch_prototype.py`, `UI/api.py` |
| One command-line entry point | Run, rebuild, test, inspect and ask from a terminal | `--fresh`, `--empty`, `--test`, `--status`, `--search`, `--audience`, `--doc`, `--queue`, `--user`, `--ask`, `--channel`, `--ui`, `--port`, `--api`, `--reset-sources` | `run_prototype.py` |
| Baseline library | Plays the fictional team through the real governance rules so the channels can answer; leaves curated work in every queue | Runs on first launch and with `--fresh`; skip with `--empty` | `UI/seed.py` |
| Reset sources | Puts every source document edited in the UI back to the shipped version | `--reset-sources` | `UI/sources.py` |

### 1.2 Pipeline agents (Steps 2–3 of the production design)

Each agent reads the previous agent's events from the storage layer, works only within its own `constitution.md`, `guardrails.md` and `skills.md`, writes its own workspace and audit log, and holds anything uncertain for a person. Every agent supports `--dry-run`, `--review`, `--resolve SUBJECT --decision D --reviewer ID` and `--verify-audit`.

| # | Agent | What it does | Holds for a person | Decisions people can record |
|---|---|---|---|---|
| 1 | Ingest | Reads ServiceNow, SharePoint (Word, PDF, Excel, CSV) and Confluence read-only; keeps the original; cleans text into sections; detects retired items | Instructions aimed at an AI (security reviewer); files that won't open (content owner) | Acknowledge, fix at source |
| 2 | PHI scan and scrub | Masks member IDs, names, SSNs, phone numbers, emails, dates of birth and addresses before anything is trusted | Uncertain values (privacy reviewer) | `mask`, `not_phi` |
| 3 | Language | Labels each section English or Spanish, pairs translations, compares their numbers | Spanish and English with different numbers (translation reviewer); verbatim with no Spanish (Legal) | Fix at source, facts are fine, add Spanish verbatim |
| 4 | Remove duplicates | Splits documents into units; merges exact copies (keeps provenance); compares near-duplicates by word overlap; checks facts against the source of record | Near-duplicates (reviewer); conflicts of authority (content owner) | `keep`, `merge`, `drop` |
| 5 | Classify and tag | Type (article, guided task, verbatim), intent, knowledge base, domain, audience and plan applicability; two methods (lexicon and nearest-neighbour) must agree | Low confidence; plan not confirmed (author) | `accept`, `drop`, and `--retag` to correct intent and audience |
| 6 | Readiness checks | Freshness (current, due soon, expired, no date, scheduled), drift against the last ready version, readiness checklist | Not ready (content owner) | `recertify` |
| 7 | Embed and index | Chunks and embeds ready units into the staging index; checks recall on the golden set; promotes approved units to serving | A drop in golden-set recall (knowledge ops) | `accept_recall` |

### 1.3 Governance (Step 4)

| Feature | What it does | Rules enforced |
|---|---|---|
| Review cases | Every ready unit becomes a case with its evidence: summary, content, tags, readiness checks, duplicates, Spanish pair, retrieval rank, where used, diff against the approved version | – |
| Routing | Deterministic: knowledge reviewer first, then Legal for verbatim and legal content, Clinical for clinical content, content owner for retirements | Gate order |
| Decisions | Approve, request changes, reject, escalate | Maker-checker (an editor can't approve), one person per gate, reason codes for request changes and reject, re-authentication for Legal and Clinical signatures, input guard against PHI |
| Promotion | An approved unit moves to serving, or is scheduled for its effective date | Only with a matching `governance.approved` event |
| Correction tickets | Requested changes go to the author or content owner; governance never edits content | – |
| Audit | Every decision is hash-linked into the audit chain | `verify-audit` checks the chain |

### 1.4 Answer Engine (Step 5)

| Feature | What it does | Options (Admin › Performance) |
|---|---|---|
| Approved content only | Answers from serving units, plus approved units scheduled for a later date (labelled "Starting …") | – |
| Scrub and guard | Masks PHI in the question before it is stored or searched; refuses instruction-like questions | – |
| Hybrid retrieval | Vector search plus BM25 keyword search, fused by reciprocal rank, filtered by the channel's audience | Top k (1–10) |
| Intent matching | Matches the question to the taxonomy's example questions and keywords, and prefers the best approved unit for a confirmed intent | – |
| Answer or "I don't know" | Abstains below the confidence floor, when no unit is about the question, when a required disclaimer isn't approved, or when no approved Spanish exists; shows related approved topics and hands off to an advocate | Confidence floor (0.05–0.60, default 0.25) |
| Extractive answers | Copies approved text; verbatim lines are never changed | – |
| Must-read disclaimers | Adds the disclaimers the knowledge graph requires for the intent | – |
| Seven channels | The same unit and version, rendered for member chat, IVR (SSML), SMS, email, member portal, AI agents (JSON contract) and the advocate desktop | Chat length (1–6 sentences), SMS length (160–640 characters) |
| Answer cache | Reuses an answer only while that exact unit version is still serving | On or off; clear cache |
| Feedback | "Wrong", "out of date" and "something missing" go to the reviewer's queue | – |
| Evaluation | Golden-set accuracy (21 questions), correct abstention, cross-channel consistency, wrong-topic answers, confidence-floor trade-off | Run evaluation |

### 1.5 Web UI

| Tab | Sub-tab | What you can do |
|---|---|---|
| **▶ Run Pipeline** (step 1) | – | The trigger that fills every other tab: 17 steps from an empty system to answers on every channel, each running the real components with live output; watch all, step through, or rerun a step. Other tabs show a banner until it has run |
| **Customer** | Member chat | Chat with citations, approver, confidence, effective date and feedback; "I don't know" with related topics and the advocate hand-off; a "why this answer" panel |
| | All channels | One question, all seven channel renderings side by side, with a consistency check |
| | IVR / voice | Caller and assistant turns, the SSML, and playback with the browser's voice |
| | SMS · Email · Member portal | A phone thread, an email reply, and a help-centre article page |
| | Other AI agents | The MCP-style tool call and the structured answer contract |
| **Governance** | My queue | Work for each role: approve, request changes, reject, escalate, edit content, merge into…, add verbatim, correct tags, comment, plus each agent's own decisions |
| | Review cases · Tickets | Every case by status with its gates; correction, merge and knowledge-gap tickets |
| | Advocate desktop | The hand-off queue, approved-knowledge search with read-exactly lines, and the citation |
| | Activity | Decisions (accepted and refused), comments, tickets and hand-offs |
| **Knowledge graph** | – | Knowledge bases, intents, disclaimers, documents and units with every relation; pan, zoom, drag, search, filter by node or link type, and a details panel |
| **Admin** | Dashboard | Answer quality, knowledge, usage, governance and safety tiles, charts, and the golden set question by question |
| | Pipeline | Run the pipeline, rebuild (with or without the baseline) or run all tests, with live output; where every raw file is, stage by stage; one file's journey |
| | Performance · Cost & usage · Reports | Settings within guardrails and the floor trade-off; usage and an illustrative cost; CSV downloads |
| | CLI | The prototype's own tools in a browser terminal (allowlisted, no shell) |

**Acting as:** 16 fictional people with roles (knowledge reviewer, Legal, Clinical, author, content owner, privacy, translation and security reviewers, knowledge ops, advocate, admin). Queues, buttons and permissions follow the person chosen.

### 1.6 Security, privacy and compliance controls

| Control | How the prototype implements it |
|---|---|
| PHI never past ingest | Scrubbed by the PHI agent before storage or indexing; questions scrubbed before logging |
| Input guard | Comments, verbatim text, source edits and CLI commands are refused if they contain PHI patterns |
| Prompt-injection defence | Ingest quarantines documents with instructions aimed at an AI; the Answer Engine refuses instruction-like questions |
| Least privilege | Each agent may read and write only its own zones of the storage layer (`storage_policy.md`) |
| Maker-checker and gates | Enforced by the governance agent on every decision |
| Tamper-evident audit | SHA-256 hash chain per agent and in the storage layer; `--verify-audit` |
| Local only | The web server binds to 127.0.0.1; nothing is sent anywhere |
| Admin restrictions | Settings, pipeline runs and the CLI need an admin or knowledge-ops user; the CLI allows only the prototype's own scripts and options |

### 1.7 Testing

| Suite | Tests | Covers |
|---|---|---|
| Storage layer | 16 | Zones, policies, event bus, search, audit chain |
| Ingest · PHI · Language · Dedupe | 29 · 22 · 21 · 20 | Each agent's processing, holds, decisions and audit |
| Classify · Readiness · Embed and index | 22 · 20 · 21 | Tagging, readiness, indexing, recall gate, promotion |
| Governance | 14 | Gates, maker-checker, re-auth, tickets, API server |
| Answer Engine | 13 | Approved-only answers, channels, PHI, injection, Spanish, cache, evaluation |
| Web UI and launchers | 29 | Every endpoint and action type, the knowledge graph, live jobs, CLI, browser compatibility, first launch |
| **Total** | **227** | `python3 run_prototype.py --test` runs them all |

---

## 2 · Tools, models and tech stack

### 2.1 Back end

| Layer | Used for | Technology |
|---|---|---|
| Language and runtime | Everything | Python 3.9+ standard library only |
| Web server | Serves the UI and the `/api/*` routes, one thread per request | `http.server` (`ThreadingHTTPServer`), bound to 127.0.0.1 |
| Storage | Content, knowledge, retrieval, workflow, logs and platform stores | SQLite (`sqlite3`), one database per store, plus an object store on disk |
| Keyword search | BM25 ranking | SQLite FTS5, with a pure-Python BM25 fallback |
| Vector search | Cosine similarity over stored vectors | Vectors stored in SQLite as packed floats (`array`) |
| Event bus | Agents hand off work through events, with consumer offsets | SQLite tables in the workflow store |
| Knowledge graph | Nodes and edges between units, intents, knowledge bases, documents and disclaimers | SQLite tables in the retrieval store |
| Document parsing | Word, Excel, PDF, HTML and Confluence storage format | `zipfile` and `xml.etree` (Word, Excel), `zlib` (PDF streams), `html.parser`, `re` |
| Background jobs | Pipeline runs, rebuilds, tests and demo steps with live output | `threading`, `subprocess` |
| Security | Hash chains, content fingerprints, signatures | `hashlib` (SHA-256) |
| Other | Diffs, CSV reports, CLI parsing, text normalisation | `difflib`, `csv`, `shlex`, `unicodedata` |
| Launchers | Double-click start on Mac and Windows | Bash (`.command`), Windows batch (`.bat`) |

### 2.2 Front end

| Layer | Used for | Technology |
|---|---|---|
| Page | One page with five tabs, no build step | HTML5 |
| Styling | Layout, components, terminal views, phone and email mock-ups | CSS3 (custom properties, grid, flexbox, animations); no framework, no web fonts |
| Behaviour | All screens and interactions | Plain JavaScript (ES2017, no libraries); avoids newer-only syntax so browsers from about 2020 work |
| Knowledge graph | Interactive network view | Inline SVG with a hand-written force-directed layout |
| Live output | Pipeline, test and demo output streamed to the page | `fetch` polling of background jobs |
| Voice | Reads IVR answers aloud | Web Speech API (`speechSynthesis`) |
| Browser storage | Who you are acting as; demo progress | `localStorage`, `sessionStorage` |
| Browsers | – | Chrome, Edge, Firefox, Safari 14+, Opera, Brave; very old browsers get a message |

### 2.3 Models and algorithms

The prototype makes no LLM calls. Each model is a deterministic stand-in for the one the production design uses.

| Job | In the prototype | In the production design |
|---|---|---|
| Embeddings | `feature-hash-512-v1`: 512-dimension feature hashing (CRC32) of words and word pairs, normalised | A multilingual embedding model such as BGE-M3 |
| Retrieval | BM25 + cosine similarity, fused by reciprocal rank (RRF) | Managed vector database, a reranker |
| Intent matching | Similarity to the taxonomy's example questions plus keyword hits | The same, with a fine-tuned or LLM classifier |
| Classification | A keyword lexicon and nearest-neighbour similarity that must agree | An LLM classifier with the taxonomy in the prompt, checked by kNN |
| Duplicate detection | Exact fingerprints (hashes) and word-overlap (Jaccard) similarity; number comparison for conflicts | Embedding similarity plus an LLM judge |
| PHI detection | Pattern recognisers with confidence scores | A managed PHI service (for example Presidio), full Safe Harbor list |
| Language check | Spanish and English word hints; number comparison across pairs | The same, plus LLM-drafted Spanish for a person to approve (never for verbatim) |
| Answer generation | None: extractive only | Extractive, with BAA-covered LLMs through Kong AI Gateway for steps such as summaries |

### 2.4 Tools used to build it

| Tool | Used for |
|---|---|
| Claude Code (Anthropic's AI coding agent) | Writing the code, tests, documentation and presentation by vibe coding, directed and reviewed by Vivek Polisetty |
| draw.io | The solution architecture and production design diagrams |
| Git and GitHub | Version control and sharing |
| Headless Google Chrome | Screenshots of the prototype for the presentation |
| Claude Slides | The presentation, exported to PowerPoint |
| Python `unittest` | The 227 automated tests |

---

## 3 · Web API

The page talks to the server through these local routes (all JSON unless noted). Routes under `/api/admin/` that change something need an admin or knowledge-ops user.

| Area | Routes |
|---|---|
| People and overview | `GET /api/users`, `GET /api/overview` |
| Customer channels | `POST /api/answer`, `POST /api/feedback`, `GET /api/handoffs` |
| Governance | `GET /api/queue`, `GET /api/cases`, `GET /api/case/{id}`, `GET /api/unit`, `GET /api/source`, `GET /api/similar`, `GET /api/notes`, `GET /api/tickets`, `GET /api/phi_review`, `GET /api/taxonomy`, `GET /api/activity`, `POST /api/act` |
| Knowledge graph and pipeline | `GET /api/graph`, `GET /api/flow`, `GET /api/journey` |
| Run Pipeline and jobs | `GET /api/demo/steps`, `POST /api/demo/run`, `GET /api/jobs`, `GET /api/jobs/{id}` |
| Admin | `GET /api/admin/metrics`, `GET /api/admin/floor_sweep`, `GET /api/admin/report` (CSV), `GET` and `POST /api/admin/settings`, `POST /api/admin/cache/clear`, `POST /api/admin/evaluate`, `POST /api/admin/pipeline`, `POST /api/admin/job`, `POST /api/admin/tests`, `POST /api/admin/cli` |

---

## 4 · Data

| Data | What it is | Where |
|---|---|---|
| Source documents | 56 made-up documents shaped like ServiceNow records, SharePoint files and Confluence pages, with planted test cases (PHI, duplicates, conflicts, stale dates, an injection attempt, Spanish pairs) | `Data Sources/` (rebuilt by `_generator/`) |
| Taxonomy | 25 intents across 5 knowledge bases, with example questions, keywords and must-read disclaimers (23 of them are used by the sample content) | `Agents/Classify and tag Agent/taxonomy.json` |
| Golden set | 21 questions with their expected intents | `Agents/Embed and index agent/golden_set.json` |
| People | 16 fictional users and their roles | `UI/users.json`, `Governance/roster.json` |
| Generated | Workspaces, the storage layer's databases, review cases, tickets and logs, rebuilt on first launch | `*/workspace/`, `Storage Layer/data/` (not in the repository) |

All data is fictional. © 2026 Vivek Polisetty. All rights reserved; see [LICENSE](LICENSE).
