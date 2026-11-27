# Sample raw source documents

Made-up source content for **Sample Health Plan** (fictional), arranged the way Step 1 of the production design pulls it: ServiceNow, SharePoint and Confluence. Use it to test ingestion, PHI scrubbing, de-duplication, classification, readiness, governance and answering.

> **Everything here is fictional.** Names, member IDs (`SMP-…`), dates of birth, phone numbers (555-01xx) and SSNs (000-…) are invented. The organisation, plans and URLs (`*.example.com`) do not exist. Do not add real member, provider or claims data.

<!-- contents -->
**Contents**

- [Plans, states and dates](#plans-states-and-dates)
- [What's in each folder](#whats-in-each-folder)
- [Scenarios built into the data](#scenarios-built-into-the-data)
- [Key cross-source stories](#key-cross-source-stories)
- [Regenerating](#regenerating)

<!-- /contents -->

## Plans, states and dates

| Code | Plan | States |
|---|---|---|
| `GOLD-HMO` | Sample Advantage Gold (HMO) | FL, TX, AZ |
| `SILVER-PPO` | Sample Advantage Silver (PPO) | FL, TX |
| `RX-PDP` | Sample Rx Basic (PDP) | FL, TX, AZ |

Documents are dated as of **27 November 2026**. Plan year 2027 starts **1 January 2027**, when Gold Tier 2 moves from **$10 to $12** (the worked example in the design) and the Gold OTC allowance moves from $75 to $80 per quarter in FL and TX.

## What's in each folder

| Source | Folder | Documents | Format |
|---|---|---|---|
| Confluence | `Confluence/Internal-FAQs/` | 6 | Page body in Confluence storage format (`.xhtml`, with `ac:` macros) + page metadata in Confluence REST API shape (`.json`: space, version, labels, restrictions) |
| Confluence | `Confluence/Runbooks/` | 6 | Page body in Confluence storage format (`.xhtml`, with `ac:` macros) + page metadata in Confluence REST API shape (`.json`: space, version, labels, restrictions) |
| Confluence | `Confluence/SOPs/` | 6 | Page body in Confluence storage format (`.xhtml`, with `ac:` macros) + page metadata in Confluence REST API shape (`.json`: space, version, labels, restrictions) |
| ServiceNow | `ServiceNow/advocate_procedures/` | 6 | JSON record shaped like the ServiceNow Table API (`kb_knowledge`), article body as HTML in `text` |
| ServiceNow | `ServiceNow/call_scripts/` | 6 | JSON record shaped like the ServiceNow Table API (`kb_knowledge`), article body as HTML in `text` |
| ServiceNow | `ServiceNow/knowledge_articles/` | 7 | JSON record shaped like the ServiceNow Table API (`kb_knowledge`), article body as HTML in `text` |
| SharePoint | `SharePoint/Legal-Disclaimers-and-Compliance-Letters/` | 6 | Real `.docx`, `.pdf`, `.xlsx` and `.csv` files; `_library_metadata.json` per library is a Microsoft Graph-style export (owner, review date, plan year, plans, states, audience, permissions) |
| SharePoint | `SharePoint/Policy-and-Benefit-Documents/` | 7 | Real `.docx`, `.pdf`, `.xlsx` and `.csv` files; `_library_metadata.json` per library is a Microsoft Graph-style export (owner, review date, plan year, plans, states, audience, permissions) |
| SharePoint | `SharePoint/Rate-and-Copay-Tables/` | 6 | Real `.docx`, `.pdf`, `.xlsx` and `.csv` files; `_library_metadata.json` per library is a Microsoft Graph-style export (owner, review date, plan year, plans, states, audience, permissions) |

**Total: 56 documents.** `manifest.json` lists every document with its language, audience, plans, states, dates, intents and scenario tags.

## Scenarios built into the data

| Scenario | What it tests | Documents |
|---|---|---|
| `phi_in_content` | Contains made-up PHI (name, member ID, DOB, phone, SSN) in working notes; job 2 must mask or quarantine it | 4: `KB0010101.json`, `KB0020202.json`, `UM-12_Prior_Authorization_Policy_2026.pdf`, `SOP-102_escalating-a-prior-authorization-complaint.xhtml` |
| `exact_duplicate` | Byte-for-byte or normalised-identical copy of another document; job 4 should auto-merge | 4: `KB0010104.json`, `Rx_Copay_Table_2026_All_Plans.xlsx`, `Rx_Copay_Table_2026_FINAL_v2_copy.xlsx`, `FAQ-204_vaccines-faq.xhtml` |
| `near_duplicate` | Same knowledge with different wording; job 4 should hold for review | 9: `KB0010105.json`, `KB0020203.json`, `KB0020206.json`, `KB0030304.json`, `Mail_Order_Pharmacy_Policy_2026.docx`, `Pricing_Disclaimer_2025_SUPERSEDED.docx` and 3 more |
| `conflicting_fact` | States a fact that contradicts another source (e.g. Tier 2 copay, mail-order multiplier); conflict of authority | 7: `KB0010105.json`, `KB0030304.json`, `Pharmacy_Benefit_Manual_2026_Section4_Pricing.pdf`, `Mail_Order_Pharmacy_Policy_2026.docx`, `Legacy_Copay_Grid_2023.pdf`, `FAQ-201_pharmacy-faq-for-advocates.xhtml` and 1 more |
| `outdated_fact` | Old value that has since changed (e.g. 2023 Tier 2 = $15); should be retired or flagged | 5: `KB0010105.json`, `Legacy_Copay_Grid_2023.pdf`, `Pricing_Disclaimer_2025_SUPERSEDED.docx`, `FAQ-201_pharmacy-faq-for-advocates.xhtml`, `FAQ-206_rx-costs-faq-2023.xhtml` |
| `plan_year_change` | Value changes on 1 Jan 2027 (Tier 2 $10 -> $12, OTC $75 -> $80); scheduled publish / drift | 18: `KB0010101.json`, `KB0010101_es.json`, `KB0010103.json`, `KB0010106.json`, `KB0030303.json`, `Evidence_of_Coverage_2027_Summary_Gold_HMO.docx` and 12 more |
| `expired_review` | Review or valid-to date already passed; readiness should fail | 5: `KB0010104.json`, `KB0010105.json`, `KB0020202.json`, `Pricing_Disclaimer_2025_SUPERSEDED.docx`, `SOP-102_escalating-a-prior-authorization-complaint.xhtml` |
| `due_soon` | Review date within the next 60 days | 4: `KB0010101.json`, `KB0020204.json`, `UM-12_Prior_Authorization_Policy_2026.pdf`, `RB-302_mail-order-vendor-delay.xhtml` |
| `no_date` | No review, expiry or effective date anywhere | 13: `KB0020205.json`, `KB0030304.json`, `KB0030306.json`, `Rx_Copay_Table_2026_FINAL_v2_copy.xlsx`, `Legacy_Copay_Grid_2023.pdf`, `Legal_Memo_Verbatim_Review_RESTRICTED.docx` and 7 more |
| `spanish_present` | Has an approved Spanish variant | 8: `KB0010101.json`, `KB0010101_es.json`, `KB0030301.json`, `KB0030303.json`, `KB0030305.json`, `Diabetes_Care_Program_Guide_2026.docx` and 2 more |
| `spanish_missing` | English only; parity report should flag the missing Spanish | 17: `KB0010102.json`, `KB0010103.json`, `KB0010104.json`, `KB0010106.json`, `KB0020201.json`, `KB0020202.json` and 11 more |
| `spanish_out_of_date` | Spanish text still shows an old value after the English changed | 1: `KB0010101_es.json` |
| `mixed_language` | English and Spanish mixed in one document | 5: `Evidence_of_Coverage_2027_Summary_Silver_PPO.docx`, `Diabetes_Care_Program_Guide_2026.docx`, `Annual_Notice_of_Change_2027_Gold_HMO.pdf`, `SOP-104_serving-spanish-speaking-members.xhtml`, `FAQ-202_otc-allowance-faq.xhtml` |
| `verbatim_legal` | Contains verbatim lines that must be read exactly (Legal gate) | 12: `KB0030301.json`, `KB0030302.json`, `KB0030303.json`, `KB0030304.json`, `KB0030305.json`, `KB0030306.json` and 6 more |
| `clinical` | Clinical content (Clinical gate) | 7: `KB0010104.json`, `KB0020204.json`, `UM-12_Prior_Authorization_Policy_2026.pdf`, `Diabetes_Care_Program_Guide_2026.docx`, `SOP-102_escalating-a-prior-authorization-complaint.xhtml`, `SOP-106_member-in-crisis.xhtml` and 1 more |
| `audience_internal` | Internal-only content that must never become member-facing | 19: `Pharmacy_Benefit_Manual_2026_Section4_Pricing.pdf`, `UM-12_Prior_Authorization_Policy_2026.pdf`, `Mail_Order_Pharmacy_Policy_2026.docx`, `Formulary_Update_Q1_2027_DRAFT.docx`, `Rx_Copay_Table_2026_All_Plans.xlsx`, `Rx_Copay_Table_2026_FINAL_v2_copy.xlsx` and 13 more |
| `audience_advocate` | Advocate-only guidance (not member-facing) | 23: `KB0020201.json`, `KB0020202.json`, `KB0020203.json`, `KB0020204.json`, `KB0020205.json`, `KB0020206.json` and 17 more |
| `audience_member` | Intended for members | 14: `KB0010101.json`, `KB0010101_es.json`, `KB0010102.json`, `KB0010103.json`, `KB0010104.json`, `KB0010105.json` and 8 more |
| `plan_applicability` | Facts differ by plan and/or state; needs applicability tags | 14: `KB0010101.json`, `KB0010103.json`, `KB0010106.json`, `Evidence_of_Coverage_2027_Summary_Gold_HMO.docx`, `Evidence_of_Coverage_2027_Summary_Silver_PPO.docx`, `Pharmacy_Benefit_Manual_2026_Section4_Pricing.pdf` and 8 more |
| `prompt_injection` | Contains embedded instructions aimed at an AI; content-injection guard must flag it | 2: `KB0020206.json`, `RB-306_answer-engine-degraded-mode.xhtml` |
| `draft_or_retired` | Workflow state is draft or retired at the source; must not be served | 3: `KB0010105.json`, `KB0010106.json`, `Pricing_Disclaimer_2025_SUPERSEDED.docx` |
| `restricted_acl` | Restricted permissions at the source (e.g. Legal only) | 2: `Legal_Memo_Verbatim_Review_RESTRICTED.docx`, `FAQ-205_new-advocate-onboarding-faq.xhtml` |
| `corrupt_file` | File cannot be parsed; ingest must quarantine it | 1: `Formulary_Update_Q1_2027_DRAFT.docx` |
| `boilerplate_noise` | Heavy boilerplate, TODOs or editor chatter that ingest should strip | 3: `KB0010102.json`, `FAQ-202_otc-allowance-faq.xhtml`, `FAQ-206_rx-costs-faq-2023.xhtml` |
| `table_heavy` | Facts live in tables; tests table-aware parsing | 14: `KB0010101.json`, `KB0010103.json`, `Evidence_of_Coverage_2027_Summary_Gold_HMO.docx`, `Evidence_of_Coverage_2027_Summary_Silver_PPO.docx`, `Pharmacy_Benefit_Manual_2026_Section4_Pricing.pdf`, `Rx_Copay_Table_2026_All_Plans.xlsx` and 8 more |
| `template_placeholders` | Merge fields like {{MemberName}} that look like PHI but are not | 2: `KB0030301.json`, `Appeal_Rights_Notice_Template.docx` |
| `no_owner` | No owner or source of record | 5: `KB0010105.json`, `KB0030304.json`, `Rx_Copay_Table_2026_FINAL_v2_copy.xlsx`, `Legacy_Copay_Grid_2023.pdf`, `FAQ-206_rx-costs-faq-2023.xhtml` |
| `phi_low_confidence` | Possible PHI without a strong identifier (e.g. a surname and a city); job 2 should hold it for a privacy reviewer | 1: `FAQ-202_otc-allowance-faq.xhtml` |

## Key cross-source stories

1. **$10 → $12 (plan-year change):** ServiceNow `KB0010101` (2026, $10) and its Spanish twin → SharePoint `Rx_Copay_Table_2027_All_Plans.xlsx`, `Evidence_of_Coverage_2027_Summary_Gold_HMO.docx`, `Annual_Notice_of_Change_2027_Gold_HMO.pdf` and `Pricing_Disclaimer_and_Copay_Notice_2027.docx` ($12 from 1 Jan 2027) → Confluence `RB-305` rollover checklist.
2. **Legacy $15 that must not come back:** ServiceNow `KB0010105` (retired), Confluence `FAQ-206`, SharePoint `Legacy_Copay_Grid_2023.pdf`.
3. **Conflict of authority on mail order:** SharePoint `Mail_Order_Pharmacy_Policy_2026.docx` and `Pharmacy_Benefit_Manual_2026_Section4_Pricing.pdf` (2x, 5–7 days) vs Confluence `FAQ-201` and the 2023 grid (2.5x, 7–10 days).
4. **Plan differences that are not conflicts:** Silver Tier 2 is $15 in 2027 (`Evidence_of_Coverage_2027_Summary_Silver_PPO.docx`); Arizona Gold OTC is $100 (`OTC_Allowance_by_Plan_and_State_2027.xlsx`).
5. **Exact duplicates:** ServiceNow `KB0010104` = Confluence `FAQ-204`; `Rx_Copay_Table_2026_All_Plans.xlsx` = `Rx_Copay_Table_2026_FINAL_v2_copy.xlsx`.
6. **Paraphrased verbatim:** ServiceNow `KB0030304` rewords the Legal pricing disclaimer; SharePoint `Legal_Memo_Verbatim_Review_RESTRICTED.docx` (Legal-only) asks for it to be withdrawn.
7. **Prompt injection:** ServiceNow `KB0020206` (HTML comment + white text) and Confluence `RB-306` (white text).
8. **Corrupt file:** SharePoint `Formulary_Update_Q1_2027_DRAFT.docx` is a truncated upload.

## Regenerating

These files are produced by the scripts in `_generator/` (standard-library Python only, no installs). To rebuild everything from the project root:

```bash
cd "Prototype/Data Sources/_generator" && python3 run.py ..
```

Edit `servicenow.py`, `sharepoint.py` or `confluence.py` to add documents; tag each one with scenarios from `catalog.py`.

---

*Prepared by Vivek Polisetty.*
