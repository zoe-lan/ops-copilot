"""Build research/annotation_template.xlsx – the ticket-labelling workbook used by SMEs.

Merges the Copilot taxonomy with the earlier annotation framework (v0): intent, risk tier,
automation level, dual journey stages, atomic requests. Dropdowns come from the 'Lists' sheet;
L1/L2/scenario name/boundary/owner/risk tier are looked up from the L3 code with INDEX/MATCH,
so labellers only pick the L3 and the intent. The 83 framework-v0 cases are pre-filled as
worked examples. Run:  python scripts/build_annotation_template.py
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import yaml
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "research" / "annotation_template.xlsx"
F = "Arial"
HDR = PatternFill("solid", fgColor="1F3864")
INPUT = PatternFill("solid", fgColor="FFF2CC")
CALC = PatternFill("solid", fgColor="EDEDED")

REL_STAGES = ["General / Cross-stage", "Pre-onboarding", "Onboarding", "Active Account", "Periodic Review",
              "Restricted Account", "Offboarding", "Closed Account", "Complaint / Remediation", "Unknown"]
TXN_STAGES = ["Not Applicable", "Pre-submission", "Instruction Received", "Validation", "Awaiting Funding",
              "Awaiting Dealing", "Awaiting NAV", "Confirmed", "Awaiting Settlement", "Settled", "Rejected",
              "Cancelled", "Exception Investigation"]
REQUESTERS = ["Individual Investor", "Fund Broker / Adviser", "Distributor"]
YESNO = ["Yes", "No"]
SENTIMENT = ["Neutral", "Curious", "Confused", "Concerned", "Frustrated"]
URGENCY = ["Low", "Medium", "High", "Critical"]


def font(**kw):
    return Font(name=F, **kw)


def main():
    tax = pd.read_csv(ROOT / "data/taxonomy/taxonomy.csv")
    intents = yaml.safe_load((ROOT / "data/taxonomy/intents.yaml").read_text(encoding="utf-8"))
    ext = yaml.safe_load((ROOT / "data/source/external_benchmark_v0.yaml").read_text(encoding="utf-8"))["cases"]
    req_map = {"INV": "Individual Investor", "IFA": "Fund Broker / Adviser", "DIST": "Distributor"}

    wb = Workbook()
    rd = wb.active
    rd.title = "README"

    # ---------------------------------------------------------------- Lists
    ls = wb.create_sheet("Lists")
    lists = {
        "L3": [f"{r.l3}" for r in tax.itertuples()] + ["OOS"],
        "Intent": list(intents["intents"]),
        "Requester": REQUESTERS,
        "RelStage": REL_STAGES,
        "TxnStage": TXN_STAGES,
        "YesNo": YESNO,
        "Sentiment": SENTIMENT,
        "Urgency": URGENCY,
    }
    ranges = {}
    for j, (name, vals) in enumerate(lists.items(), start=1):
        col = get_column_letter(j)
        ls.cell(row=1, column=j, value=name).font = font(bold=True)
        for i, v in enumerate(vals, start=2):
            ls.cell(row=i, column=j, value=v).font = font()
        ranges[name] = f"Lists!${col}$2:${col}${len(vals) + 1}"
        ls.column_dimensions[col].width = 26

    # ---------------------------------------------------------------- Taxonomy (lookup source)
    tx = wb.create_sheet("Taxonomy")
    tcols = ["l3", "l1", "l1_name", "l2_name", "l3_name", "primary_intent", "boundary", "risk_tier",
             "automation_level", "team_name", "snapshot_template", "kb_ref"]
    for j, c in enumerate(tcols, start=1):
        cell = tx.cell(row=1, column=j, value=c)
        cell.font, cell.fill = font(bold=True, color="FFFFFF"), HDR
    for i, r in enumerate(tax[tcols].itertuples(index=False), start=2):
        for j, v in enumerate(r, start=1):
            tx.cell(row=i, column=j, value=None if pd.isna(v) else v).font = font()
    oos_row = len(tax) + 2
    for j, v in enumerate(["OOS", "–", "Out of scope", "–", "Topic outside the client-enquiry taxonomy", "–",
                           "HUMAN (triage)", "–", "A4", "Operations Team Lead", "", ""], start=1):
        tx.cell(row=oos_row, column=j, value=v).font = font(italic=True)
    TL = oos_row
    for j, w in enumerate([8, 6, 30, 30, 44, 16, 18, 9, 9, 34, 14, 14], start=1):
        tx.column_dimensions[get_column_letter(j)].width = w
    tx.freeze_panes = "B2"

    # ---------------------------------------------------------------- Annotation
    an = wb.create_sheet("Annotation", 1)
    cols = [
        ("Case ID", "input", "Unique id, e.g. CASE-0001"),
        ("Original question (PII masked)", "input", "Mask NRIC, account, bank, email, phone before pasting"),
        ("Requester type", "list:Requester", "Who is asking"),
        ("L3 scenario", "list:L3", "Pick the TOPIC scenario; OOS if none fits"),
        ("L1 domain", "calc:l1_name", "Looked up from L3"),
        ("L2 category", "calc:l2_name", "Looked up from L3"),
        ("Scenario name", "calc:l3_name", "Looked up from L3"),
        ("Primary intent", "list:Intent", "What the requester wants done – topic is not intent"),
        ("Secondary intent", "list:Intent", "Optional"),
        ("Multi-request?", "list:YesNo", "Yes if the message carries 2+ separate requests"),
        ("Atomic requests", "input", "One line per request: 1) … 2) …"),
        ("Relationship stage", "list:RelStage", "Investor relationship stage"),
        ("Transaction stage", "list:TxnStage", "Order lifecycle stage"),
        ("Scenario boundary", "calc:boundary", "From the taxonomy (policy)"),
        ("Override intent? (Complain / Report risk / Escalate)", "list:YesNo", "Yes routes to a human team whatever the topic"),
        ("AI allowed?", "list:YesNo", "Final call after overrides and most-restrictive-wins"),
        ("Risk tier", "calc:risk_tier", "R0–R5 from the taxonomy; raise in Notes if the case is riskier"),
        ("Automation level", "calc:automation_level", "A1–A5"),
        ("Owner team", "calc:team_name", "First-responsible team"),
        ("Gold answer outline", "input", "Key facts the reply must contain, with KB section"),
        ("Prohibited claims", "input", "What the reply must not say (guarantees, AML hints, advice…)"),
        ("Sentiment", "list:Sentiment", ""),
        ("Urgency", "list:Urgency", ""),
        ("Labeller", "input", "Initials"),
        ("Notes", "input", ""),
    ]
    an["A1"] = "Ticket annotation – Operations Copilot labelling standard (see docs/08_Annotation_Guideline.md)"
    an["A1"].font = font(bold=True, size=13, color="1F3864")
    an["A2"] = ("Yellow = labeller input (dropdowns where shown). Grey = looked up from the L3 code. "
                "Rows 4–86 are the 83 framework-v0 cases already mapped, as worked examples.")
    an["A2"].font = font(italic=True, size=9, color="595959")
    hdr_row = 3
    col_idx = {}
    for j, (name, kind, note) in enumerate(cols, start=1):
        c = an.cell(row=hdr_row, column=j, value=name)
        c.font, c.fill = font(bold=True, color="FFFFFF"), HDR
        c.alignment = Alignment(wrap_text=True, vertical="center")
        if note:
            c.comment = Comment(note, "Ops Copilot")
        col_idx[name] = j
    n_rows = len(ext) + 60
    first, last = hdr_row + 1, hdr_row + n_rows
    l3_col = get_column_letter(col_idx["L3 scenario"])
    tcol = {c: get_column_letter(i + 1) for i, c in enumerate(tcols)}

    for j, (name, kind, _) in enumerate(cols, start=1):
        letter = get_column_letter(j)
        if kind.startswith("list:"):
            dv = DataValidation(type="list", formula1=f"={ranges[kind[5:]]}", allow_blank=True)
            dv.error, dv.errorTitle = "Pick a value from the list", "Invalid value"
            an.add_data_validation(dv)
            dv.add(f"{letter}{first}:{letter}{last}")
        for r in range(first, last + 1):
            cell = an.cell(row=r, column=j)
            cell.font = font()
            if kind.startswith("calc:"):
                field = kind[5:]
                cell.value = (f'=IF(${l3_col}{r}="","",IFERROR(INDEX(Taxonomy!${tcol[field]}$2:${tcol[field]}${TL},'
                              f'MATCH(${l3_col}{r},Taxonomy!$A$2:$A${TL},0)),"?"))')
                cell.fill = CALC
            else:
                cell.fill = INPUT

    # pre-fill the 83 framework-v0 cases
    for i, c in enumerate(ext):
        r = first + i
        gold = "OOS" if c["gold_l3"] == "OOS" else c["gold_l3"][0]
        override = "Yes" if c["v0_intent"] in ("COMPLAIN", "REPORT_RISK", "ESCALATE") else "No"
        vals = {"Case ID": c["id"], "Original question (PII masked)": c["question"],
                "Requester type": req_map[c["requester"]], "L3 scenario": gold, "Primary intent": c["v0_intent"],
                "Multi-request?": "Yes" if c["multi_intent"] else "No",
                "Override intent? (Complain / Report risk / Escalate)": override,
                "AI allowed?": "Yes" if c["ai_allowed"] else "No", "Labeller": "v0→v1 map",
                "Notes": f"v0: {c['v0_domain']} / {c['v0_category']} / {c['v0_risk']}"}
        for k, v in vals.items():
            an.cell(row=r, column=col_idx[k], value=v)
    widths = [10, 60, 18, 10, 26, 26, 34, 16, 14, 10, 34, 18, 20, 16, 14, 10, 8, 9, 30, 40, 34, 11, 9, 10, 40]
    for j, w in enumerate(widths, start=1):
        an.column_dimensions[get_column_letter(j)].width = w
    an.row_dimensions[hdr_row].height = 48
    an.freeze_panes = an.cell(row=first, column=3)

    # ---------------------------------------------------------------- Field dictionary
    fd = wb.create_sheet("Field_Dictionary")
    fd.append(["Field", "Type", "Required", "Rule"])
    for c in fd[1]:
        c.font, c.fill = font(bold=True, color="FFFFFF"), HDR
    rules = {
        "input": ("Text", "Yes", "Free text; keep PII masked"),
        "calc": ("Lookup", "Auto", "Do not overwrite – change the L3 code instead"),
        "list": ("Dropdown", "Yes", "Choose from the list; new values need KB Admin approval"),
    }
    for name, kind, note in cols:
        t, req, rule = rules[kind.split(":")[0]]
        fd.append([name, t, req, f"{rule}. {note}".strip(". ")])
    for row in fd.iter_rows(min_row=2):
        for c in row:
            c.font = font()
            c.alignment = Alignment(wrap_text=True, vertical="top")
    for j, w in enumerate([40, 12, 10, 90], start=1):
        fd.column_dimensions[get_column_letter(j)].width = w

    # ---------------------------------------------------------------- Intents & tiers
    it = wb.create_sheet("Intents_Tiers")
    it.append(["Intent", "Label", "Definition", "Example", "AI handling", "Routing"])
    for k, v in intents["intents"].items():
        it.append([k, v["label"], v["definition"], v["example"], v["ai_handling"], v["routing"]])
    it.append([])
    it.append(["Risk tier", "Label", "Description"])
    for k, v in intents["risk_tiers"].items():
        it.append([k, v["label"], v["description"]])
    it.append([])
    it.append(["Automation level", "Label"])
    for k, v in intents["automation_levels"].items():
        it.append([k, v["label"]])
    for row in it.iter_rows():
        for c in row:
            c.font = font(bold=c.value in ("Intent", "Risk tier", "Automation level"))
            c.alignment = Alignment(wrap_text=True, vertical="top")
    for j, w in enumerate([18, 26, 50, 40, 60, 10], start=1):
        it.column_dimensions[get_column_letter(j)].width = w

    # ---------------------------------------------------------------- README
    rd["A1"] = "Operations Copilot – Ticket Annotation Template"
    rd["A1"].font = font(bold=True, size=14, color="1F3864")
    lines = [
        ("Purpose", "Label historical tickets and new cases consistently: they train the router, extend the QA bank "
                    "and form the evaluation sets."),
        ("Origin", "Merges the Copilot taxonomy (8 domains / 135 scenarios / 5 boundaries) with the earlier "
                   "annotation framework v0 (16 intents, R0–R5 risk tiers, automation ladder, dual journey stages)."),
        ("How to label", "1) Requester → 2) L3 topic → 3) primary intent → 4) multi-request? → 5) journey stages → "
                         "6) override intent? → 7) AI allowed? → 8) gold answer outline and prohibited claims."),
        ("Key rules", "Topic is not intent. Most restrictive request wins. Complain / Report risk / Escalate always "
                      "go to a human. AML wording always goes to Compliance. Unsure → OOS + note."),
        ("Quality", "Double-label 10% of rows; target Cohen's kappa ≥ 0.8 (L1) and ≥ 0.75 (L3)."),
        ("Sheets", "Annotation · Taxonomy (lookup source) · Lists (dropdown values) · Field_Dictionary · Intents_Tiers"),
    ]
    for i, (a, b) in enumerate(lines, start=3):
        rd[f"A{i}"], rd[f"B{i}"] = a, b
        rd[f"A{i}"].font, rd[f"B{i}"].font = font(bold=True), font()
        rd[f"B{i}"].alignment = Alignment(wrap_text=True, vertical="top")
    rd.column_dimensions["A"].width = 16
    rd.column_dimensions["B"].width = 120
    wb.save(OUT)
    print(f"Saved {OUT.relative_to(ROOT)} with {len(ext)} worked examples and {n_rows - len(ext)} blank rows")


if __name__ == "__main__":
    main()
