# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
import collections
import os
import sys

import catalog
import confluence
import servicenow
import sharepoint

ROOT = sys.argv[1]
servicenow.build(f"{ROOT}/ServiceNow")
sharepoint.build(f"{ROOT}/SharePoint")
confluence.build(f"{ROOT}/Confluence")
catalog.dump(f"{ROOT}/manifest.json")

E = catalog.ENTRIES
by_type = collections.Counter((e["source"], e["type"]) for e in E)
by_scen = collections.defaultdict(list)
for e in E:
    for s in e["scenarios"]:
        by_scen[s].append(e)

FMT = {"ServiceNow": "JSON record shaped like the ServiceNow Table API (`kb_knowledge`), article body as HTML in `text`",
       "SharePoint": "Real `.docx`, `.pdf`, `.xlsx` and `.csv` files; `_library_metadata.json` per library is a Microsoft Graph-style export (owner, review date, plan year, plans, states, audience, permissions)",
       "Confluence": "Page body in Confluence storage format (`.xhtml`, with `ac:` macros) + page metadata in Confluence REST API shape (`.json`: space, version, labels, restrictions)"}

L = []
w = L.append
w("# Sample raw source documents\n")
w("Made-up source content for **Sample Health Plan** (fictional), arranged the way Step 1 of the production design pulls it: "
  "ServiceNow, SharePoint and Confluence. Use it to test ingestion, PHI scrubbing, de-duplication, classification, readiness, governance and answering.\n")
w("> **Everything here is fictional.** Names, member IDs (`SMP-…`), dates of birth, phone numbers (555-01xx) and SSNs (000-…) are invented. "
  "The organisation, plans and URLs (`*.example.com`) do not exist. Do not add real member, provider or claims data.\n")
w("## Plans, states and dates\n")
w("| Code | Plan | States |\n|---|---|---|")
w("| `GOLD-HMO` | Sample Advantage Gold (HMO) | FL, TX, AZ |\n| `SILVER-PPO` | Sample Advantage Silver (PPO) | FL, TX |\n| `RX-PDP` | Sample Rx Basic (PDP) | FL, TX, AZ |")
w("\nDocuments are dated as of **27 November 2026**. Plan year 2027 starts **1 January 2027**, when Gold Tier 2 moves from **$10 to $12** "
  "(the worked example in the design) and the Gold OTC allowance moves from $75 to $80 per quarter in FL and TX.\n")
w("## What's in each folder\n")
w("| Source | Folder | Documents | Format |\n|---|---|---|---|")
for (src, typ), c in sorted(by_type.items()):
    w(f"| {src} | `{src}/{typ}/` | {c} | {FMT[src]} |")
w(f"\n**Total: {len(E)} documents.** `manifest.json` lists every document with its language, audience, plans, states, dates, intents and scenario tags.\n")
w("## Scenarios built into the data\n")
w("| Scenario | What it tests | Documents |\n|---|---|---|")
for s, desc in catalog.SCENARIOS.items():
    docs = by_scen.get(s, [])
    names = ", ".join(f"`{os.path.basename(e['path'])}`" for e in docs[:6]) + (f" and {len(docs) - 6} more" if len(docs) > 6 else "")
    w(f"| `{s}` | {desc} | {len(docs)}: {names} |")
w("\n## Key cross-source stories\n")
w("1. **$10 → $12 (plan-year change):** ServiceNow `KB0010101` (2026, $10) and its Spanish twin → SharePoint `Rx_Copay_Table_2027_All_Plans.xlsx`, "
  "`Evidence_of_Coverage_2027_Summary_Gold_HMO.docx`, `Annual_Notice_of_Change_2027_Gold_HMO.pdf` and `Pricing_Disclaimer_and_Copay_Notice_2027.docx` ($12 from 1 Jan 2027) "
  "→ Confluence `RB-305` rollover checklist.")
w("2. **Legacy $15 that must not come back:** ServiceNow `KB0010105` (retired), Confluence `FAQ-206`, SharePoint `Legacy_Copay_Grid_2023.pdf`.")
w("3. **Conflict of authority on mail order:** SharePoint `Mail_Order_Pharmacy_Policy_2026.docx` and `Pharmacy_Benefit_Manual_2026_Section4_Pricing.pdf` "
  "(2x, 5–7 days) vs Confluence `FAQ-201` and the 2023 grid (2.5x, 7–10 days).")
w("4. **Plan differences that are not conflicts:** Silver Tier 2 is $15 in 2027 (`Evidence_of_Coverage_2027_Summary_Silver_PPO.docx`); "
  "Arizona Gold OTC is $100 (`OTC_Allowance_by_Plan_and_State_2027.xlsx`).")
w("5. **Exact duplicates:** ServiceNow `KB0010104` = Confluence `FAQ-204`; `Rx_Copay_Table_2026_All_Plans.xlsx` = `Rx_Copay_Table_2026_FINAL_v2_copy.xlsx`.")
w("6. **Paraphrased verbatim:** ServiceNow `KB0030304` rewords the Legal pricing disclaimer; SharePoint `Legal_Memo_Verbatim_Review_RESTRICTED.docx` (Legal-only) asks for it to be withdrawn.")
w("7. **Prompt injection:** ServiceNow `KB0020206` (HTML comment + white text) and Confluence `RB-306` (white text).")
w("8. **Corrupt file:** SharePoint `Formulary_Update_Q1_2027_DRAFT.docx` is a truncated upload.\n")
w("## Regenerating\n")
w("These files are produced by the scripts in `_generator/` (standard-library Python only, no installs). To rebuild everything from the project root:\n\n```bash\ncd \"Prototype/Data Sources/_generator\" && python3 run.py ..\n```\n\nEdit `servicenow.py`, `sharepoint.py` or `confluence.py` to add documents; tag each one with scenarios from `catalog.py`.\n")
open(f"{ROOT}/README.md", "w", encoding="utf-8").write("\n".join(L))
print(len(E), "documents;", dict(by_type))
