# Page 1 · Solution architecture

*Companion to page 1 of `Knowledge and Search - Answer Engine Solution Architecture and design.drawio`: a one-page overview. The detail for every column is in [Page 2 · Production design](2-Production-Design.md).*

**Knowledge and Search / Answer Engine Solution: one governed source of knowledge, one extractive and cited answer on every channel**

![Solution architecture](images/1-solution-architecture.png)

## What it addresses

1. Accuracy
1. Consistency across channels
1. Extractive, not generative
1. Staying current
1. Compliance (incl. HIPAA)
1. Security & audit
1. Metrics dashboard

## The flow, left to right

| # | Column | What happens |
|---|---|---|
| 1 | **Sources** (systems of record) | ServiceNow, SharePoint and Confluence, read-only. The Answer Engine never writes back; changes made in governance return as correction tickets to the document's owner. |
| 2 | **Trigger layer** | Automatic change events (added, modified, removed, moved or permissions changed) · scheduled reconcile · manual human-in-the-loop runs (backfill, re-sync, single item, dry run first) → trigger gateway behind Kong starts one orchestrator workflow per document. |
| 3 | **DataOps pipeline + agents** | 1 Ingest → 2 PHI scan & scrub → 3 Language EN / ES + parity → 4 Remove duplicates → 5 Classify & tag (intent, audience, applicability) → 6 Readiness (dates + drift) → 7 Embed & index (staging). One AI agent per job; the orchestrator keeps the order; GitHub Actions is CI/CD for the pipeline itself. |
| 4 | **Governance** (people decide) | Assemble review package → route & assign (rules) → knowledge reviewer (every unit) → Legal · Clinical (when required) → decide & publish (promote to serving) → audit & evidence. Plus correction tickets to the source and an input guard that blocks PHI typed by people. |
| 5 | **Answer engine** | Channel request (Kong) → understand (PHI scrub, intent) → retrieve (hybrid, published only) → answer or abstain → compose (extractive) → render per channel → log & learn (feedback to governance). Feeds the metrics dashboard. |
| 6 | **Channels** | Advocate desktop · member chat · IVR / voice · SMS & email · member portal & help centre · other AI agents (Answer MCP). Same unit and version everywhere; member data stays in the channel; "I don't know" → human hand-off. |

## Across every column

- **Kong Gateway:** webhook ingress · agent → MCP tools · Kong AI Gateway → BAA-covered LLMs · ticket egress · channel edge.
- **MCP servers:** source connectors · PHI service · knowledge store · vector DB · graph & taxonomy · human tasks & ticketing · Answer MCP (external, read-only).
- **Storage layer:** content (raw zone — the only place PHI may exist, scrubbed zone, knowledge store) · retrieval (vector DB, BM25, knowledge graph, answer cache) · workflow (event bus, workflow state, agent memory) · logs & audit (immutable audit log, answer log, operational logs, metrics warehouse) · platform (secrets, golden set, model and prompt registry).
- **Run, secure & assure:** security & compliance · content & governance · reliability & recovery · operations & cost.

## Legend

| Colour | Meaning |
|---|---|
| Teal / blue / indigo | Source |
| Orange | Trigger |
| Dark grey | Pipeline job |
| Purple | Agent |
| Green | Human gate |
| Dark teal | Answer engine |
| Rust | Channel |
| Navy | Kong |
| Red | Guardrail |

---

*Prepared by Vivek Polisetty.*
