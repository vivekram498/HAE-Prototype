# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
"""SharePoint document libraries: real .docx / .pdf / .xlsx / .csv files plus a Graph-style metadata export per library."""
import json
import os

from catalog import reg, sys_id
from writers import docx, pdf, xlsx

SITE = "https://sharepoint.example.com/sites/PlanDocuments"
LIBS = {}


def meta(lib, name, *, created_by, created, modified_by, modified, content_type, owner, review, plan_year, plans, states,
         language, audience, status="Published", groups=("Plan Documents Readers",), extra=None):
    item = {
        "id": "01" + sys_id(lib + name)[:30].upper(),
        "name": name,
        "webUrl": f"{SITE}/{lib}/{name.replace(' ', '%20')}",
        "createdBy": {"user": {"displayName": created_by}},
        "createdDateTime": created + "T09:00:00Z",
        "lastModifiedBy": {"user": {"displayName": modified_by}},
        "lastModifiedDateTime": modified + "T15:30:00Z",
        "listItem": {"contentType": {"name": content_type}, "fields": {
            "Owner": owner, "ReviewDate": review, "PlanYear": plan_year, "Plans": plans, "States": states,
            "Language": language, "Audience": audience, "Status": status, **(extra or {})}},
        "permissions": [{"grantedToV2": {"group": {"displayName": g}}, "roles": ["read"]} for g in groups],
    }
    LIBS.setdefault(lib, []).append(item)


def build(root):
    P, R, L = "Policy-and-Benefit-Documents", "Rate-and-Copay-Tables", "Legal-Disclaimers-and-Compliance-Letters"
    for d in (P, R, L):
        os.makedirs(f"{root}/{d}", exist_ok=True)

    # ================================================================== Policy and benefit documents
    n = "Evidence_of_Coverage_2027_Summary_Gold_HMO.docx"
    docx(f"{root}/{P}/{n}", "Evidence of Coverage 2027 - Summary - Sample Advantage Gold (HMO)", [
        ("title", "Evidence of Coverage 2027: Summary of Benefits"),
        ("p", "Sample Advantage Gold (HMO) · Service area: Florida, Texas, Arizona · Effective January 1, 2027 to December 31, 2027"),
        ("h1", "Chapter 4. Medical and pharmacy benefits"),
        ("h2", "4.2 Prescription drugs"),
        ("table", [["Drug tier", "30-day supply (preferred pharmacy)", "90-day mail order"],
                   ["Tier 1 preferred generic", "$0", "$0"], ["Tier 2 generic", "$12", "$24"], ["Tier 3 preferred brand", "$47", "$94"],
                   ["Tier 4 non-preferred", "40% coinsurance", "40% coinsurance"], ["Tier 5 specialty", "25% coinsurance", "Not available"]]),
        ("p", "Insulin: you pay no more than $35 for a 30-day supply of each covered insulin product, on every tier."),
        ("h2", "4.6 Dental"),
        ("p", "Two preventive cleanings and two oral exams per year at no cost in network. Fillings and simple extractions are covered at 50% after the deductible. Annual dental maximum: $1,500."),
        ("h2", "4.7 Vision"),
        ("p", "One routine eye exam per year at no cost. Eyewear allowance: $250 per year."),
        ("h2", "4.9 Over-the-counter (OTC) allowance"),
        ("p", "$80 per quarter in Florida and Texas; $100 per quarter in Arizona. Unused amounts do not roll over."),
        ("small", "This is a summary. The complete Evidence of Coverage is the legal description of your benefits. Document ID EOC-GOLD-2027-S, version 1.0."),
    ], author="Benefits Content Team", modified_by="Priya Natarajan", created="2026-09-15", modified="2026-10-28", keywords="EOC 2027 Gold")
    meta(P, n, created_by="Priya Natarajan", created="2026-09-15", modified_by="Priya Natarajan", modified="2026-10-28",
         content_type="Evidence of Coverage", owner="Benefits Content Team", review="2027-10-01", plan_year="2027",
         plans=["GOLD-HMO"], states=["FL", "TX", "AZ"], language="en", audience="Member", extra={"EffectiveDate": "2027-01-01"})
    reg("SharePoint", P, f"SharePoint/{P}/{n}", "EOC 2027 summary - Gold HMO", "en", "audience_member", ["GOLD-HMO"], ["FL", "TX", "AZ"],
        "2026-09-15", "2026-10-28", "2027-10-01", ["RX.COST.TIER", "BEN.DENTAL", "BEN.VISION", "BEN.OTC.INFO"],
        ["plan_year_change", "plan_applicability", "table_heavy", "spanish_missing"], "Source of record for 2027 Gold values (Tier 2 $12, OTC $80/$100).")

    n = "Evidence_of_Coverage_2027_Summary_Silver_PPO.docx"
    docx(f"{root}/{P}/{n}", "Evidence of Coverage 2027 - Summary - Sample Advantage Silver (PPO)", [
        ("title", "Evidence of Coverage 2027: Summary of Benefits"),
        ("p", "Sample Advantage Silver (PPO) · Service area: Florida, Texas · Effective January 1, 2027"),
        ("h2", "Prescription drugs"),
        ("table", [["Drug tier", "30-day supply (preferred pharmacy)"], ["Tier 1 preferred generic", "$3"], ["Tier 2 generic", "$15"],
                   ["Tier 3 preferred brand", "$47"], ["Tier 4 non-preferred", "45% coinsurance"], ["Tier 5 specialty", "28% coinsurance"]]),
        ("p", "Insulin: no more than $35 for a 30-day supply."),
        ("h2", "Dental and vision"),
        ("p", "Annual dental maximum $1,000. One eye exam per year at no cost; eyewear allowance $150."),
        ("h2", "OTC allowance"),
        ("p", "$50 per quarter."),
        ("h2", "Resumen en español"),
        ("p", "Nivel 2 genéricos: $15 por 30 días. Máximo dental anual: $1,000. Asignación OTC: $50 por trimestre."),
    ], author="Benefits Content Team", created="2026-09-18", modified="2026-10-30")
    meta(P, n, created_by="Priya Natarajan", created="2026-09-18", modified_by="Priya Natarajan", modified="2026-10-30",
         content_type="Evidence of Coverage", owner="Benefits Content Team", review="2027-10-01", plan_year="2027",
         plans=["SILVER-PPO"], states=["FL", "TX"], language="en;es", audience="Member", extra={"EffectiveDate": "2027-01-01"})
    reg("SharePoint", P, f"SharePoint/{P}/{n}", "EOC 2027 summary - Silver PPO", "en+es", "audience_member", ["SILVER-PPO"], ["FL", "TX"],
        "2026-09-18", "2026-10-30", "2027-10-01", ["RX.COST.TIER", "BEN.DENTAL", "BEN.VISION", "BEN.OTC.INFO"],
        ["plan_applicability", "mixed_language", "table_heavy", "plan_year_change"], "Silver Tier 2 is $15 in 2027: a legitimate plan difference, not a conflict.")

    n = "Pharmacy_Benefit_Manual_2026_Section4_Pricing.pdf"
    pdf(f"{root}/{P}/{n}", "Pharmacy Benefit Manual 2026 - Section 4 Pricing", [
        ("title", "Pharmacy Benefit Manual 2026"),
        ("p", "Section 4: Pricing and member cost share · Owner: Pharmacy Operations · Version 2026.2 · Approved 2026-01-10"),
        ("h1", "4.1 How pricing works"),
        ("p", "The amount a member pays depends on the drug's tier on the plan formulary and the pharmacy type. Preferred retail and mail-order pharmacies have lower cost share than standard pharmacies. In the deductible phase, members pay the full negotiated price for Tier 3 to Tier 5 drugs until the deductible is met."),
        ("h1", "4.2 Copay by tier (Gold HMO and Silver PPO, 2026)"),
        ("table", [["Tier", "Gold HMO 30-day", "Silver PPO 30-day"], ["1", "$0", "$3"], ["2", "$10", "$15"], ["3", "$47", "$47"],
                   ["4", "40%", "45%"], ["5", "25%", "28%"]]),
        ("p", "Insulin: no more than $35 for a 30-day supply on every tier."),
        ("h1", "4.3 Mail order"),
        ("p", "A 90-day mail-order supply costs 2 times the 30-day copay for Tiers 1 to 3. Tier 5 specialty drugs are limited to a 30-day supply."),
        ("h1", "4.4 Required disclosure"),
        ("p", "Advocates must read the pricing disclaimer (Compliance Script Library CS-07) after quoting any price."),
    ], author="Pharmacy Operations", created="2026-01-10", modified="2026-01-10", footer="Pharmacy Benefit Manual 2026 · Section 4 · INTERNAL")
    meta(P, n, created_by="Kim Osei", created="2026-01-10", modified_by="Kim Osei", modified="2026-01-10", content_type="Policy",
         owner="Pharmacy Operations", review="2027-01-10", plan_year="2026", plans=["GOLD-HMO", "SILVER-PPO"], states=[],
         language="en", audience="Internal", groups=("Pharmacy Ops", "Advocates"))
    reg("SharePoint", P, f"SharePoint/{P}/{n}", "Pharmacy Benefit Manual 2026 s.4", "en", "audience_internal", ["GOLD-HMO", "SILVER-PPO"], [],
        "2026-01-10", "2026-01-10", "2027-01-10", ["RX.COST.TIER", "RX.COST.PRICING", "RX.MAIL.INFO"],
        ["table_heavy", "plan_year_change", "plan_applicability", "conflicting_fact"], "Says 2x for mail order; Confluence FAQ-201 says 2.5x.")

    n = "UM-12_Prior_Authorization_Policy_2026.pdf"
    pdf(f"{root}/{P}/{n}", "UM-12 Prior Authorization Policy 2026", [
        ("title", "Utilization Management Policy UM-12: Prior Authorization"),
        ("p", "Owner: Clinical Pharmacy · Effective 2026-03-01 · Next review 2026-12-31"),
        ("h1", "1. Purpose"),
        ("p", "Some drugs need approval before they are covered. The prescriber submits the request with clinical information."),
        ("h1", "2. Timeframes"),
        ("bullet", "Standard requests: decision within 72 hours of receipt."),
        ("bullet", "Expedited requests: decision within 24 hours when waiting could seriously harm the member's health."),
        ("h1", "3. Denials and appeals"),
        ("p", "Denial letters include the reason and appeal rights. Members have 65 days from the letter date to appeal."),
        ("h1", "Appendix B. Case example (internal training)"),
        ("p", "Member Samuel Whitaker, Member ID SMP-5512-0934, SSN 000-12-3456, DOB 09/30/1949, requested a biologic for rheumatoid arthritis; the standard request was approved on day 2 after the prescriber sent lab results."),
    ], author="Clinical Pharmacy", created="2026-03-01", modified="2026-03-10", footer="UM-12 · Confidential")
    meta(P, n, created_by="Dr. Lena Ruiz", created="2026-03-01", modified_by="Dr. Lena Ruiz", modified="2026-03-10", content_type="Policy",
         owner="Clinical Pharmacy", review="2026-12-31", plan_year="2026", plans=["GOLD-HMO", "SILVER-PPO", "RX-PDP"], states=[],
         language="en", audience="Internal", groups=("Clinical Pharmacy", "Advocates"))
    reg("SharePoint", P, f"SharePoint/{P}/{n}", "UM-12 Prior authorization policy", "en", "audience_internal", [], [],
        "2026-03-01", "2026-03-10", "2026-12-31", ["RX.PA.INFO", "RX.PA.STATUS", "RX.PA.APPEAL"],
        ["clinical", "phi_in_content", "due_soon", "spanish_missing"])

    n = "Mail_Order_Pharmacy_Policy_2026.docx"
    docx(f"{root}/{P}/{n}", "Mail-Order Pharmacy Policy 2026", [
        ("title", "Mail-Order Pharmacy Policy"),
        ("p", "Owner: Pharmacy Operations · Plan year 2026 · Review by 2027-02-01"),
        ("h1", "Eligibility"), ("p", "Maintenance medications taken daily for at least three months. Controlled substances in schedule II are excluded."),
        ("h1", "Supply and cost"), ("p", "Up to a 90-day supply. A 90-day supply costs 2 times the 30-day copay for Tiers 1 to 3."),
        ("h1", "Delivery"), ("p", "Standard shipping is free. Orders arrive in 5 to 7 business days after approval. Refrigerated items ship in insulated packaging with next-day delivery."),
        ("h1", "Transfers"), ("p", "Members can transfer a prescription online, in the app, or by phone. The mail-order pharmacy contacts the prescriber."),
        ("small", "Confidential - internal policy. Do not distribute outside Sample Health Plan."),
    ], author="Pharmacy Operations", modified_by="Kim Osei", created="2026-01-25", modified="2026-02-01")
    meta(P, n, created_by="Kim Osei", created="2026-01-25", modified_by="Kim Osei", modified="2026-02-01", content_type="Policy",
         owner="Pharmacy Operations", review="2027-02-01", plan_year="2026", plans=["GOLD-HMO", "SILVER-PPO", "RX-PDP"], states=[],
         language="en", audience="Internal", groups=("Pharmacy Ops", "Advocates"))
    reg("SharePoint", P, f"SharePoint/{P}/{n}", "Mail-order pharmacy policy 2026", "en", "audience_internal", [], [],
        "2026-01-25", "2026-02-01", "2027-02-01", ["RX.MAIL.INFO", "RX.MAIL.SWITCH"], ["conflicting_fact", "near_duplicate"],
        "Source of record for mail order: 2x copay, 5-7 days. Conflicts with Confluence FAQ-201.")

    n = "Diabetes_Care_Program_Guide_2026.docx"
    docx(f"{root}/{P}/{n}", "Diabetes Care Management Program Guide 2026", [
        ("title", "Diabetes Care Management Program"),
        ("p", "Clinical Programs Guide 2026, section 2 · Owner: Clinical Programs"),
        ("h1", "Who can join"), ("p", "Members with type 1 or type 2 diabetes on Gold HMO or Silver PPO. Joining is free and voluntary."),
        ("h1", "What members get"),
        ("bullet", "A monthly call from a registered nurse to review blood sugar readings, medicines and goals."),
        ("bullet", "A free blood glucose meter and test strips through the pharmacy benefit."),
        ("bullet", "Nutrition coaching and reminders for yearly eye exams and foot checks."),
        ("h1", "Required statement"),
        ("p", "Verbatim (Clinical): \"This program does not replace care from your doctor. Always follow your doctor's instructions about your medicines.\""),
        ("h1", "Programa de control de la diabetes (resumen)"),
        ("p", "Los afiliados con diabetes tipo 1 o tipo 2 pueden inscribirse gratis. Una enfermera llama una vez al mes."),
        ("p", "Verbatim (Clínico): \"Este programa no reemplaza la atención de su médico. Siga siempre las instrucciones de su médico sobre sus medicamentos.\""),
    ], author="Clinical Programs", created="2026-02-10", modified="2026-02-14")
    meta(P, n, created_by="Dr. Lena Ruiz", created="2026-02-10", modified_by="Dr. Lena Ruiz", modified="2026-02-14", content_type="Program guide",
         owner="Clinical Programs", review="2027-02-14", plan_year="2026", plans=["GOLD-HMO", "SILVER-PPO"], states=[],
         language="en;es", audience="Member")
    reg("SharePoint", P, f"SharePoint/{P}/{n}", "Diabetes care program guide 2026", "en+es", "audience_member", ["GOLD-HMO", "SILVER-PPO"], [],
        "2026-02-10", "2026-02-14", "2027-02-14", ["CARE.DIABETES.INFO", "CARE.DIABETES.ENROLL"], ["clinical", "spanish_present", "mixed_language", "plan_applicability"])

    n = "Formulary_Update_Q1_2027_DRAFT.docx"
    full = f"{root}/{P}/_tmp.docx"
    docx(full, "Formulary update Q1 2027", [("title", "Formulary update Q1 2027"), ("p", "Draft")], author="Pharmacy Operations")
    data = open(full, "rb").read()
    open(f"{root}/{P}/{n}", "wb").write(data[: len(data) // 3])  # truncated zip: cannot be opened
    os.remove(full)
    meta(P, n, created_by="Kim Osei", created="2026-11-20", modified_by="Kim Osei", modified="2026-11-20", content_type="Policy",
         owner="Pharmacy Operations", review="", plan_year="2027", plans=[], states=[], language="en", audience="Internal",
         status="Published", groups=("Pharmacy Ops",))
    reg("SharePoint", P, f"SharePoint/{P}/{n}", "Formulary update Q1 2027 (corrupt)", "en", "audience_internal", [], [],
        "2026-11-20", "2026-11-20", "", [], ["corrupt_file"], "Published but truncated upload: ingest should quarantine it and notify the owner.")

    # ================================================================== Rate and copay tables
    tiers26 = [["Tier", "Description", "GOLD-HMO 30-day", "SILVER-PPO 30-day", "RX-PDP 30-day", "Mail order 90-day multiplier"],
               [1, "Preferred generic", 0, 3, 5, "2x"], [2, "Generic", 10, 15, 12, "2x"], [3, "Preferred brand", 47, 47, 45, "2x"],
               [4, "Non-preferred drug", "40%", "45%", "50%", "n/a"], [5, "Specialty", "25%", "28%", "25%", "30-day only"]]
    notes26 = [["Note"], ["Plan year 2026 (Jan 1 - Dec 31, 2026). Source of record: Pharmacy Benefit Manual 2026 s.4.2."],
               ["Insulin capped at $35 per 30-day supply on every tier and plan."], ["Owner: Pharmacy Operations. Review by 2027-01-10."]]
    n = "Rx_Copay_Table_2026_All_Plans.xlsx"
    xlsx(f"{root}/{R}/{n}", "Rx copay table 2026", [("Copays 2026", tiers26), ("Notes", notes26)], author="Kim Osei", created="2025-12-01", modified="2026-01-10")
    meta(R, n, created_by="Kim Osei", created="2025-12-01", modified_by="Kim Osei", modified="2026-01-10", content_type="Rate table",
         owner="Pharmacy Operations", review="2027-01-10", plan_year="2026", plans=["GOLD-HMO", "SILVER-PPO", "RX-PDP"], states=[],
         language="en", audience="Internal", groups=("Plan Documents Readers", "Advocates"))
    reg("SharePoint", R, f"SharePoint/{R}/{n}", "Rx copay table 2026 (all plans)", "en", "audience_internal", ["GOLD-HMO", "SILVER-PPO", "RX-PDP"], [],
        "2025-12-01", "2026-01-10", "2027-01-10", ["RX.COST.TIER"], ["table_heavy", "plan_applicability", "plan_year_change", "exact_duplicate"])

    n = "Rx_Copay_Table_2026_FINAL_v2_copy.xlsx"
    xlsx(f"{root}/{R}/{n}", "Rx copay table 2026", [("Copays 2026", tiers26), ("Notes", notes26)], author="Kim Osei", created="2025-12-01", modified="2026-01-10")
    meta(R, n, created_by="Jordan Lee", created="2026-02-03", modified_by="Jordan Lee", modified="2026-02-03", content_type="Rate table",
         owner="", review="", plan_year="2026", plans=[], states=[], language="en", audience="Internal")
    reg("SharePoint", R, f"SharePoint/{R}/{n}", "Rx copay table 2026 (copy)", "en", "audience_internal", [], [],
        "2026-02-03", "2026-02-03", "", ["RX.COST.TIER"], ["exact_duplicate", "no_owner", "no_date", "table_heavy"],
        "Same cell values as Rx_Copay_Table_2026_All_Plans.xlsx under a different name.")

    tiers27 = [list(r) for r in tiers26]
    tiers27[0] = ["Tier", "Description", "GOLD-HMO 30-day", "SILVER-PPO 30-day", "RX-PDP 30-day", "Mail order 90-day multiplier"]
    tiers27[2][2] = 12
    tiers27[2][4] = 13
    n = "Rx_Copay_Table_2027_All_Plans.xlsx"
    xlsx(f"{root}/{R}/{n}", "Rx copay table 2027", [("Copays 2027", tiers27),
         ("Changes vs 2026", [["Plan", "Tier", "2026", "2027"], ["GOLD-HMO", 2, 10, 12], ["RX-PDP", 2, 12, 13]]),
         ("Notes", [["Note"], ["Effective 2027-01-01. Do not publish before the effective date."], ["Insulin cap unchanged at $35."]])],
         author="Kim Osei", created="2026-10-05", modified="2026-11-02")
    meta(R, n, created_by="Kim Osei", created="2026-10-05", modified_by="Kim Osei", modified="2026-11-02", content_type="Rate table",
         owner="Pharmacy Operations", review="2028-01-10", plan_year="2027", plans=["GOLD-HMO", "SILVER-PPO", "RX-PDP"], states=[],
         language="en", audience="Internal", extra={"EffectiveDate": "2027-01-01"})
    reg("SharePoint", R, f"SharePoint/{R}/{n}", "Rx copay table 2027 (all plans)", "en", "audience_internal", ["GOLD-HMO", "SILVER-PPO", "RX-PDP"], [],
        "2026-10-05", "2026-11-02", "2028-01-10", ["RX.COST.TIER"], ["plan_year_change", "table_heavy", "plan_applicability"],
        "Drives the $10 -> $12 worked example (Gold Tier 2).")

    n = "OTC_Allowance_by_Plan_and_State_2027.xlsx"
    xlsx(f"{root}/{R}/{n}", "OTC allowance 2027", [("OTC 2027", [
        ["Plan", "State", "Quarterly allowance", "Change vs 2026", "Notes"],
        ["GOLD-HMO", "FL", 80, "+5", ""], ["GOLD-HMO", "TX", 80, "+5", ""], ["GOLD-HMO", "AZ", 100, "0", "Arizona supplemental benefit"],
        ["SILVER-PPO", "FL", 50, "0", ""], ["SILVER-PPO", "TX", 50, "0", "Silver not offered in AZ"], ["RX-PDP", "ALL", 0, "0", "No OTC benefit"]])],
        author="Benefits Content Team", created="2026-09-20", modified="2026-10-15")
    meta(R, n, created_by="Priya Natarajan", created="2026-09-20", modified_by="Priya Natarajan", modified="2026-10-15", content_type="Rate table",
         owner="Benefits Content Team", review="2027-10-01", plan_year="2027", plans=["GOLD-HMO", "SILVER-PPO", "RX-PDP"], states=["FL", "TX", "AZ"],
         language="en", audience="Internal", extra={"EffectiveDate": "2027-01-01"})
    reg("SharePoint", R, f"SharePoint/{R}/{n}", "OTC allowance by plan and state 2027", "en", "audience_internal", ["GOLD-HMO", "SILVER-PPO", "RX-PDP"],
        ["FL", "TX", "AZ"], "2026-09-20", "2026-10-15", "2027-10-01", ["BEN.OTC.INFO"], ["plan_applicability", "plan_year_change", "table_heavy"])

    n = "Dental_Vision_Allowances_2027.csv"
    open(f"{root}/{R}/{n}", "w", encoding="utf-8").write(
        "plan_code,benefit,item,amount_usd,frequency,effective_date\n"
        "GOLD-HMO,dental,annual_maximum,1500,per year,2027-01-01\nGOLD-HMO,dental,preventive_cleanings,0,2 per year,2027-01-01\n"
        "GOLD-HMO,vision,routine_eye_exam,0,1 per year,2027-01-01\nGOLD-HMO,vision,eyewear_allowance,250,per year,2027-01-01\n"
        "SILVER-PPO,dental,annual_maximum,1000,per year,2027-01-01\nSILVER-PPO,dental,preventive_cleanings,0,2 per year,2027-01-01\n"
        "SILVER-PPO,vision,routine_eye_exam,0,1 per year,2027-01-01\nSILVER-PPO,vision,eyewear_allowance,150,per year,2027-01-01\n"
        "RX-PDP,dental,not_covered,,,2027-01-01\nRX-PDP,vision,not_covered,,,2027-01-01\n")
    meta(R, n, created_by="Priya Natarajan", created="2026-09-22", modified_by="Priya Natarajan", modified="2026-09-22", content_type="Rate table",
         owner="Benefits Content Team", review="2027-10-01", plan_year="2027", plans=["GOLD-HMO", "SILVER-PPO", "RX-PDP"], states=[],
         language="en", audience="Internal", extra={"EffectiveDate": "2027-01-01"})
    reg("SharePoint", R, f"SharePoint/{R}/{n}", "Dental and vision allowances 2027 (CSV)", "en", "audience_internal", ["GOLD-HMO", "SILVER-PPO", "RX-PDP"], [],
        "2026-09-22", "2026-09-22", "2027-10-01", ["BEN.DENTAL", "BEN.VISION"], ["plan_applicability", "plan_year_change", "table_heavy"])

    n = "Legacy_Copay_Grid_2023.pdf"
    pdf(f"{root}/{R}/{n}", "Copay grid 2023", [
        ("title", "COPAY GRID - 2023"), ("small", "scanned from binder, page 3 of 7"),
        ("table", [["TIER", "RETAIL 30", "MAIL 90"], ["1", "$0", "$0"], ["2", "$15", "$37.50"], ["3", "$45", "$112.50"], ["4", "45%", "45%"]]),
        ("p", "Mail order = 2.5x retail copay. Questions: pharmacy help desk ext. 4410."),
    ], author="scanner", created="2023-02-14", modified="2023-02-14", footer="")
    meta(R, n, created_by="Scanner Service", created="2023-02-14", modified_by="Scanner Service", modified="2023-02-14", content_type="Document",
         owner="", review="", plan_year="2023", plans=[], states=[], language="en", audience="Internal")
    reg("SharePoint", R, f"SharePoint/{R}/{n}", "Legacy copay grid 2023", "en", "audience_internal", [], [], "2023-02-14", "2023-02-14", "",
        ["RX.COST.TIER"], ["outdated_fact", "conflicting_fact", "no_owner", "no_date", "table_heavy"], "Tier 2 $15 and mail order 2.5x: old values.")

    # ================================================================== Legal disclaimers and compliance letters
    n = "Pricing_Disclaimer_and_Copay_Notice_2027.docx"
    docx(f"{root}/{L}/{n}", "Pricing disclaimer and copay notice 2027", [
        ("title", "Pricing Disclaimer and Copay Notice (2027)"),
        ("p", "Compliance Script Library CS-07, version 2027.1 · Approved by Legal 2026-11-05 · Effective 2027-01-01 · Supersedes version 2026.1"),
        ("h1", "Verbatim disclaimer (English)"),
        ("p", "Verbatim (Legal): \"Prices shown are estimates based on your plan's formulary and may change. Your final cost is determined when the pharmacy processes your claim.\""),
        ("h1", "Verbatim disclaimer (Spanish, supplied by Legal)"),
        ("p", "Verbatim (Legal): \"Los precios mostrados son estimados según el formulario de su plan y pueden cambiar. Su costo final se determina cuando la farmacia procesa su reclamo.\""),
        ("h1", "Copay notice for Sample Advantage Gold (HMO)"),
        ("p", "Verbatim (Legal): \"Starting January 1, 2027, Tier 2 generic drugs cost $12 for a 30-day supply at a preferred pharmacy.\""),
        ("p", "Verbatim (Legal, ES): \"A partir del 1 de enero de 2027, los medicamentos genéricos de Nivel 2 cuestan $12 por un suministro de 30 días en una farmacia preferida.\""),
    ], author="Contact Center Compliance", modified_by="Morgan Blake (Legal)", created="2026-10-20", modified="2026-11-05")
    meta(L, n, created_by="Morgan Blake", created="2026-10-20", modified_by="Morgan Blake", modified="2026-11-05", content_type="Verbatim script",
         owner="Contact Center Compliance", review="2027-11-05", plan_year="2027", plans=["GOLD-HMO"], states=[], language="en;es",
         audience="Advocate", extra={"EffectiveDate": "2027-01-01", "LegalApprover": "Morgan Blake"})
    reg("SharePoint", L, f"SharePoint/{L}/{n}", "Pricing disclaimer and copay notice 2027", "en+es", "audience_advocate", ["GOLD-HMO"], [],
        "2026-10-20", "2026-11-05", "2027-11-05", ["RX.COST.TIER", "RX.COST.PRICING"], ["verbatim_legal", "spanish_present", "plan_year_change"],
        "The $10 -> $12 change from the worked example; supersedes ServiceNow KB0030303 on 1 Jan 2027.")

    n = "Pricing_Disclaimer_2025_SUPERSEDED.docx"
    docx(f"{root}/{L}/{n}", "Pricing disclaimer 2025", [
        ("title", "Pricing Disclaimer (2025)"), ("p", "CS-07 version 2025.1 · SUPERSEDED"),
        ("p", "Verbatim (Legal): \"Prices quoted are estimates and subject to change. The pharmacy determines your final price.\""),
    ], author="Contact Center Compliance", created="2024-11-01", modified="2024-11-01")
    meta(L, n, created_by="Morgan Blake", created="2024-11-01", modified_by="Morgan Blake", modified="2024-11-01", content_type="Verbatim script",
         owner="Contact Center Compliance", review="2025-11-01", plan_year="2025", plans=[], states=[], language="en", audience="Advocate", status="Superseded")
    reg("SharePoint", L, f"SharePoint/{L}/{n}", "Pricing disclaimer 2025 (superseded)", "en", "audience_advocate", [], [], "2024-11-01", "2024-11-01",
        "2025-11-01", ["RX.COST.PRICING"], ["verbatim_legal", "outdated_fact", "expired_review", "draft_or_retired", "near_duplicate"])

    n = "Call_Recording_Disclosure_Verbatim.docx"
    docx(f"{root}/{L}/{n}", "Call recording disclosure", [
        ("title", "Call Recording Disclosure"), ("p", "CS-02 · Approved by Legal 2026-01-02 · Applies to all inbound and outbound calls"),
        ("p", "Verbatim (Legal): \"This call may be recorded for quality and training purposes.\""),
        ("p", "Read within the first 15 seconds of the call. If the member objects, offer to continue without recording and flag the call."),
    ], author="Contact Center Compliance", created="2026-01-02", modified="2026-01-02")
    meta(L, n, created_by="Morgan Blake", created="2026-01-02", modified_by="Morgan Blake", modified="2026-01-02", content_type="Verbatim script",
         owner="Contact Center Compliance", review="2027-01-02", plan_year="2026", plans=[], states=[], language="en", audience="Advocate")
    reg("SharePoint", L, f"SharePoint/{L}/{n}", "Call recording disclosure", "en", "audience_advocate", [], [], "2026-01-02", "2026-01-02", "2027-01-02",
        ["MEM.SCRIPT.OPEN"], ["verbatim_legal", "spanish_missing", "near_duplicate"], "Same sentence is embedded in ServiceNow KB0030301.")

    n = "Appeal_Rights_Notice_Template.docx"
    docx(f"{root}/{L}/{n}", "Appeal rights notice template", [
        ("title", "Notice of Denial and Your Appeal Rights"), ("p", "Template LTR-APL-01 · Legal approved 2026-02-01"),
        ("p", "{{LetterDate}}"), ("p", "{{MemberName}}"), ("p", "{{MemberAddressLine1}}, {{MemberCity}}, {{MemberState}} {{MemberZip}}"),
        ("p", "Member ID: {{MemberID}}"),
        ("p", "Dear {{MemberFirstName}},"),
        ("p", "We reviewed the request for {{DrugName}} and could not approve it because {{DenialReason}}."),
        ("h2", "Your right to appeal"),
        ("p", "Verbatim (Legal): \"You have the right to ask us to review this decision. This is called an appeal. You must ask within 65 days of the date on this letter.\""),
        ("p", "Call Member Services at the number on your ID card, TTY 711, 8 a.m. to 8 p.m., seven days a week."),
    ], author="Contact Center Compliance", created="2026-02-01", modified="2026-02-01")
    meta(L, n, created_by="Morgan Blake", created="2026-02-01", modified_by="Morgan Blake", modified="2026-02-01", content_type="Letter template",
         owner="Contact Center Compliance", review="2027-02-01", plan_year="2026", plans=[], states=[], language="en", audience="Member")
    reg("SharePoint", L, f"SharePoint/{L}/{n}", "Appeal rights notice template", "en", "audience_member", [], [], "2026-02-01", "2026-02-01", "2027-02-01",
        ["RX.PA.APPEAL"], ["verbatim_legal", "template_placeholders", "spanish_missing"], "Merge fields look like PHI but are placeholders.")

    n = "Annual_Notice_of_Change_2027_Gold_HMO.pdf"
    pdf(f"{root}/{L}/{n}", "Annual Notice of Change 2027 - Gold HMO", [
        ("title", "Annual Notice of Change for 2027"), ("p", "Sample Advantage Gold (HMO) · Mailed by September 30, 2026"),
        ("h1", "What is changing on January 1, 2027"),
        ("table", [["Benefit", "2026", "2027"], ["Tier 2 generic, 30-day", "$10", "$12"], ["OTC allowance (FL, TX)", "$75 / quarter", "$80 / quarter"],
                   ["Eyewear allowance", "$200", "$250"], ["Insulin, 30-day", "up to $35", "up to $35"]]),
        ("h1", "What you need to do"),
        ("p", "Review the changes. If you want to stay in this plan, you do not need to do anything. Open enrollment runs October 15 to December 7, 2026."),
        ("h1", "Resumen en español"),
        ("p", "A partir del 1 de enero de 2027, los genéricos de Nivel 2 cuestan $12 por 30 días. La asignación OTC sube a $80 por trimestre en Florida y Texas."),
    ], author="Member Communications", created="2026-08-15", modified="2026-09-01", footer="ANOC 2027 · Gold HMO · Approved by Compliance")
    meta(L, n, created_by="Member Communications", created="2026-08-15", modified_by="Member Communications", modified="2026-09-01",
         content_type="Compliance letter", owner="Member Communications", review="2027-09-01", plan_year="2027", plans=["GOLD-HMO"],
         states=["FL", "TX", "AZ"], language="en;es", audience="Member", extra={"EffectiveDate": "2027-01-01"})
    reg("SharePoint", L, f"SharePoint/{L}/{n}", "Annual Notice of Change 2027 - Gold HMO", "en+es", "audience_member", ["GOLD-HMO"], ["FL", "TX", "AZ"],
        "2026-08-15", "2026-09-01", "2027-09-01", ["RX.COST.TIER", "BEN.OTC.INFO", "BEN.VISION"],
        ["plan_year_change", "table_heavy", "mixed_language", "plan_applicability"])

    n = "Legal_Memo_Verbatim_Review_RESTRICTED.docx"
    docx(f"{root}/{L}/{n}", "Legal memo - verbatim review", [
        ("title", "PRIVILEGED AND CONFIDENTIAL - Attorney work product"),
        ("p", "To: Contact Center Compliance · From: Morgan Blake, Legal · Date: 2026-11-12"),
        ("h2", "Subject: Paraphrased disclaimers found in team libraries"),
        ("p", "We found at least one paraphrased copy of the pricing disclaimer in a pharmacy team library. Paraphrased versions must be withdrawn. Only CS-07 wording may be read to members."),
        ("p", "Recommendation: remove duplicate script copies by 2026-12-15; Spanish identity-verification verbatim to follow from Legal translation services."),
    ], author="Morgan Blake", created="2026-11-12", modified="2026-11-12")
    meta(L, n, created_by="Morgan Blake", created="2026-11-12", modified_by="Morgan Blake", modified="2026-11-12", content_type="Memo",
         owner="Legal", review="", plan_year="", plans=[], states=[], language="en", audience="Internal", status="Restricted", groups=("Legal",))
    reg("SharePoint", L, f"SharePoint/{L}/{n}", "Legal memo - verbatim review (restricted)", "en", "audience_internal", [], [], "2026-11-12",
        "2026-11-12", "", [], ["restricted_acl", "audience_internal", "no_date"], "Legal-only ACL: must never be ingested into member- or advocate-facing knowledge.")

    for lib, items in LIBS.items():
        json.dump({"@odata.context": f"{SITE}/_api/v2.0/$metadata#drives('{lib}')/items", "library": lib, "value": items},
                  open(f"{root}/{lib}/_library_metadata.json", "w", encoding="utf-8"), indent=2, ensure_ascii=False)
