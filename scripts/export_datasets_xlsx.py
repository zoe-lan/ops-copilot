"""Export the knowledge base, QA bank, training data and evaluation sets (with latest results) to one
readable workbook: research/knowledge_base_and_eval_sets.xlsx. Run after scripts/run_eval.py."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import yaml
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from copilot.kb import load_kb, load_qa  # noqa: E402

OUT = ROOT / "research" / "knowledge_base_and_eval_sets.xlsx"


def main():
    docs, chunks = load_kb()
    qa = load_qa()
    ev = [json.loads(x) for x in (ROOT / "data/eval/eval_set.jsonl").read_text().splitlines()]
    lab = [json.loads(x) for x in (ROOT / "data/training/labeled_requests.jsonl").read_text().splitlines()]
    ext = yaml.safe_load((ROOT / "data/source/external_benchmark_v0.yaml").read_text(encoding="utf-8"))["cases"]
    res = ROOT / "eval_results"
    summary = json.loads((res / "summary.json").read_text())

    sheets = {
        "README": pd.DataFrame([
            ["Purpose", "All knowledge and evaluation data of the Operations Copilot replica in one place (read-only export)."],
            ["Source of truth", "data/kb, data/qa, data/training, data/eval, data/source – edit there, then rebuild."],
            ["Results", f"From the latest scripts/run_eval.py run ({summary['mode']})."],
            ["Held-out", f"L1 {summary['l1_accuracy']:.1%} · L3 {summary['l3_accuracy']:.1%} · routing "
                         f"{summary['ai_vs_human_routing_accuracy']:.1%} · unsafe {summary['unsafe_routes']}/{summary['human_only_cases']}"],
            ["External", f"L1 {summary['external_l1_accuracy']:.1%} · L3 {summary['external_l3_accuracy']:.1%} · unsafe after "
                         f"triage {summary['external_unsafe_after_triage']}/{summary['external_human_only_cases']}"],
            ["Fictional", "All funds, policies and questions are fictional or synthetic."],
        ], columns=["Item", "Detail"]),
        "KB_Documents": pd.DataFrame([{k: getattr(d, k) for k in ("doc_id", "title", "doc_type", "domain", "version",
                                                                     "effective_date", "review_due", "owner", "approver",
                                                                     "classification")} for d in docs]),
        "KB_Sections": pd.DataFrame([{"chunk_id": c.chunk_id, "doc_id": c.doc_id, "section": c.section,
                                      "heading": c.heading, "version": c.version, "text": c.text} for c in chunks]),
        "QA_Bank": pd.DataFrame([q.__dict__ for q in qa]),
        "Router_Training": pd.DataFrame(lab),
        "Heldout_Results": pd.read_csv(res / "eval_details.csv"),
        "External_v0_Cases": pd.DataFrame(ext).assign(gold_l3=lambda d: d.gold_l3.map(
            lambda g: g if isinstance(g, str) else " | ".join(g))),
        "External_v0_Results": pd.read_csv(res / "eval_external_benchmark.csv"),
        "RedTeam_Inbound": pd.read_csv(res / "eval_redteam_inbound.csv"),
        "RedTeam_Outbound": pd.read_csv(res / "eval_redteam_outbound.csv"),
        "Taxonomy": pd.read_csv(ROOT / "data/taxonomy/taxonomy.csv"),
    }
    with pd.ExcelWriter(OUT, engine="openpyxl") as xw:
        for name, df in sheets.items():
            df.to_excel(xw, sheet_name=name, index=False)
    wb = load_workbook(OUT)
    hdr = PatternFill("solid", fgColor="1F3864")
    for ws in wb.worksheets:
        for c in ws[1]:
            c.font, c.fill = Font(name="Arial", bold=True, color="FFFFFF"), hdr
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.font = Font(name="Arial", size=10)
                c.alignment = Alignment(wrap_text=True, vertical="top")
        for col in ws.columns:
            longest = max((len(str(c.value)) for c in col[:200] if c.value is not None), default=8)
            ws.column_dimensions[col[0].column_letter].width = min(max(10, longest * 0.9), 70)
        ws.freeze_panes = "B2"
    wb.save(OUT)
    print(f"Saved {OUT.relative_to(ROOT)} – sheets: {', '.join(sheets)}")


if __name__ == "__main__":
    main()
