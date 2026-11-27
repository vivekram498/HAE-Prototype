# Problem Statement: Knowledge & Search (the Answer Engine)

*Draft v0.1. All figures marked (illustrative) are made up to show scale, not measured.*

---

## Preview: what this prototype addresses

1. **Accuracy:** every answer comes only from approved, cited knowledge, and the system says "I don't know" instead of guessing.
2. **Consistency of answers across channels:** author once, and advocate desktop, member chat, IVR and AI agents all give the same answer from the same unit and version.
3. **Extractive, not generative, responses:** answers are copied word for word from approved units, never written by the model, so every word can be traced and verbatim lines stay exact.
4. **Staying current:** when a source changes, the affected knowledge is flagged as out of date and an update is proposed for approval, so old answers don't linger.
5. **Compliance:** every unit is reviewed by someone other than its author, legal and clinical content gets an extra approval, and PHI is removed before anything is stored (HIPAA).
6. **Security and audit:** role-based permissions, the author can never approve their own work, and an audit trail records who changed, approved and published what, and when (SOX-style controls).
7. **Dashboard with metrics:** one view of answer accuracy, abstention rate, cross-channel consistency, stale and expired knowledge, approval queues, and content gaps, so knowledge health can be measured, not assumed.

---

## 1. The problem in one paragraph

The answers members and advocates depend on are spread across hundreds of unclassified documents: knowledge articles, benefit documents, scripts, policies and procedures. The same benefit rule, copay figure or legal disclaimer is copied into many of them. The copies drift apart over time, and nobody can say which one is right. Every channel (voice, chat, advocate desktop, IVR, outbound, digital) builds its own answer on top of this pile. So the same question gets a different answer depending on where it's asked, some answers are out of date, and some aren't compliant. AI channels make this worse, not better: a model run over messy sources answers vaguely, inconsistently and confidently. **There is no single source of truth, and that's the problem we're solving.**

## 2. Problem statement

> **Knowledge Operations, compliance approvers and every member-facing channel need one governed, current and auditable source of knowledge, because today the same question gets different, sometimes wrong or non-compliant answers depending on the channel. That creates member harm, regulatory exposure and rework, and it blocks every AI use case that depends on trustworthy knowledge.**

## 3. Who it's for

| User | What they need | What hurts today |
|---|---|---|
| **Member** (primary end beneficiary) | A correct answer the first time, in English or Spanish, on any channel | Hears $10 on the phone and reads $15 in chat. Has to call back. Loses trust |
| **Advocate** (frontline consumer) | One answer to read or follow during a live call, with the disclaimer they must say | Searches several systems mid-call, picks the doc that "looks newest", paraphrases legal lines |
| **Knowledge Ops author** (maker; **main user of this prototype**) | Write once and have it reach every channel | Updates the same fact in 6+ places and still misses some |
| **Reviewer / Legal / Clinical approver** (checker) | See exactly what goes live, approve it, and be able to prove they did | Approvals by email, no version link, can't see where else the text appears |
| **Channel and AI product teams** (consumers) | A reliable API that returns grounded, cited answers | Each team builds its own RAG over raw files, and every one behaves differently |
| **Compliance, Privacy and Internal Audit** | Evidence: who changed what, who approved it, what was said to whom | Evidence has to be rebuilt by hand from email, file history and screenshots |

## 4. Current pain

- **Duplication:** one disclaimer exists in N slightly different versions (illustrative: 1 pricing disclaimer in 12 documents, 4 wording variants).
- **Drift:** a rate changes in the source of record, but older FAQs keep the old value and stay searchable (in the sample data, a 2023 FAQ says Tier 2 is $15 and the 2026 manual says $10).
- **No ownership or expiry:** many documents have no owner, no source of record and no review date.
- **Channel silos:** every channel and every AI feature does its own retrieval, prompts and caching.
- **PHI in content:** working notes and pasted case examples carry member names, IDs and dates of birth into knowledge documents.
- **Unprovable compliance:** we can't show which approved version an advocate or bot used for a given answer.
- **Spanish lags English:** translations go stale silently when the English changes.

## 5. What this prototype addresses

These are the seven things we're designing for. Each has a target outcome, how the prototype shows it, and what we'd measure. The pillars aren't independent: accuracy and consistency both depend on currency, and compliance depends on audit.

### 5.1 Accuracy: the answer is right, or the system says "I don't know"

- **Outcome:** every answer comes only from approved content and cites its source. When nothing approved fits, the system declines and logs the gap.
- **How the prototype shows it:**
  - Only published units are indexed, so drafts can't leak into answers.
  - Answers are **extractive**: the text is copied from an approved unit, never generated.
  - Coverage guard, confidence floor and injection guard drive abstention.
  - A golden set of 18 answerable and 5 unanswerable questions is scored automatically.
- **Measures:** golden-set accuracy, correct-abstention rate, rate of grounding violations (target 0), and how often a wrong answer is given instead of "I don't know" (target 0).

### 5.2 Consistency across channels: author once, same answer everywhere

- **Outcome:** advocate guidance, member chat, IVR, SMS, email and other AI agents all render from the **same unit and version**. Only the format changes, never the facts or the disclaimer.
- **How the prototype shows it:**
  - One Answer API (`/v1/kb/{kb}/answer`) and an MCP server serve every channel.
  - Must-read disclaimers attach through the knowledge graph and are byte-identical on every channel.
  - Cross-channel consistency checks run in the test suite.
- **Measures:** share of channel pairs returning the same unit and version for the same question (target 100%), and number of channel-owned knowledge copies (target 0).

### 5.3 Always current: knowledge doesn't silently go stale

- **Outcome:** when a source document changes, the affected unit is flagged stale, its Spanish is flagged out of date, and a v2 is proposed with a word diff and sent back through approval. Expired review dates fail readiness.
- **How the prototype shows it:** the drift agent fingerprints each source section, then flags changes, proposes the new version and withholds stale Spanish.
- **Measures:**
  - time from a source change to the updated published unit (illustrative target under 2 business days);
  - share of units with a valid review date (target 100%);
  - age of stale units.

### 5.4 Security: only the right people and systems can change or read knowledge

- **Outcome:**
  - **Role-based actions:** author, reviewer, Legal and Clinical each have their own permissions.
  - **Segregation of duties:** the person who writes a unit can never approve it.
  - **Prompt safety:** model prompts never contain PHI, and instruction-injection attempts are refused.
- **How the prototype shows it:**
  - The server enforces role and gate order on every governance action, and wrong-person approvals are refused.
  - PHI is scrubbed before any content is stored or embedded.
  - Claude is optional and returns sentence IDs, not free text.
- **Prototype gap:** identity is simulated ("Acting as"), not real. Production needs SSO with role claims, plus encryption at rest and in transit and API authentication per channel.

### 5.5 Compliance: regulated content is published only through an explicit human gate

- **Outcome:**
  - Maker-checker review on **every** unit.
  - An extra Legal gate for verbatim and legal content, and an extra Clinical gate for clinical content.
  - Verbatim scripts are read exactly as approved, in English and Spanish (Legal supplies Spanish verbatim; AI may not translate it).
  - Conflicts of authority between sources are decided only by a person.
- **Why it matters:** Medicare and member communications rules require approved, accurate wording for things like pricing disclaimers and recording disclosures. A paraphrased disclaimer is a compliance failure even when the meaning is right.
- **Measures:** share of regulated units published without the right gate (target 0), and how often verbatim lines are altered or paraphrased (target 0).

### 5.6 HIPAA: PHI never enters the knowledge layer

- **Outcome:** knowledge is meant to be **PHI-free by design**. Names, member IDs, dates of birth, phone numbers, SSNs and similar identifiers are detected and scrubbed at ingestion and shown masked to the reviewer. PHI is a blocking readiness check, and it never reaches embeddings, the vector index or an LLM prompt.
- **Related safeguards:** minimum necessary (the knowledge layer has no need for member data), access controls, and audit controls under the Security Rule (45 CFR 164.312(b)).
- **How the prototype shows it:**
  - A pattern-based PHI scanner runs, with a before/after view and a blocking PHI check.
  - Only made-up data is used.
- **Prototype gap:** the scanner is pattern-based. Production would add a managed detector (for example Presidio or a cloud PHI service), use the full Safe Harbor identifier list, and keep a BAA in place with any model vendor.

### 5.7 SOX and audit logs: every change and every approval can be proven

- **Outcome:** a complete, tamper-evident record of who ingested, edited, approved, published, retired or overrode what, when, and which version each channel served.
- **Where SOX fits:** SOX itself covers internal controls over financial reporting, and knowledge content isn't directly in scope. But the same **IT general controls** that auditors expect from SOX-scoped systems apply well here and are what Internal Audit will ask for:
  - change management (versioned units, approval before release);
  - segregation of duties (maker ≠ checker);
  - access control;
  - a reviewable audit trail.
  Pricing and benefit content also feeds member cost commitments, which raises the stakes.
- **How the prototype shows it:**
  - An audit log of ingest, upload, source changes, governance actions and UAT verdicts.
  - Versioned units (v1 → v2), with citations that name the unit, version, document, source of record and approvers.
- **Prototype gap:** today the log is an editable list capped at 500 entries in a JSON file, and answers served aren't logged per channel. Production needs:
  - an append-only, hash-chained or WORM log;
  - logging of every answer served (unit, version and channel, with no PHI);
  - retention matched to policy (HIPAA documentation retention is 6 years);
  - export for auditors.

## 6. Why now

- **AI is going to every channel.** Each AI channel is only as good, consistent and compliant as the knowledge under it, so this layer is the dependency for every other AI use case.
- **Retrieval alone can't fix an unstructured pile.** The knowledge has to be structured and governed first.
- **AI is now good enough to do the heavy lifting.** It can extract, classify, dedupe and flag drift, while people keep the approval decisions.
- **Every month without a shared layer adds work.** Each new channel builds another private copy of the knowledge that will have to be migrated later.

## 7. Business opportunity (illustrative)

| Lever | Illustrative impact |
|---|---|
| Fewer repeat contacts caused by inconsistent answers | 2–4% fewer repeat calls on pharmacy and benefits topics |
| Shorter advocate handle time (one answer, not a document hunt) | 20–40 seconds saved per knowledge-assisted call |
| Author productivity (write once, not 6+ times) | 50–70% less time on duplicate maintenance |
| Compliance risk (verbatim always exact, provable approvals) | Fewer findings, less time preparing for audits |
| AI delivery speed (channels plug into one API) | New AI channels ship without building their own RAG |

## 8. Scope of this prototype

**In scope:**
- One slice (pharmacy plus related benefits, member and care knowledge bases) on 24 made-up documents.
- Three unit types (article, guided task, verbatim script), tagged to intents, in English and Spanish.
- Readiness checks, maker-checker review, and the Legal and Clinical gates.
- Hybrid retrieval and grounded, cited answers with abstention.
- Drift detection with a proposed v2.
- Several channels plus an API and MCP server.

**Deliberately out of scope:**
- Real SSO and a production database.
- Production-grade PHI detection.
- Live connectors to the content management system or SharePoint.
- Generated (non-extractive) answers.
- Real member, provider or claims data.

## 9. Assumptions

- The source of record for each fact can be named, even if it's spread out today.
- Legal and Clinical approvers will work in a queue instead of over email.
- Knowledge content can be kept free of PHI; member-specific data belongs to channel systems, not the knowledge layer.
- Channels will accept a shared answer contract (answer, citation, verbatim, abstain) instead of owning their own retrieval.

## 10. Success criteria for the demo

1. A messy document visibly becomes more than one type of governed unit.
2. Nothing legal or clinical goes live without the right named approver.
3. The golden questions return one cited answer each, and the unanswerable ones return "I don't know".
4. The same question gives the same unit, version and disclaimer on at least two channels.
5. A source change produces a stale flag and a proposed fix.
6. Every step above shows up in the audit log.

## 11. Open questions (to work through next)

- Which channel is the first production consumer: advocate assist (lower risk, a human in the loop) or member chat?
- Who owns the intent taxonomy, and how does it change?
- What retention period and log format will Internal Audit sign off on?
- How do we handle a unit that two knowledge bases both claim?

---

*Prepared by Vivek Polisetty.*
