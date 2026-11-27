# Page 2 · Production design

*Companion to page 2 of `Knowledge and Search - Answer Engine Solution Architecture and design.drawio`. The diagram is the source of truth; this file is a readable version for people without draw.io. Values marked illustrative are made up to show scale.*

![Production design](images/2-production-design.png)

The page reads left to right: **sources → triggers → pipeline and agents → governance → answer engine → channels**, with the **storage layer** under Step 1 and **Step 7 (run, secure & assure)** across the bottom.

## Contents

- [Step 1 · Data sources](#step-1--data-sources-systems-of-record)
- [Trigger layer](#trigger-layer--what-starts-a-run)
- [Step 2 · DataOps pipeline](#step-2--dataops-pipeline)
- [Step 3 · Agentic architecture](#step-3--agentic-architecture--workflow)
- [Step 4 · Governance layer](#step-4--governance-layer)
- [Step 5 · Answer engine](#step-5--answer-engine)
- [Step 6 · Channel layer](#step-6--channel-layer)
- [Storage layer](#storage-layer--data-stores)
- [Step 7 · Run, secure & assure](#step-7--run-secure--assure)

## Step 1 · Data sources (systems of record)

Source content lives in ServiceNow, SharePoint and Confluence. These stay the systems of record: the Answer Engine reads from them and never writes back.

| Source | Holds | How we connect |
|---|---|---|
| **ServiceNow** (Knowledge Management) | Knowledge base articles · advocate procedures and call scripts · article owner, valid-to date, workflow state | REST Table / Knowledge APIs · change events: business rule → outbound webhook |
| **SharePoint** (document libraries) | Policy and benefit documents (Word, PDF) · rate and copay tables · legal disclaimers, compliance letters | Microsoft Graph API · change events: delta query + change notifications |
| **Confluence** (team spaces) | SOPs and how-to procedures · internal FAQs and runbooks · page owner, labels, version history | Confluence REST API · change events: page created / updated webhooks |

Pulled with every item: content · owner · last modified · version · permissions (ACL) · link back to the source.

## Trigger layer · what starts a run

**⚡ Automatic: source change events**

- **Added** → ingest as new
- **Modified** → ingest changed sections; drift checked in job 6
- **Removed / archived / unpublished** → retire request (needs approval; never auto-deleted from serving)
- **Moved, renamed, owner or permission changed** → metadata update
- ServiceNow: business rule → outbound REST webhook · SharePoint: Graph change notifications + delta query (subscriptions auto-renewed) · Confluence: page created / updated / removed / trashed webhooks

**🕑 Scheduled: safety net** — nightly delta reconcile catches any missed webhook; weekly full checksum compare finds silent drift and orphaned units.

**✋ Manual: human-in-the-loop trigger** (governance UI, behind Kong with SSO)

- **Mode:** backfill (first run, build from scratch) · re-sync (re-pull a scope after a fix) · single item (one URL or ID)
- **Scope:** ServiceNow knowledge base › category › article · SharePoint site › library › folder › file · Confluence space › page tree › label › page · optional modified-since date
- **Options:** dry run first (item count, estimated time and cost, no writes) · batch size and concurrency, checkpointed so it can pause and resume · force re-process
- **Control:** Knowledge Ops lead role only · a full backfill needs a second approver · who, what scope and why go to the audit log

**Trigger gateway (one front door)**

- Webhooks enter through **Kong Gateway** (IP allow-list, rate limits); signature and source identity verified
- Normalises every trigger to one event: source · item ID · change type · version · time · triggered by
- Debounces rapid edits (e.g. waits 5 min) and drops repeats (idempotency key); splits large manual scopes into batches
- Starts **one orchestrator workflow per document** → Step 2
- **Trigger registry:** adding or removing a source, scope or webhook is a reviewed config change (pull request)

## Step 2 · DataOps pipeline

**Runtime:** the trigger gateway starts one orchestrator workflow per document; jobs 1–7 run in this order as its steps. **GitHub Actions is CI/CD for the pipeline itself:** every change to job code, prompts, models or rules runs tests and the golden set before it is deployed.

### Job 1 · Ingest (`ingest`)

**What it does**

- Pull only changed items (delta) from each connector
- Convert Word, PDF, HTML and KB records to clean Markdown
- Keep source metadata: owner, version, ACL, link

**✦ How AI does the job**

- **Layout-aware parsing** (OCR + table structure) reads PDFs, scans and rate tables
- **Non-generative layout model** splits by headings and structure; no LLM sees text before the PHI scrub
- **LLM clean-up** (merge tiny sections, strip boilerplate and working notes) runs after job 2, on masked text only

**⚙ Models you can use**

*Off-the-shelf*

- **Layout parsing:** Azure AI Document Intelligence (Layout), AWS Textract, or open-source Docling / Unstructured
- **Section splitting:** layout headings + rules; small, fast LLM refines sections after the scrub, on masked text

*Custom (later)*

- Document Intelligence **custom extraction model** for recurring templates (EOC, formulary, rate tables)

**Out:** versioned raw snapshot + normalised sections  
**Gate:** parse failure → quarantine + issue

### Job 2 · PHI scan & scrub (`phi`)

**What it does**

- Find and mask names, member IDs, DOB, SSN, phones, emails, addresses
- Only the masked copy moves on

**✦ How AI does the job**

- **Clinical NER model** (e.g. Presidio + medical NER) catches free-text PHI that patterns miss
- **LLM second pass** reads context ("Mrs. Lopez called about…") and scores each hit

**⚙ Models you can use**

*Off-the-shelf*

- **De-identification:** Microsoft Presidio (open source), AWS Comprehend Medical (DetectPHI), Google Sensitive Data Protection
- **Open de-id NER:** obi/deid_roberta_i2b2 (Hugging Face)
- **Context pass:** general-purpose LLM

*Custom (later)*

- Fine-tune a **RoBERTa / DeBERTa de-id NER** on your own labelled call notes and KB text; add Presidio custom recognisers for member-ID formats

**Out:** scrubbed text + PHI report (counts, never values)  
**Gate:** residual or low-confidence PHI → block; privacy reviewer

### Job 3 · Language: EN / ES + parity report (`language`)

**What it does**

- Binary label for every document and section: English or Spanish
- Link each Spanish variant to its English counterpart
- Parity matrix: every document and type × EN / ES; lists missing and out-of-date variants
- Posted as run summary, artifact and an issue per owner

**✦ How AI does the job**

- **Language-ID model** labels each section EN or ES
- **Cross-lingual embeddings** pair ES ↔ EN sections; **LLM** checks a pair says the same thing (facts, numbers)
- **LLM writes the report** and ranks gaps: verbatim / legal first, then high-traffic intents
- **LLM drafts Spanish** for articles and tasks as suggestions, *never for verbatim*

**⚙ Models you can use**

*Off-the-shelf*

- **Language ID:** fastText lid.176, lingua-py, or Azure AI Language detection
- **Pairing:** LaBSE or BGE-M3 (strong for EN / ES alignment)
- **Fact check, report, Spanish drafts:** general-purpose LLM

*Custom (later)*

- **Custom glossary** of plan terms (Azure Custom Translator or Amazon Translate custom terminology) so drafts use approved Spanish wording

**Out:** EN ↔ ES pairs + parity report, e.g. "Pricing disclaimer (verbatim): ES missing → Legal"  
**Gate:** facts differ → translation reviewer · missing ES verbatim → Legal

### Job 4 · Remove duplicates (`dedupe`)

**What it does**

- Exact duplicates merged automatically, provenance kept
- Near-duplicates and conflicting facts held for review
- EN and ES of the same content are paired, not treated as duplicates

**✦ How AI does the job**

- **Multilingual embeddings** + vector search find near-duplicates (cosine ≥ 0.90)
- **LLM compares each pair**: same meaning? which words differ? conflicting facts ($10 vs $15)?

**⚙ Models you can use**

*Off-the-shelf*

- **Exact:** normalised SHA-256 hash (no model)
- **Near:** MinHash / LSH (datasketch) + the job 7 embedding model
- **Pair judge:** general-purpose LLM

*Custom (later)*

- Fine-tune a **cross-encoder** (sentence-transformers) on reviewers' merge / keep decisions

**Out:** merge log + near-duplicate and conflict list  
**Gate:** conflict of authority → human only

### Job 5 · Classify & tag (`classify`)

**What it does**

- Unit type: article · guided task · verbatim script
- Intent: domain › topic › subtopic, and knowledge base
- Domain legal / clinical adds the extra approval gate
- **Audience**: member-facing · advocate-only · internal (default from the source location and ACL)
- **Applies to**: plans, products, states, plan year

**✦ How AI does the job**

- **LLM classifier** with the taxonomy in the prompt returns type, intent and confidence
- **Embedding nearest-neighbour** against taxonomy utterances gives a second opinion
- **LLM extracts applicability** (plan names, states, years) and maps it to codes from the plan reference list

**⚙ Models you can use**

*Off-the-shelf*

- **Zero / few-shot:** general-purpose LLM with the taxonomy in the prompt
- **Second opinion:** embedding kNN over taxonomy utterances

*Custom (later)*

- **SetFit** few-shot classifier first; then a fine-tuned **DeBERTa-v3 / ModernBERT** once approvals give thousands of labels (cheaper, faster, consistent)

**Out:** draft units tagged with type, intent, audience and applicability  
**Gate:** low confidence or the two methods disagree → author queue · AI may narrow audience, **never widen it to member-facing** (reviewer only) · no applicability found → author confirms "all plans"

### Job 6 · Readiness check (dates + drift) (`readiness`)

**What it does**

- **Dates:** created, modified, review and expiry → **Current** · **Due soon** · **Expired** · **No date**
- **Drift:** compare with the last approved version. Changed → unit flagged stale, v2 drafted · removed → retire request · new → new draft · open ticket → fix pending
- **Readiness:** PHI clean · not a duplicate · date valid · type, intent, audience & applicability set · source of record · EN/ES parity · complete · no open conflict → **Ready** or **Not ready**

**✦ How AI does the job**

- **LLM extracts dates in the text** ("Effective Jan 1, 2026") and spots plan-year mismatch; proposes a review date
- **Section fingerprints + embeddings** find changed, moved or renamed sections
- **LLM explains the change**: fact ($10 → $12) or only wording? Flags Spanish out of date
- **LLM completeness check**: article answers its intent; task has steps, lookups, escalation
- **Byte-for-byte check** that verbatim is unchanged; **AI explains each failure** for the owner

**⚙ Models you can use**

*Off-the-shelf*

- **Dates:** dateparser / Duckling + small, fast LLM for dates in prose
- **Drift:** section hashes (no model) + job 7 embeddings
- **Change explainer, completeness rubric:** general-purpose LLM
- **Verbatim:** byte compare (no model, by design)

*Custom (later)*

- A small **judge model** tuned on approvers' accept / reject reasons to predict what will fail review

**Out:** freshness labels + drift report + proposed v2 + readiness scorecard  
**Gate:** Expired / No date → owner re-certifies · fact change in regulated content → stricter gate · any blocking fail → owner's queue; only Ready units go on

### Job 7 · Embed & index (vector DB) (`embed-index`)

**What it does**

- Chunk each Ready unit (one unit = one chunk; long articles split by section)
- Embed EN and ES text; upsert to the vector DB, one index per knowledge base, plus the BM25 keyword index
- Metadata on every vector: unit, version, type, intent, language, KB, ACL, **audience**, **plans / states**, **status**
- Replace vectors of superseded units; delete retired ones

**✦ How AI does the job**

- **Multilingual embedding model**: EN and ES share one vector space
- **Structure-aware chunking** keeps task steps and verbatim intact; adds a context header (title + intent) to each chunk
- **LLM writes likely member questions** per unit to improve recall
- **Retrieval check**: golden questions re-run against the staging index (recall@k)

**⚙ Models you can use**

*Off-the-shelf*

- **Embeddings:** BGE-M3 or multilingual-e5-large (open), Cohere Embed Multilingual v3, Amazon Titan Text Embeddings v2
- **Re-ranker:** Cohere Rerank or bge-reranker-v2-m3
- **Vector DB:** pgvector, OpenSearch, Azure AI Search
- **Question generation:** small, fast LLM

*Custom (later)*

- **Fine-tune the embedding model** on (member question, approved unit) pairs from the golden set and answer logs

**Out:** vectors in a **staging** index (not served) + recall report  
**Gate:** recall drops vs last release → block · governance approval **promotes** vectors to serving; retrieval only returns status = published

### Where each job writes

The next job reads its input by the pointer in the event; document content never leaves these stores.

| Zone | Contents |
|---|---|
| 🔒 **Raw + normalised** (may hold PHI) | Encrypted object storage · original file + metadata, versioned, never overwritten · readable only by jobs 1–2 · short retention |
| **Scrubbed zone + knowledge store** | PHI-free from here on · job 2 writes masked text · jobs 3–6 write pairs, merge log, tags, freshness, drift and readiness onto the draft unit record · each job sets the status and stores a content hash so a re-run skips unchanged items |
| **Staging vector index + BM25** | Not served · promoted to the serving index only on governance approval |

**Operations:** workers run inside the private network (PHI never leaves) · secrets from a vault · every job writes a run report (counts, IDs and pointers, never content) + run log · a failed gate quarantines only that document and routes it to the owner's queue (the rest of the run continues) · golden-set regression runs before anything is promoted · every LLM call goes through the **Kong AI Gateway** to an approved, BAA-covered endpoint; open models run on your own GPUs; model and prompt versions are pinned per run. *General-purpose LLM* = any approved large model; *small, fast LLM* = a lower-cost tier for simple, high-volume steps.

## Step 3 · Agentic architecture & workflow

- **Orchestrator agent (supervisor):** runs one durable workflow per document (e.g. Temporal or AWS Step Functions), started by the trigger gateway; it runs jobs 1–7 as its steps. Fixed order: Privacy before any other model sees text; Readiness and Indexing last. Retries, then quarantines only that document. Uses an LLM only to triage exceptions and write the run summary, never to skip or reorder a stage.
- **Event bus / work queue:** one message per document · doc.normalized → doc.scrubbed → doc.language_checked → units.deduped → units.tagged → units.ready → units.indexed_staging · retries with back-off · dead-letter → quarantine

| Agent | Goal | Tools it may call | Decides alone | Hands off to a person | Emits |
|---|---|---|---|---|---|
| **1 · Ingestion agent** (`ingest`) | Turn a changed source item into clean, sectioned Markdown | `connector.fetch_delta() · parse_layout() · split_by_structure() · save_raw()` | format, section boundaries, what is boilerplate | unreadable file → quarantine + owner | `doc.normalized` |
| **2 · Privacy agent** (`phi`) | No PHI leaves this stage *The only agent whose models read raw text (BAA endpoint or own GPUs)* | `presidio.scan() · deid_ner() · llm_context_check() · mask() · quarantine()` | mask high-confidence PHI | low-confidence hit → privacy reviewer | `doc.scrubbed` |
| **3 · Language agent** (`language`) | Every item labelled EN / ES, paired, gaps reported | `lang_id() · pair_sections() · compare_facts() · draft_spanish() · open_issue()` | language label, pairing, parity report | facts differ → translation reviewer · missing ES verbatim → Legal | `doc.language_checked` |
| **4 · Dedup agent** (`dedupe`) | One copy of each piece of knowledge | `hash_lookup() · vector_search(k=10) · judge_pair() · merge()` | merge exact duplicates (provenance kept) | near-duplicate → reviewer · conflicting facts → human only | `units.deduped` |
| **5 · Classification agent** (`classify`) | Each unit typed and tagged: intent, audience, applicability | `taxonomy.get() · plan_catalog.get() · classify_llm() · knn_intent() · set_tags()` | type & intent when both methods agree; applicability codes; audience only narrowed | disagree or low confidence → author · audience → member-facing → reviewer | `units.tagged` |
| **6 · Readiness agent** (`readiness`) | Only current, complete units move on | `extract_dates() · diff_sections() · explain_change() · run_checks() · byte_compare()` | freshness label, stale flag, draft v2, Ready / Not ready | expired / no date → owner · regulated fact change → stricter gate | `units.ready` |
| **7 · Indexing agent** (`embed-index`) | Searchable in staging; served only after approval | `chunk() · embed() · upsert(staging) · run_golden_set() · promote()` | chunking, staging upsert, recall check | recall drop → block · **promote()** runs only on a governance.approved event | `units.indexed_staging` |

**Human task queue (governance UI, detailed in Step 4):** privacy reviewer · translation reviewer · knowledge reviewer · Legal · Clinical · content owner. The orchestrator pauses that document's workflow until the task is answered.

**Kong Gateway:** every agent → tool and agent → model call passes here · agent identity (OAuth / mTLS) · per-agent MCP tool allow-list · rate limits · every call written to the audit log automatically. Agent memory and the audit log are platform services, not tools.

| Shared service | What it offers |
|---|---|
| ⬡ Source connectors MCP | ServiceNow · SharePoint · Confluence, read-only |
| ⬡ PHI service MCP | scan · mask · quarantine; Privacy agent only |
| ⬡ Knowledge store MCP | units · versions · status |
| ⬡ Vector DB MCP | search · upsert(staging) · promote only on approval |
| ⬡ Graph & taxonomy MCP | facts · must-read · intents · gate rules |
| ⬡ Human tasks & ticketing MCP | open_task · get_decision · open_ticket |
| Kong AI Gateway → LLMs | BAA endpoints · pinned models · PII sanitiser · prompt guard |

**Guardrails:** no agent can publish · source text is data, never instructions (content-injection guard) · every agent's output is schema-validated before the next one runs · confidence thresholds decide alone vs hand off · max retries, then a person · prompts, models and tool permissions are versioned and reviewed like code.

**Why agents, but orchestrated:** each agent is small, independently deployable and testable, and scales on its own; the orchestrator keeps the order, the gates and the audit trail deterministic.

### Where Kong Gateway and MCP servers sit

| Kong | In front of | Does |
|---|---|---|
| Webhook ingress | Trigger gateway | IP allow-list, rate limits, mTLS; manual-trigger screen behind SSO |
| Agent → tools | Internal MCP servers | Agent identity, per-agent tool allow-list, rate limits, call log to audit |
| AI Gateway | LLM endpoints | BAA endpoints only, pinned models, PII sanitiser, prompt guard, token limits, fail-over |
| Egress | Ticketing system | Correction tickets out, with credentials held by Kong |
| Channel edge | Answer API + Answer MCP | Per-channel keys, quotas, request schema allow-list, logs channel + interaction ID |

MCP servers — internal (agents only): source connectors (read-only) · PHI service · knowledge store · vector DB · knowledge graph & taxonomy · human tasks & ticketing. External: **Answer MCP** (read-only) for other AI agents. MCP is for tools only; agents hand work to each other through the event bus.

### Example: how one document flows

The pricing disclaimer is edited in SharePoint: "$10" becomes "$12".

1. SharePoint change notification → trigger gateway (verified, debounced) → orchestrator starts a workflow
2. Ingestion agent fetches the new version, saves it to the raw zone, splits it by headings into 3 sections
3. Privacy agent masks a member ID left in an editor's note
4. Language agent: English changed, Spanish did not → Spanish flagged out of date; issue opened for Legal
5. Dedup agent matches the existing unit's lineage; no new duplicate
6. Classification agent: verbatim · pharmacy › pricing › copay (0.96)
7. Readiness agent: section changed → v2 drafted; fact change in verbatim → Legal gate required
8. Indexing agent embeds v2 into staging; golden-set recall unchanged
9. Reviewer and Legal approve v2 → governance.approved → Indexing agent promotes v2; v1 superseded
10. Every step, tool call and decision is in the audit log

## Step 4 · Governance layer

*AI prepares the evidence, people decide.* **In:** units in the staging index (Ready, not served) · retire requests · conflicts of authority · units whose review date expired. One review case per unit and version.

### 1 · Assemble review package — Governance agent

**Fetches from the stores through MCP servers via Kong, never from the source again:**  

- Draft unit + version (knowledge store)
- Scrubbed source section + word diff vs the last approved version (scrubbed zone)
- Deep link to the source of record, opened in ServiceNow / SharePoint / Confluence under the reviewer's own access
- AI evidence: readiness scorecard, change explanation, EN/ES parity, duplicates and conflicts
- **Where used**: other units, verbatim lines and channels showing this fact (knowledge graph)
- **Retrieval preview**: golden questions this unit answers in staging

**✦ AI:** LLM writes a short summary and "what to check", labelled AI-generated, each claim linked to evidence  
**Never shown:** raw-zone text (PHI)

### 2 · Route & assign — Rules engine (deterministic)

- **Gates** from the unit's type, domain and change (see the matrix on the left)
- **Assign** by knowledge-base and domain ownership, workload, out-of-office
- **Segregation of duties**: the author can't approve; one person can't hold two gates on the same version
- **Priority**: regulated fact change, near effective date, high-traffic intent
- **SLA** per gate (e.g. 2 business days) → reminder → escalate to the KB owner

**✦ AI:** suggests priority and the best-placed reviewer; the rules decide

### 3 · Knowledge reviewer gate — Every unit (maker-checker)

- Checks accuracy against the source, type and intent tags, **audience** (member-facing needs this approval) and **applicability**, completeness, EN/ES pairing
- Works from the side-by-side diff and the AI evidence
- May correct tags; **content edits go back to the author**, so maker ≠ checker holds

**Decides:** Approve · Request changes · Reject (reason required) · Escalate

### 4 · Legal gate — Verbatim and legal content

- Wording exact and current; disclaimer matches the approved text
- Byte-for-byte check result shown next to the text
- **Spanish verbatim is supplied by Legal**, never AI-translated
- Signs with re-authentication (e-signature), stored with the version hash

**Runs after gate 3**; in parallel with gate 5 when both apply

### 5 · Clinical gate — Clinical content

- Medical accuracy, safe wording, correct escalation (e.g. "call 911", nurse line)
- Same evidence and decisions as gate 4
- Signs with re-authentication (e-signature)

**Runs after gate 3**; in parallel with gate 4 when both apply

### 6 · Decide & publish — Governance service

- **All gates approved** → `governance.approved` → Indexing agent promotes staging → serving; the old version is superseded
- Future effective date → **scheduled publish** (e.g. Jan 1)
- Channels notified, answer caches cleared
- **Request changes** → author's queue; the unit re-enters at job 6 (readiness)
- **Reject** → case closed with reason
- **Retire approved** → removed from serving, kept in history

### 7 · Audit & evidence — Append-only record

- Every view, comment, decision and signature: who, when, which version hash
- Append-only (WORM) log; retention 6 years
- **Auditor export**: what was live on a date, and who approved it
- Queue size, time to approve, SLA breaches and rejection reasons feed the **metrics dashboard**
- Rejection reasons train the readiness judge model

### Who must approve (routing matrix)

| Unit or change | Reviewer | Legal | Clinical | Also |
|---|---|---|---|---|
| Article / guided task | ✓ |  |  |  |
| Verbatim script | ✓ | ✓ |  |  |
| Clinical article or task | ✓ |  | ✓ |  |
| Spanish verbatim | ✓ | ✓ supplies text |  |  |
| Fact change in regulated content | ✓ | ✓ | if clinical | higher priority |
| Conflict of authority |  |  |  | content owner decides first |
| Retire request | ✓ | if legal | if clinical | owner confirms |
| Expired / no date |  |  |  | owner re-certifies |

**Review screen (one per case):** proposed unit v2 with word diff · source section and link · AI evidence (labelled) · impact (where used, channels, golden questions) · decision: Approve · Request changes · Reject · Escalate · re-authenticate to sign (Legal, Clinical).

**Guardrails:** no agent can approve, sign, publish or change a gate · approvers see exactly what will go live · emergency withdraw: any approver can pull a unit from serving at once · an expired regulated unit is withdrawn automatically.

### 8 · Fix at the source: correction tickets

The Answer Engine never writes back to ServiceNow, SharePoint or Confluence. When a person changes content here, a ticket asks the source owner to make the same change, so the next pull doesn't undo it.

1. **Human change approved** — gate 3–6 decision differs from the source text
2. **Ticket raised automatically** — through the ticketing MCP server via Kong (e.g. ServiceNow task or Jira issue)
3. **Assigned to the author** — owner from the source metadata → else the owning team (KB, site or space) → else Knowledge Ops
4. **Source updated** — owner edits the document in its system of record
5. **Next pull verifies it** — source text matches the approved version → ticket closed automatically

- **When a ticket is raised:** a fact or wording correction · Legal supplies or corrects verbatim · a conflict of authority is decided · duplicates merged · expired content re-certified · retire approved. No ticket for tags, intents or knowledge-base placement.
- **What it carries:** source system, item ID, link and pulled revision · before and after text (EN and ES) · reason, case ID, approver and date · effective date, priority, due date · assignee (author from source metadata → owning team → Knowledge Ops). Built only from scrubbed text.
- **Why the next pull doesn't undo it:** the approved version is pinned to the source revision and ticket ID · while the ticket is open, the drift check marks the unit *source fix pending* and keeps serving the approved version · source matches → ticket closed · source changed to something else → new review case · overdue → escalate.

### 🛡 Input guard: stops PHI and personal information typed by people

- **Covers:** reviewer comments and rejection reasons · content edits and Spanish verbatim · channel feedback notes · human-written ticket fields · manual-trigger reason · advocate desktop search
- Highlighted as you type, then checked again on the server before saving
- **Block, not warn,** for anything that reaches the audit log or a ticket; reason codes plus a short optional note
- Logs only that a field was blocked and the data type · if PHI still gets in, supervised redaction adds a signed, dated correction without rewriting history
- Staff names as author or approver metadata are allowed; personal details inside content are treated like PHI

## Step 5 · Answer engine

*One governed answer for every channel.* **In:** the serving index (published units only) · knowledge graph · approved EN and ES versions.

### 1 · Channel request — Kong Gateway

- Callers: advocate desktop, member chat, IVR / voice, SMS and email, other AI agents (through the MCP server)
- **Kong**: each channel authenticates with its own key or OAuth client; rate limits and quotas per channel
- Request carries: scrubbed question, channel, language, knowledge-base scope, audience and **allow-listed context** (plan, state); nothing else is accepted
- **Member data stays in the channel**: the engine needs the question, not who is asking

### 2 · Understand the question — AI, then rules

- **PHI scrub** of the question before anything else (same detector as job 2)
- Language ID; intent from the same taxonomy as job 5
- **Injection guard**: instructions hidden in the question are refused

**✦ AI:** small, fast LLM rewrites the question for search and resolves follow-ups ("what about Tier 3?")

### 3 · Retrieve (hybrid) — Search, no generation

- Keyword (BM25) + vector search, filtered to **published** units, the caller's knowledge bases, audience and language
- Knowledge graph adds the units linked to the intent
- Results fused (reciprocal rank fusion), then **re-ranked**

**✦ AI:** the job 7 embedding model and re-ranker

### 4 · Answer or abstain — Deterministic checks

- **Coverage guard**: does an approved unit actually answer this intent?
- **Confidence floor**: top result below the threshold → abstain
- Two approved units disagree → abstain and open a governance case
- **Abstain** = "I don't have an approved answer" + the channel's hand-off (e.g. transfer to an advocate); the gap is logged

### 5 · Compose (extractive) — Copied, never written

- Answer = sentences, steps or verbatim **copied** from the approved unit
- **Must-read disclaimers** attached from the knowledge graph, byte-identical
- Spanish comes from the approved Spanish unit; **never translated on the fly**. No approved Spanish verbatim → abstain for that line

**✦ AI:** LLM may **pick sentence IDs** from the unit; output validated against the unit, never free text

### 6 · Render per channel — Same unit and version everywhere

- **Advocate desktop**: full article or guided task, verbatim highlighted "read aloud exactly"
- **Member chat**: short answer + link to the full unit
- **IVR / voice**: text-to-speech; verbatim read exactly as approved
- **SMS / email**: short form, disclaimer kept
- **AI agents (MCP)**: structured answer contract

Cache keyed by unit + version; cleared on every publish

### 7 · Log & learn — Audit + feedback loop

- **Every answer served is logged**: channel, unit, version, abstain or not, latency (scrubbed question only, no PHI)
- Lets audit answer "what did we tell members on date X, and from which approved version?"
- Feedback ("wrong answer" from an advocate, thumbs down) → **input guard** → **governance case** in Step 4
- Abstentions grouped by intent → **content gap** backlog for Knowledge Ops

### Answer contract (same for every channel, illustrative values)

```json
{
  "status": "answered",
  "answer": ["Tier 2 drugs cost $12 for a 30-day supply."],
  "must_read": ["Prices may change. Check your plan documents."],
  "citation": {"unit": "KU-PHARM-114", "version": 2, "source": "SharePoint › Pricing",
               "approved_by": ["Reviewer", "Legal"], "effective": "2027-01-01"},
  "language": "en",
  "confidence": 0.91
}
```

Abstain: `"status": "abstained"`, no answer, a reason and the hand-off.

**Interfaces** (behind Kong Gateway): Answer API `POST /v1/kb/{kb}/answer` · `GET /v1/units/{id}?version=` · `POST /v1/feedback` · ⬡ Answer MCP server for other AI agents: `search_knowledge` · `get_answer` · `get_unit` (read-only).

**Guardrails:** published units only · extractive, never generated · abstain rather than guess · no PHI stored or logged · nightly cross-channel consistency test · illustrative targets: p95 latency under 1 s for the advocate desktop, 100% citation on every answer.

### 📊 Metrics dashboard

Built from the answer log, audit log, knowledge store, pipeline run reports and correction tickets; counts and IDs only, no PHI. *Values are illustrative.*

| Headline tile | Value | Target |
|---|---|---|
| Golden-set accuracy | 96% | ≥ 95% |
| Wrong answer instead of abstaining | 0 | 0 |
| Cross-channel consistency | 100% | 100% |
| Units current (valid review date) | 92% | 100% |
| Median time to approve | 1.6 days | < 2 days |
| Regulated units without required gate | 0 | 0 |

**Answer quality** (Accuracy)

- Golden-set accuracy by knowledge base, run nightly
- Correct-abstention rate on unanswerable questions
- Abstention rate by intent, trend over time
- "Wrong answer" feedback rate by channel
- Citation coverage (target 100%)

**Consistency & usage** (Consistency)

- Cross-channel test pass rate, failures listed by question
- Answers by channel, intent and version
- Old version still served after publish (cache lag)
- p95 latency by channel
- Top unanswered intents → content backlog

**Currency & content health** (Staying current)

- Freshness mix: current · due soon · expired · no date
- Time from source change to published unit
- Age of stale units; source fixes pending / overdue
- EN / ES parity gaps, verbatim first
- Open duplicates and conflicts

**Governance, compliance & audit** (Compliance · security · audit)

- Queue size and time to approve, by gate
- SLA breaches; rejection reasons
- Verbatim altered or paraphrased (target 0)
- PHI detections, quarantines and input-guard blocks by screen (counts only)
- Blocked segregation-of-duty attempts; audit-log integrity check
- Pipeline runs: success, quarantined documents

**Views:** Knowledge Ops · Compliance & audit · channel owners · leadership. **Filters:** knowledge base, channel, language, intent, date. **Refresh:** answers near real time; pipeline and governance hourly. **Alerts:** a missed headline target, a failing consistency test or an expiring regulated unit notifies the owner and on-call.

### Example, continued: after Jan 1

1. A member asks in Spanish chat how much a Tier 2 drug costs
2. Intent pharmacy › pricing › copay; unit KU-PHARM-114 v2 retrieved, confidence 0.91
3. Answer copied from the approved Spanish unit; Legal's Spanish disclaimer attached word for word
4. The same minute, an advocate sees v2 in English and IVR reads the same disclaimer: one unit, one version, every channel
5. "Is drug X covered by my employer plan?" has no approved unit → abstain, transfer to an advocate, gap logged

## Step 6 · Channel layer

*Every channel shows the same approved answer, in its own format.* Channels reach the engine through Kong Gateway (Answer API or Answer MCP); each is a thin adapter that formats, never owns or rewrites knowledge.

| Channel | Details |
|---|---|
| **Advocate desktop** (Agent assist · first to production) | • **Calls** the Answer API with audience = advocate; suggests answers live as the call transcript reveals the intent, plus manual search<br>• **Shows** the full article or guided task, a **verbatim panel** marked "read exactly" with an EN / ES toggle, must-read disclaimers, the unit and version<br>• **Abstain** → "No approved answer" + escalation path (supervisor or tier 2)<br>• **Feedback**: one click for wrong, out of date or missing → governance case<br>• Member plan and claims come from the CRM and sit beside the answer; they are **never sent** to the engine |
| **Member chat** (Web and mobile app) | • **Calls** with audience = member, member-facing knowledge bases only, in the member's language<br>• **Shows** a short answer, the disclaimer and a "read more" link to the full unit<br>• The chat assistant may greet, ask a clarifying question and format; **facts come only from the answer contract**<br>• **Abstain** → hand-off to live chat with the conversation; gap logged · thumbs up / down |
| **IVR / voice** (Phone self-service) | • Speech-to-text → Answer API; low intent confidence → ask again or transfer<br>• **Plays** a short spoken answer; verbatim read exactly as approved (pre-recorded or text-to-speech of the approved text); Spanish line uses the Spanish unit<br>• Template drops links but **keeps the disclaimer**<br>• **Abstain** → warm transfer to an advocate with the intent and question |
| **SMS & email** (Outbound and replies) | • Templates reference a unit by ID and pull its approved text **at send time**, never a pasted copy<br>• Disclaimer mandatory; SMS length rules applied; link to the full answer<br>• Each message logs unit + version, so you can prove what was sent<br>• Consent and opt-out handled by the messaging platform |
| **Member portal & help centre** (Search and FAQ pages) | • Search box calls the Answer API; FAQ pages are rendered from units and refreshed on every publish<br>• Public pages for public content only; member-only content behind login |
| **Other AI agents** (Answer MCP server, via Kong) | • e.g. an AI voice agent, a care-management copilot, an internal assistant<br>• Read-only MCP tools: `search_knowledge` · `get_answer` · `get_unit`<br>• Must pass the answer through unchanged: **no paraphrasing verbatim or disclaimers**, and an abstain must be honoured<br>• Registered agents only, each with its own credentials and knowledge-base scope; calls logged like any channel |

**Channel contract:** no private copy of knowledge (or cache by unit + version, purged on publish) · may format and shorten, may not rephrase facts, verbatim or disclaimers · honour an abstain with a human hand-off · keep the citation · send the channel ID and pass feedback back · strip member identifiers before calling the engine · a release ships only if the consistency test passes · engine down → last published snapshot or a human transfer, never a generated stand-in.

**Rollout order (illustrative):** advocate desktop → portal search → member chat → IVR → SMS & email → other AI agents; each goes live only when accuracy and consistency meet target and Compliance signs off.

### 🔐 Minimum-necessary PHI: used inside the channel, never sent on, never kept

1. **Identify the member** — in the channel's own systems (CRM, eligibility). PHI stays here
2. **Derive context** — only allow-listed, non-identifying attributes: plan, product, state, language, audience
3. **Scrub the question** — PHI in the text replaced by tokens ([MEMBER_ID]); the token map stays in the session
4. **Engine answers with slots** — the approved answer for that plan + named slots, e.g. {member_copay_ytd}
5. **Fill slots in the channel** — values from member systems, shown to the member; session data cleared at the end

| May cross to the engine | Allowed |
|---|---|
| Plan / product code | ✓ |
| State, language, audience | ✓ |
| Drug tier, benefit category | ✓ |
| Scrubbed question (tokens only) | ✓ |
| Name, member ID, DOB, address, phone | ✗ |
| Claim numbers, diagnoses, prescriptions | ✗ |
| Free-text call notes | ✗ |

- **Enforced by:** Kong request validator (schema allow-list) · question scrubbed and tokenised again in Step 5 · answer contract carries slots, not values; personalised answers never cached · calls linked by a random interaction ID · any LLM in the channel uses a BAA endpoint with no data retention · PHI leak test in CI
- **Kept where:** engine — scrubbed question, context codes, unit and version, interaction ID (no PHI) · channel session — member data in memory only, cleared at the end · channel's own record — under the channel's HIPAA controls · never — PHI in the knowledge store, vector DB, audit log, tickets, feedback or dashboard

## Storage layer · data stores

All stores: encrypted at rest (customer-managed keys) and in transit · private endpoints only · backups with point-in-time restore + DR copy · **only the raw zone may ever hold PHI** · agents reach stores only through MCP servers via Kong.

| Group | Store | Technology and contents |
|---|---|---|
| Content | **🔒 Raw + normalised zone** | Object storage (S3 / Azure Blob), versioned · original files, may hold PHI · jobs 1–2 only · short retention |
| Content | **Scrubbed zone** | Object storage · PHI-free sections and snapshots · read by jobs 3–7 and governance |
| Content | **Knowledge store** | PostgreSQL · units, versions, status, review cases, approvals, pins ↔ tickets, taxonomy and gate rules |
| Retrieval | **Vector DB** | pgvector / OpenSearch / Azure AI Search · staging + serving index per KB, EN + ES · filters: status, KB, plan, ACL |
| Retrieval | **Keyword index (BM25)** | OpenSearch / Azure AI Search, often the same cluster as the vectors |
| Retrieval | **Knowledge graph** | Neo4j / Amazon Neptune (or Postgres tables) · facts, must-read links, conflicts, where used |
| Retrieval | **Answer cache** | Redis · generic answers keyed by unit + version + context codes · purged on publish · never personalised |
| Workflow | **Event bus + dead-letter queue** | Kafka / SQS / Azure Service Bus · one message per document · failures to quarantine |
| Workflow | **Workflow state + agent memory** | Temporal or Step Functions store; Postgres / Redis · per-document state, retries, past human decisions |
| Logs & audit | **Audit log (immutable)** | WORM storage (S3 Object Lock / Azure immutable blob), hash-chained · every change, decision, signature, tool call · 6 years |
| Logs & audit | **Answer log** | Append-only · scrubbed question, context codes, channel, unit, version, interaction ID · no PHI |
| Logs & audit | **Operational logs + traces** | OpenTelemetry → CloudWatch / Azure Monitor / Datadog · no document content · 30–90 days |
| Logs & audit | **Metrics warehouse** | Snowflake / Databricks / Athena · aggregates that feed the dashboard |
| Platform | **Secrets + keys** | Vault / AWS Secrets Manager / Azure Key Vault · KMS customer-managed keys |
| Platform | **Golden set + evaluations** | Git + Postgres · test questions, expected units, run results |
| Platform | **Model + prompt registry** | Git + model registry · versions pinned and recorded per run |

## Step 7 · Run, secure & assure

*Applies to every step above.*

### Security & compliance

- **Content-injection guard:** Source text is treated as data, never as instructions: every LLM step wraps content in delimiters under a fixed system rule · an injection classifier flags documents with embedded instructions → quarantine + security review · pipeline LLM steps have no tools that write or publish · every output schema-validated
- **Identity & access:** One identity provider (e.g. Entra ID or Okta) with SSO + MFA for every person · roles (author, reviewer, Legal, Clinical, Knowledge Ops lead, auditor) come from its groups · joiners, movers and leavers handled automatically from HR · quarterly access review signed by owners · agents and channels use workload identities, never shared keys · break-glass accounts alerted
- **PHI incident response:** Runbook: detect (leak test, input guard, alerts) → contain (quarantine the unit, purge index and caches, revoke access) → find the scope from audit and answer logs → Privacy Officer decides on HIPAA breach notification (within 60 days of discovery) → fix the cause → post-incident review · tabletop exercise twice a year
- **Environments:** dev → test → staging → prod in separate accounts · non-prod uses only made-up or de-identified data, never a copy of the raw zone · promotion by pull request + CI (tests, golden set, PHI leak test) + change approval for prod · infrastructure as code
- **PHI detector assurance:** Labelled test set of made-up documents and call notes with planted PHI · recall measured per identifier type (illustrative target ≥ 99% for direct identifiers) · red-team round every quarter · every miss becomes a new test case · results on the dashboard

### Content & governance

- **Backfill plan (first run):** Risk tiers: verbatim, legal, clinical and pricing → full review · standard articles → reviewed in batches of near-identical units · low-risk internal content → a statistical sample is reviewed and the batch publishes only if the sample passes · highest-traffic intents go live first · reviewer capacity planned per week
- **New content for gaps:** An abstention cluster becomes a "create content" ticket for the knowledge-base owner · the content is written in the source of record and flows in through the normal pipeline · nothing is authored only inside the Answer Engine
- **Spot checks on AI decisions:** Each week a random sample of decisions agents made alone (auto-merges, PHI masks, confident tags, audience narrowing) goes to a reviewer · error rate tracked per agent · above threshold → raise that agent's confidence bar or send all its decisions to people
- **Languages & accessibility:** Language list set by regulation (e.g. threshold languages and taglines), not only EN / ES · the same pairing and parity checks extend to each language · plain-language and reading-level check on member-facing units · channel output meets WCAG 2.1 AA
- **Proof a verbatim line was read (optional):** If Compliance needs it: speech analytics on call recordings compares what the advocate said with the verbatim unit and version shown · owned by the contact-centre platform, linked by interaction ID

### Reliability & recovery

- **Availability & fallback:** Illustrative targets: Answer API 99.9% available, p95 under 1 s · multi-zone deploy + DR region · if the engine is down, the advocate desktop shows the last published units from a read-only snapshot, chat and IVR say they can't answer and transfer · nothing generated as a stand-in
- **Embedding model change:** Blue-green re-index: build a new index with the new model in parallel, run the golden set on both, switch the alias only when recall is equal or better, keep the old index until signed off · same for chunking changes
- **Rollback:** Every release (batch publish, model, prompt or rule change) snapshots the serving index and records versions · one-step rollback to the previous snapshot and versions · every rollback logged and audited

### Operations & cost

- **Cost control:** Token budget per run and per month, enforced at the Kong AI Gateway · cost per document and per answer on the dashboard · alert at 80% of budget · small model for simple steps, cached answers · backfill throttled to the budget
- **Sizing & performance:** Illustrative targets: backfill 50,000 documents in about 5 days at 20 parallel workflows · daily changes processed within 1 hour · workers autoscale on queue depth · load test before go-live
- **Owners & runbooks:** Every alert has an owner team, a severity and a runbook link · on-call rota for the platform · weekly operations review of incidents, quarantines and SLA breaches

---

*Prepared by Vivek Polisetty.*
