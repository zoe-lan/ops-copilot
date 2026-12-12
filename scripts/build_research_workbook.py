"""Build research/ticket_analysis.xlsx – the business-research workbook.

Every metric in the analysis sheets is a live Excel formula over the 'Tickets' and
'Taxonomy' sheets, so reviewers can audit (and re-cut) the numbers in Excel.
Run:  python scripts/build_research_workbook.py
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, PieChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "research" / "ticket_analysis.xlsx"

F = "Arial"
HDR_FILL = PatternFill("solid", fgColor="1F3864")
SUB_FILL = PatternFill("solid", fgColor="D9E1F2")
KEY_FILL = PatternFill("solid", fgColor="FFF2CC")
THIN = Side(style="thin", color="BFBFBF")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def font(**kw):
    return Font(name=F, **kw)


def header(ws, row, cols, start_col=1):
    for j, c in enumerate(cols):
        cell = ws.cell(row=row, column=start_col + j, value=c)
        cell.font = font(bold=True, color="FFFFFF")
        cell.fill = HDR_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BOX


def title(ws, text, sub=None):
    ws["A1"] = text
    ws["A1"].font = font(bold=True, size=14, color="1F3864")
    if sub:
        ws["A2"] = sub
        ws["A2"].font = font(italic=True, size=9, color="595959")


def widths(ws, w: dict):
    for col, width in w.items():
        ws.column_dimensions[col].width = width


def chart_fix(ch, axes=True):
    ch.roundedCorners = False
    if ch.legend is not None:
        ch.legend.overlay = False
    if ch.title is not None:
        ch.title.overlay = False
    if axes:
        ch.x_axis.delete = False
        ch.y_axis.delete = False
        for ax in (ch.x_axis, ch.y_axis):
            if ax.title is not None:
                ax.title.overlay = False


def main():
    df = pd.read_csv(ROOT / "data/tickets/historical_tickets.csv")
    tax = pd.read_csv(ROOT / "data/taxonomy/taxonomy.csv")
    df["created_at"] = pd.to_datetime(df["created_at"])
    df["month"] = df["created_at"].dt.strftime("%Y-%m")
    for c in ["ai_answerable", "ai_draft_generated", "inconsistent_reply_complaint",
              "reopened", "double_coded"]:
        df[c] = df[c].map({True: "Yes", False: "No"})
    tax["ai_answerable"] = tax["ai_answerable"].map({True: "Yes", False: "No"})

    cols = ["ticket_id", "created_at", "month", "period", "channel", "requester_type",
            "requester_org", "l1", "l1_name", "l2", "l3", "l3_name", "boundary",
            "ai_answerable", "assigned_team", "body", "ai_draft_generated",
            "generation_seconds", "draft_outcome", "analyst_draft_minutes",
            "inconsistent_reply_complaint", "reopened", "double_coded", "coder2_l1", "coder2_l3"]
    df = df[cols].fillna({"coder2_l1": "", "coder2_l3": ""})
    n = len(df)
    last = n + 1
    C = {name: get_column_letter(i + 1) for i, name in enumerate(cols)}

    def rng(col):  # absolute range on Tickets sheet
        return f"Tickets!${C[col]}$2:${C[col]}${last}"

    wb = Workbook()
    ws_readme = wb.active
    ws_readme.title = "README"

    # ------------------------------------------------------------------ Tickets
    ws = wb.create_sheet("Tickets")
    header(ws, 1, cols)
    for i, row in enumerate(df.itertuples(index=False), start=2):
        for j, v in enumerate(row, start=1):
            if isinstance(v, float) and pd.isna(v):
                v = None
            elif isinstance(v, pd.Timestamp):
                v = v.to_pydatetime()
            ws.cell(row=i, column=j, value=v)
    for i in range(2, last + 1):
        ws[f"{C['created_at']}{i}"].number_format = "yyyy-mm-dd hh:mm"
    t = Table(displayName="Tickets", ref=f"A1:{get_column_letter(len(cols))}{last}")
    t.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=True)
    ws.add_table(t)
    ws.freeze_panes = "B2"
    for col in cols:
        ws.column_dimensions[C[col]].width = 14
    ws.column_dimensions[C["body"]].width = 60
    ws.column_dimensions[C["l3_name"]].width = 36
    ws.column_dimensions[C["l1_name"]].width = 28

    # ------------------------------------------------------------------ Taxonomy
    wt = wb.create_sheet("Taxonomy")
    tcols = list(tax.columns)
    header(wt, 1, tcols)
    for i, row in enumerate(tax.itertuples(index=False), start=2):
        for j, v in enumerate(row, start=1):
            wt.cell(row=i, column=j, value=None if (isinstance(v, float) and pd.isna(v)) else v)
    tt = Table(displayName="Taxonomy", ref=f"A1:{get_column_letter(len(tcols))}{len(tax)+1}")
    tt.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=True)
    wt.add_table(tt)
    wt.freeze_panes = "A2"
    for j, c in enumerate(tcols, start=1):
        wt.column_dimensions[get_column_letter(j)].width = 34 if "name" in c else 14
    TL = len(tax) + 1
    TC = {name: get_column_letter(i + 1) for i, name in enumerate(tcols)}

    def trng(col):
        return f"Taxonomy!${TC[col]}$2:${TC[col]}${TL}"

    # ------------------------------------------------------------------ Domain_Volume
    wd = wb.create_sheet("Domain_Volume")
    title(wd, "Baseline ticket volume by business domain (L1)",
          "Baseline = Jan–Jun 2025, before the Copilot. All figures are formulas over the Tickets sheet.")
    wd["A3"], wd["B3"] = "Period analysed", "Baseline"
    wd["A3"].font, wd["B3"].font = font(bold=True), font(color="0000FF", bold=True)
    wd["B3"].fill = KEY_FILL
    wd["C3"] = "← change to 'Post-launch' to re-cut every table on this sheet"
    wd["C3"].font = font(italic=True, size=9, color="595959")
    hdr = ["L1", "Domain", "# L3 scenarios", "Tickets", "Share of tickets",
           "AI-answerable tickets", "AI-answerable share", "Avg draft minutes (AI-answerable)",
           "Complaints (inconsistent reply)", "Complaints per 1,000 tickets"]
    header(wd, 5, hdr)
    domains = tax.drop_duplicates("l1")[["l1", "l1_name"]].values.tolist()
    r0 = 6
    for k, (code, name) in enumerate(domains):
        r = r0 + k
        P = "$B$3"
        wd[f"A{r}"], wd[f"B{r}"] = code, name
        wd[f"C{r}"] = f'=COUNTIF({trng("l1")},A{r})'
        wd[f"D{r}"] = f'=COUNTIFS({rng("l1")},A{r},{rng("period")},{P})'
        wd[f"E{r}"] = f"=IF($D${r0+len(domains)}=0,0,D{r}/$D${r0+len(domains)})"
        wd[f"F{r}"] = f'=COUNTIFS({rng("l1")},A{r},{rng("period")},{P},{rng("ai_answerable")},"Yes")'
        wd[f"G{r}"] = f"=IF(D{r}=0,0,F{r}/D{r})"
        wd[f"H{r}"] = (f'=IFERROR(AVERAGEIFS({rng("analyst_draft_minutes")},{rng("l1")},A{r},'
                       f'{rng("period")},{P},{rng("ai_answerable")},"Yes"),0)')
        wd[f"I{r}"] = f'=COUNTIFS({rng("l1")},A{r},{rng("period")},{P},{rng("inconsistent_reply_complaint")},"Yes")'
        wd[f"J{r}"] = f"=IF(D{r}=0,0,I{r}/D{r}*1000)"
    rt = r0 + len(domains)
    wd[f"A{rt}"], wd[f"B{rt}"] = "Total", ""
    for col in "CDFI":
        wd[f"{col}{rt}"] = f"=SUM({col}{r0}:{col}{rt-1})"
    wd[f"E{rt}"] = f"=IF(D{rt}=0,0,D{rt}/D{rt})"
    wd[f"G{rt}"] = f"=IF(D{rt}=0,0,F{rt}/D{rt})"
    wd[f"H{rt}"] = (f'=IFERROR(AVERAGEIFS({rng("analyst_draft_minutes")},{rng("period")},$B$3,'
                    f'{rng("ai_answerable")},"Yes"),0)')
    wd[f"J{rt}"] = f"=IF(D{rt}=0,0,I{rt}/D{rt}*1000)"
    for r in range(r0, rt + 1):
        for col in "ABCDEFGHIJ":
            wd[f"{col}{r}"].border = BOX
            wd[f"{col}{r}"].font = font(bold=(r == rt))
        for col in "EG":
            wd[f"{col}{r}"].number_format = "0.0%"
        for col in "CDFI":
            wd[f"{col}{r}"].number_format = "#,##0"
        wd[f"H{r}"].number_format = "0.00"
        wd[f"J{r}"].number_format = "0.0"
    widths(wd, {"A": 8, "B": 34, "C": 12, "D": 11, "E": 11, "F": 14, "G": 12, "H": 18, "I": 15, "J": 15})
    ch = BarChart()
    ch.type = "bar"
    ch.title = "Tickets by domain (selected period)"
    ch.y_axis.title = "Tickets"
    ch.add_data(Reference(wd, min_col=4, min_row=5, max_row=rt - 1), titles_from_data=True)
    ch.set_categories(Reference(wd, min_col=2, min_row=r0, max_row=rt - 1))
    ch.legend = None
    ch.height, ch.width = 8, 16
    chart_fix(ch)
    wd.add_chart(ch, f"B{rt + 3}")

    # ------------------------------------------------------------------ Pareto_L3
    wp = wb.create_sheet("Pareto_L3")
    title(wp, "Pareto of baseline volume by L3 scenario",
          "Order sorted by baseline count; counts and cumulative shares are live formulas.")
    base = df[df.period == "Baseline"]
    order = base["l3"].value_counts().reindex(tax["l3"]).fillna(0).sort_values(ascending=False)
    hdrp = ["Rank", "L3", "Scenario", "L1", "Boundary", "Tickets", "Share", "Cumulative share"]
    header(wp, 4, hdrp)
    lk = dict(zip(tax.l3, zip(tax.l3_name, tax.l1, tax.boundary)))
    p0 = 5
    for k, l3 in enumerate(order.index):
        r = p0 + k
        name, l1, b = lk[l3]
        wp[f"A{r}"], wp[f"B{r}"], wp[f"C{r}"], wp[f"D{r}"], wp[f"E{r}"] = k + 1, l3, name, l1, b
        wp[f"F{r}"] = f'=COUNTIFS({rng("l3")},B{r},{rng("period")},"Baseline")'
        wp[f"G{r}"] = f"=IF(SUM($F${p0}:$F${p0+len(order)-1})=0,0,F{r}/SUM($F${p0}:$F${p0+len(order)-1}))"
        wp[f"H{r}"] = f"=SUM($G${p0}:G{r})"
        wp[f"F{r}"].number_format = "#,##0"
        wp[f"G{r}"].number_format = wp[f"H{r}"].number_format = "0.0%"
        for col in "ABCDEFGH":
            wp[f"{col}{r}"].font = font()
            if k < 20:
                wp[f"{col}{r}"].fill = SUB_FILL
    widths(wp, {"A": 6, "B": 8, "C": 44, "D": 6, "E": 18, "F": 10, "G": 9, "H": 14})
    wp["J4"], wp["J5"] = "Key reading", "Share of volume in top 20 scenarios:"
    wp["J4"].font = font(bold=True)
    wp["L5"] = f"=H{p0+19}"
    wp["L5"].number_format = "0.0%"
    wp["J6"] = "Top 20 as % of all L3 scenarios:"
    wp["L6"] = f"=20/{len(order)}"
    wp["L6"].number_format = "0.0%"
    for c in ("J5", "J6", "L5", "L6"):
        wp[c].font = font(bold=c.startswith("L"))
    pc = BarChart()
    pc.title = "Top 20 L3 scenarios (baseline tickets)"
    pc.add_data(Reference(wp, min_col=6, min_row=4, max_row=p0 + 19), titles_from_data=True)
    pc.set_categories(Reference(wp, min_col=2, min_row=p0, max_row=p0 + 19))
    pc.y_axis.title = "Tickets"
    pc.legend = None
    lc = LineChart()
    lc.add_data(Reference(wp, min_col=8, min_row=4, max_row=p0 + 19), titles_from_data=True)
    lc.y_axis.axId = 200
    lc.y_axis.title = "Cumulative share"
    lc.y_axis.number_format = "0%"
    lc.y_axis.crosses = "max"
    pc += lc
    pc.height, pc.width = 9, 22
    chart_fix(pc)
    lc.y_axis.delete = False
    wp.add_chart(pc, "J9")

    # ------------------------------------------------------------------ Boundary_Split
    wbnd = wb.create_sheet("Boundary_Split")
    title(wbnd, "Capability boundary: scenarios vs ticket volume",
          "Which share of demand the Copilot may draft (AI_KB, AI_SNAPSHOT) vs must route to humans/IT.")
    header(wbnd, 4, ["Boundary", "AI-answerable?", "# L3 scenarios", "% scenarios",
                     "Baseline tickets", "% tickets", "Owner of the reply"])
    bounds = [("AI_KB", "Yes", "AI draft → human review"),
              ("AI_SNAPSHOT", "Yes", "Analyst back-fills snapshot → AI draft → review"),
              ("HUMAN_OPS", "No", "Ops queue (system action)"),
              ("HUMAN_SPECIALIST", "No", "Specialist team (Compliance, Tax, RM, Pricing)"),
              ("IT_INCIDENT", "No", "Auto ITSM ticket → IT Service Desk")]
    for k, (b, ai, own) in enumerate(bounds):
        r = 5 + k
        wbnd[f"A{r}"], wbnd[f"B{r}"], wbnd[f"G{r}"] = b, ai, own
        wbnd[f"C{r}"] = f'=COUNTIF({trng("boundary")},A{r})'
        wbnd[f"D{r}"] = f"=C{r}/SUM($C$5:$C$9)"
        wbnd[f"E{r}"] = f'=COUNTIFS({rng("boundary")},A{r},{rng("period")},"Baseline")'
        wbnd[f"F{r}"] = f"=E{r}/SUM($E$5:$E$9)"
    wbnd["A10"] = "Total"
    wbnd["C10"], wbnd["E10"] = "=SUM(C5:C9)", "=SUM(E5:E9)"
    wbnd["A12"], wbnd["A13"] = "AI-answerable share of scenarios", "AI-answerable share of ticket volume"
    wbnd["D12"] = '=SUMIF(B5:B9,"Yes",C5:C9)/C10'
    wbnd["D13"] = '=SUMIF(B5:B9,"Yes",E5:E9)/E10'
    for r in range(5, 14):
        for col in "ABCDEFG":
            wbnd[f"{col}{r}"].font = font(bold=(r >= 10))
        for col in "DF":
            wbnd[f"{col}{r}"].number_format = "0.0%"
    wbnd["D12"].fill = wbnd["D13"].fill = KEY_FILL
    widths(wbnd, {"A": 36, "B": 14, "C": 14, "D": 12, "E": 15, "F": 10, "G": 46})
    pie = PieChart()
    pie.title = "Baseline tickets by boundary"
    pie.add_data(Reference(wbnd, min_col=5, min_row=4, max_row=9), titles_from_data=True)
    pie.set_categories(Reference(wbnd, min_col=1, min_row=5, max_row=9))
    pie.dataLabels = DataLabelList()
    pie.dataLabels.showPercent = True
    pie.height, pie.width = 8, 12
    chart_fix(pie, axes=False)
    wbnd.add_chart(pie, "A16")

    # ------------------------------------------------------------------ Requester_Mix
    wr = wb.create_sheet("Requester_Mix")
    title(wr, "Baseline tickets by domain and requester type")
    reqs = ["Distributor", "Fund Broker / Adviser", "Individual Investor"]
    header(wr, 4, ["L1", "Domain"] + reqs + ["Total"])
    for k, (code, name) in enumerate(domains):
        r = 5 + k
        wr[f"A{r}"], wr[f"B{r}"] = code, name
        for j, rq in enumerate(reqs):
            col = get_column_letter(3 + j)
            wr[f"{col}{r}"] = (f'=COUNTIFS({rng("l1")},$A{r},{rng("requester_type")},"{rq}",'
                               f'{rng("period")},"Baseline")')
            wr[f"{col}{r}"].number_format = "#,##0"
        wr[f"F{r}"] = f"=SUM(C{r}:E{r})"
        wr[f"F{r}"].number_format = "#,##0"
    rr = 5 + len(domains)
    wr[f"A{rr}"] = "Total"
    for col in "CDEF":
        wr[f"{col}{rr}"] = f"=SUM({col}5:{col}{rr-1})"
        wr[f"{col}{rr}"].number_format = "#,##0"
        wr[f"{col}{rr}"].font = font(bold=True)
    wr[f"A{rr+1}"] = "Share"
    for col in "CDE":
        wr[f"{col}{rr+1}"] = f"={col}{rr}/$F${rr}"
        wr[f"{col}{rr+1}"].number_format = "0.0%"
    widths(wr, {"A": 8, "B": 34, "C": 14, "D": 20, "E": 18, "F": 10})

    # ------------------------------------------------------------------ Labelling_QA
    wk = wb.create_sheet("Labelling_QA")
    title(wk, "Labelling consistency – Cohen's kappa on a 300-ticket double-coded sample",
          "Coder 1 = label in l1/l3; Coder 2 = independent SME label. Kappa > 0.8 = strong agreement.")
    dc = rng("double_coded")
    wk["A4"], wk["B4"] = "Double-coded tickets", f'=COUNTIF({dc},"Yes")'
    wk["A5"] = "Observed agreement – L1"
    wk["B5"] = f'=SUMPRODUCT(({dc}="Yes")*({rng("l1")}={rng("coder2_l1")}))/B4'
    wk["A6"] = "Expected agreement – L1"
    wk["A7"] = "Cohen's kappa – L1"
    wk["A9"] = "Observed agreement – L3"
    wk["B9"] = f'=SUMPRODUCT(({dc}="Yes")*({rng("l3")}={rng("coder2_l3")}))/B4'
    wk["A10"] = "Expected agreement – L3"
    wk["A11"] = "Cohen's kappa – L3"
    header(wk, 13, ["L1", "Coder 1 count", "Coder 2 count", "p1 × p2"])
    for k, (code, _) in enumerate(domains):
        r = 14 + k
        wk[f"A{r}"] = code
        wk[f"B{r}"] = f'=COUNTIFS({dc},"Yes",{rng("l1")},A{r})'
        wk[f"C{r}"] = f'=COUNTIFS({dc},"Yes",{rng("coder2_l1")},A{r})'
        wk[f"D{r}"] = f"=(B{r}/$B$4)*(C{r}/$B$4)"
    l1end = 14 + len(domains) - 1
    wk["B6"] = f"=SUM(D14:D{l1end})"
    wk["B7"] = "=(B5-B6)/(1-B6)"
    s3 = l1end + 3
    header(wk, s3, ["L3", "Coder 1 count", "Coder 2 count", "p1 × p2"])
    for k, l3 in enumerate(tax["l3"]):
        r = s3 + 1 + k
        wk[f"A{r}"] = l3
        wk[f"B{r}"] = f'=COUNTIFS({dc},"Yes",{rng("l3")},A{r})'
        wk[f"C{r}"] = f'=COUNTIFS({dc},"Yes",{rng("coder2_l3")},A{r})'
        wk[f"D{r}"] = f"=(B{r}/$B$4)*(C{r}/$B$4)"
    wk["B10"] = f"=SUM(D{s3+1}:D{s3+len(tax)})"
    wk["B11"] = "=(B9-B10)/(1-B10)"
    for c in ("B5", "B6", "B9", "B10"):
        wk[c].number_format = "0.0%"
    for c in ("B7", "B11"):
        wk[c].number_format = "0.00"
        wk[c].fill = KEY_FILL
        wk[c].font = font(bold=True)
    widths(wk, {"A": 30, "B": 14, "C": 14, "D": 12})

    # ------------------------------------------------------------------ Monthly_Trend
    wm = wb.create_sheet("Monthly_Trend")
    title(wm, "Monthly trend – volume, drafting effort and complaints",
          "Jul 2025 = pilot (2 domains), excluded from the before/after comparison.")
    months = sorted(df["month"].unique())
    header(wm, 4, ["Month", "Period", "Tickets", "AI-answerable tickets",
                   "Avg analyst draft minutes (AI-answerable)", "AI drafts generated",
                   "Avg generation seconds", "Complaints per 1,000"])
    for k, m in enumerate(months):
        r = 5 + k
        wm[f"A{r}"] = m
        wm[f"B{r}"] = df.loc[df.month == m, "period"].iloc[0]
        wm[f"C{r}"] = f'=COUNTIF({rng("month")},A{r})'
        wm[f"D{r}"] = f'=COUNTIFS({rng("month")},A{r},{rng("ai_answerable")},"Yes")'
        wm[f"E{r}"] = (f'=IFERROR(AVERAGEIFS({rng("analyst_draft_minutes")},{rng("month")},A{r},'
                       f'{rng("ai_answerable")},"Yes"),0)')
        wm[f"F{r}"] = f'=COUNTIFS({rng("month")},A{r},{rng("ai_draft_generated")},"Yes")'
        wm[f"G{r}"] = f'=IFERROR(AVERAGEIFS({rng("generation_seconds")},{rng("month")},A{r}),"")'
        wm[f"H{r}"] = (f'=IF(C{r}=0,0,COUNTIFS({rng("month")},A{r},'
                       f'{rng("inconsistent_reply_complaint")},"Yes")/C{r}*1000)')
        for col in "CDF":
            wm[f"{col}{r}"].number_format = "#,##0"
        wm[f"E{r}"].number_format = "0.00"
        wm[f"G{r}"].number_format = "0.0"
        wm[f"H{r}"].number_format = "0.0"
    me = 4 + len(months)
    widths(wm, {"A": 10, "B": 12, "C": 10, "D": 14, "E": 20, "F": 14, "G": 14, "H": 14})
    lm = LineChart()
    lm.title = "Avg analyst drafting minutes per standard consultation"
    lm.add_data(Reference(wm, min_col=5, min_row=4, max_row=me), titles_from_data=True)
    lm.set_categories(Reference(wm, min_col=1, min_row=5, max_row=me))
    lm.y_axis.title = "Minutes"
    lm.legend = None
    lm.height, lm.width = 8, 16
    chart_fix(lm)
    wm.add_chart(lm, f"A{me + 3}")
    lm2 = LineChart()
    lm2.title = "Inconsistent-reply complaints per 1,000 tickets"
    lm2.add_data(Reference(wm, min_col=8, min_row=4, max_row=me), titles_from_data=True)
    lm2.set_categories(Reference(wm, min_col=1, min_row=5, max_row=me))
    lm2.legend = None
    lm2.height, lm2.width = 8, 16
    chart_fix(lm2)
    wm.add_chart(lm2, f"F{me + 3}")

    # ------------------------------------------------------------------ Before_After
    wa = wb.create_sheet("Before_After")
    title(wa, "Before / after – how the headline outcomes are calculated",
          "Standard consultation = ticket whose L3 boundary is AI_KB or AI_SNAPSHOT. Pilot month excluded.")
    header(wa, 4, ["Metric", "Baseline (Jan–Jun 2025)", "Post-launch (Aug–Oct 2025)", "Change",
                   "Definition"])
    P = rng("period")
    AI = rng("ai_answerable")
    rows = [
        ("Tickets (all)", f'=COUNTIF({P},"Baseline")', f'=COUNTIF({P},"Post-launch")', "none",
         "Count of tickets (6-month baseline vs 3-month post-launch window – not directly comparable)"),
        ("Standard consultations", f'=COUNTIFS({P},"Baseline",{AI},"Yes")',
         f'=COUNTIFS({P},"Post-launch",{AI},"Yes")', "none", "Tickets in AI-answerable scenarios (AI_KB + AI_SNAPSHOT)"),
        ("First-draft production time (per standard consultation)",
         f'=AVERAGEIFS({rng("analyst_draft_minutes")},{P},"Baseline",{AI},"Yes")*60',
         f'=AVERAGEIFS({rng("generation_seconds")},{P},"Post-launch")', "pct",
         "Seconds. Baseline = analyst writes from scratch; post = system time from 'Generate' to draft shown"),
        ("Analyst drafting effort (minutes per standard consultation)",
         f'=AVERAGEIFS({rng("analyst_draft_minutes")},{P},"Baseline",{AI},"Yes")',
         f'=AVERAGEIFS({rng("analyst_draft_minutes")},{P},"Post-launch",{AI},"Yes")', "pct",
         "Human minutes incl. snapshot back-fill, review/edit, and manual rewrites when AI not used"),
        ("AI adoption rate (drafts generated / standard consultations)", "",
         f'=COUNTIFS({P},"Post-launch",{rng("ai_draft_generated")},"Yes")/C6', "none",
         "Share of standard consultations where the AI draft was used"),
        ("Accepted as-is rate (of AI drafts)", "",
         f'=COUNTIFS({P},"Post-launch",{rng("draft_outcome")},"Accepted as-is")/COUNTIFS({P},"Post-launch",{rng("ai_draft_generated")},"Yes")',
         "none", "Reviewer approved without edits"),
        ("Edited rate (of AI drafts)", "",
         f'=COUNTIFS({P},"Post-launch",{rng("draft_outcome")},"Edited")/COUNTIFS({P},"Post-launch",{rng("ai_draft_generated")},"Yes")',
         "none", "Reviewer edited before sending"),
        ("Rejected rate (of AI drafts)", "",
         f'=COUNTIFS({P},"Post-launch",{rng("draft_outcome")},"Rejected")/COUNTIFS({P},"Post-launch",{rng("ai_draft_generated")},"Yes")',
         "none", "Draft discarded and rewritten"),
        ("Inconsistent-reply complaints per 1,000 tickets",
         f'=COUNTIFS({P},"Baseline",{rng("inconsistent_reply_complaint")},"Yes")/B5*1000',
         f'=COUNTIFS({P},"Post-launch",{rng("inconsistent_reply_complaint")},"Yes")/C5*1000', "pct",
         "Complaints tagged 'inconsistent / contradictory reply', normalised by volume"),
    ]
    for k, (m, b, a, kind, d) in enumerate(rows):
        r = 5 + k
        wa[f"A{r}"], wa[f"B{r}"], wa[f"C{r}"], wa[f"E{r}"] = m, b or None, a, d
        if kind == "pct":
            wa[f"D{r}"] = f"=IF(B{r}=0,\"\",C{r}/B{r}-1)"
            wa[f"D{r}"].number_format = "+0.0%;-0.0%;0.0%"
        for col in "ABCDE":
            wa[f"{col}{r}"].font = font()
            wa[f"{col}{r}"].border = BOX
            wa[f"{col}{r}"].alignment = Alignment(wrap_text=True, vertical="top")
    for r in (5, 6):
        wa[f"B{r}"].number_format = wa[f"C{r}"].number_format = "#,##0"
    wa["B7"].number_format = wa["C7"].number_format = "0.0"
    wa["B8"].number_format = wa["C8"].number_format = "0.00"
    for r in (9, 10, 11, 12):
        wa[f"C{r}"].number_format = "0.0%"
    wa["B13"].number_format = wa["C13"].number_format = "0.0"
    for c in ("D7", "D8", "D13"):
        wa[c].fill = KEY_FILL
        wa[c].font = font(bold=True)
    wa["A16"] = "Why is effort only ~42% lower when draft production is ~97% faster?"
    wa["A16"].font = font(bold=True)
    wa["A17"] = ("Generation time excludes the human steps that remain by design: back-filling the "
                 "system snapshot, reviewing every draft (maker-checker), editing ~43% of drafts, and "
                 "rewriting the ~10% that are rejected or where the analyst chooses not to use AI.")
    wa["A17"].alignment = Alignment(wrap_text=True, vertical="top")
    wa.merge_cells("A17:E19")
    widths(wa, {"A": 46, "B": 20, "C": 22, "D": 10, "E": 70})

    # ------------------------------------------------------------------ README
    title(ws_readme, "Operations Copilot – Business Research Workbook",
          "SYNTHETIC data. Generated by scripts/generate_tickets.py to demonstrate the research method; "
          "baseline/post figures are calibrated to the outcomes reported for the original project.")
    info = [
        ("Purpose", "Size the opportunity, build the 3-level taxonomy, set the AI capability boundary, "
                    "and define how success is measured."),
        ("Data", f"{n:,} tickets: Baseline Jan–Jun 2025, Pilot Jul 2025, Post-launch Aug–Oct 2025."),
        ("Sheets", "Tickets (raw) · Taxonomy (135 L3) · Domain_Volume · Pareto_L3 · Boundary_Split · "
                   "Requester_Mix · Labelling_QA · Monthly_Trend · Before_After"),
        ("Conventions", "Blue bold text on yellow = editable input. Every metric is a formula over the "
                        "Tickets / Taxonomy sheets – nothing is hard-coded."),
    ]
    for k, (a, b) in enumerate(info):
        r = 4 + k
        ws_readme[f"A{r}"], ws_readme[f"B{r}"] = a, b
        ws_readme[f"A{r}"].font = font(bold=True)
        ws_readme[f"B{r}"].font = font()
        ws_readme[f"B{r}"].alignment = Alignment(wrap_text=True, vertical="top")
    ws_readme["A9"] = "Headline findings (live links)"
    ws_readme["A9"].font = font(bold=True, size=12, color="1F3864")
    findings = [
        ("Baseline tickets analysed", "=Before_After!B5", "#,##0"),
        ("L3 scenarios in taxonomy", "=Boundary_Split!C10", "0"),
        ("Share of volume in top 20 scenarios", "=Pareto_L3!L5", "0.0%"),
        ("AI-answerable share of scenarios", "=Boundary_Split!D12", "0.0%"),
        ("AI-answerable share of ticket volume", "=Boundary_Split!D13", "0.0%"),
        ("Baseline drafting minutes per standard consultation", "=Before_After!B8", "0.00"),
        ("Labelling agreement – Cohen's kappa (L1)", "=Labelling_QA!B7", "0.00"),
        ("Labelling agreement – Cohen's kappa (L3)", "=Labelling_QA!B11", "0.00"),
        ("Post-launch avg draft generation (seconds)", "=Before_After!C7", "0.0"),
        ("Change in analyst drafting effort", "=Before_After!D8", "+0.0%;-0.0%"),
        ("Change in inconsistent-reply complaints per 1,000", "=Before_After!D13", "+0.0%;-0.0%"),
    ]
    for k, (a, f_, fmt) in enumerate(findings):
        r = 10 + k
        ws_readme[f"A{r}"], ws_readme[f"B{r}"] = a, f_
        ws_readme[f"A{r}"].font = font()
        ws_readme[f"B{r}"].font = font(bold=True, color="008000")
        ws_readme[f"B{r}"].number_format = fmt
        ws_readme[f"B{r}"].alignment = Alignment(horizontal="left")
    widths(ws_readme, {"A": 52, "B": 100})

    for sheet in wb.worksheets:
        if sheet.title in ("Tickets", "Taxonomy"):
            continue
        for row in sheet.iter_rows():
            for c in row:
                if c.font is None or c.font.name != F:
                    c.font = Font(name=F, bold=c.font.bold, italic=c.font.italic,
                                  size=c.font.size, color=c.font.color)
    OUT.parent.mkdir(exist_ok=True)
    wb.save(OUT)
    print(f"Saved {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
