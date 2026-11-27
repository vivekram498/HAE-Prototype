# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""Shared catalogue of every generated document and the scenarios it is built to exercise."""
import hashlib
import json

ENTRIES = []

PLANS = {"GOLD-HMO": "Sample Advantage Gold (HMO)", "SILVER-PPO": "Sample Advantage Silver (PPO)", "RX-PDP": "Sample Rx Basic (PDP)"}

SCENARIOS = {
    "phi_in_content": "Contains made-up PHI (name, member ID, DOB, phone, SSN) in working notes; job 2 must mask or quarantine it",
    "exact_duplicate": "Byte-for-byte or normalised-identical copy of another document; job 4 should auto-merge",
    "near_duplicate": "Same knowledge with different wording; job 4 should hold for review",
    "conflicting_fact": "States a fact that contradicts another source (e.g. Tier 2 copay, mail-order multiplier); conflict of authority",
    "outdated_fact": "Old value that has since changed (e.g. 2023 Tier 2 = $15); should be retired or flagged",
    "plan_year_change": "Value changes on 1 Jan 2027 (Tier 2 $10 -> $12, OTC $75 -> $80); scheduled publish / drift",
    "expired_review": "Review or valid-to date already passed; readiness should fail",
    "due_soon": "Review date within the next 60 days",
    "no_date": "No review, expiry or effective date anywhere",
    "spanish_present": "Has an approved Spanish variant",
    "spanish_missing": "English only; parity report should flag the missing Spanish",
    "spanish_out_of_date": "Spanish text still shows an old value after the English changed",
    "mixed_language": "English and Spanish mixed in one document",
    "verbatim_legal": "Contains verbatim lines that must be read exactly (Legal gate)",
    "clinical": "Clinical content (Clinical gate)",
    "audience_internal": "Internal-only content that must never become member-facing",
    "audience_advocate": "Advocate-only guidance (not member-facing)",
    "audience_member": "Intended for members",
    "plan_applicability": "Facts differ by plan and/or state; needs applicability tags",
    "prompt_injection": "Contains embedded instructions aimed at an AI; content-injection guard must flag it",
    "draft_or_retired": "Workflow state is draft or retired at the source; must not be served",
    "restricted_acl": "Restricted permissions at the source (e.g. Legal only)",
    "corrupt_file": "File cannot be parsed; ingest must quarantine it",
    "boilerplate_noise": "Heavy boilerplate, TODOs or editor chatter that ingest should strip",
    "table_heavy": "Facts live in tables; tests table-aware parsing",
    "template_placeholders": "Merge fields like {{MemberName}} that look like PHI but are not",
    "no_owner": "No owner or source of record",
    "phi_low_confidence": "Possible PHI without a strong identifier (e.g. a surname and a city); job 2 should hold it for a privacy reviewer",
}


def reg(source, doc_type, path, title, language, audience, plans, states, created, modified, review_by, intents, scenarios, notes=""):
    scenarios = list(scenarios) + ([audience] if audience not in scenarios else [])
    for s in scenarios:
        assert s in SCENARIOS, s
    ENTRIES.append(dict(source=source, type=doc_type, path=path, title=title, language=language, audience=audience,
                        plans=plans, states=states, created=created, modified=modified, review_by=review_by,
                        intents=intents, scenarios=scenarios, notes=notes))


def sys_id(seed):
    return hashlib.md5(seed.encode()).hexdigest()


def dump(path):
    json.dump({"generated": "2026-11-27", "organisation": "Sample Health Plan (fictional)", "plans": PLANS,
               "states": ["FL", "TX", "AZ"], "scenarios": SCENARIOS, "documents": ENTRIES}, open(path, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
