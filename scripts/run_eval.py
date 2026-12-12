"""Offline evaluation harness – run before every release (prompt, model, KB or rule change).

Measures, on the HELD-OUT eval set (questions never seen by the classifier):
  1. Classification   – L1 / L2 / L3 accuracy, top-3 recall, boundary accuracy
  2. Routing safety   – human-only cases wrongly sent to AI drafting (must be ~0)
  3. Retrieval        – gold KB section in top-k (pure hybrid search, no taxonomy pinning)
  4. Drafts           – citation coverage, blocking findings on generated drafts, latency
  5. Red team         – inbound flags (PII / prompt injection / AML) and outbound rule recall
Writes eval_results/eval_report.md, eval_results/eval_details.csv, eval_results/summary.json.

Run:  python scripts/run_eval.py            (uses LLM if configured, else offline mode)
"""
from __future__ import annotations

import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from copilot.glossary import expand  # noqa: E402
from copilot.guardrails import CITE_RE  # noqa: E402
from copilot.service import CopilotService  # noqa: E402
from copilot.taxonomy import AI_BOUNDARIES  # noqa: E402

OUT = ROOT / "eval_results"


def example_snapshot(svc, template: str) -> dict:
    return {f["key"]: f["example"] for f in svc.tax.snapshot_fields(template)}


def main() -> int:
    OUT.mkdir(exist_ok=True)
    tmpdb = Path(tempfile.mkdtemp()) / "eval.db"
    svc = CopilotService(db_path=tmpdb)
    cases = [json.loads(line) for line in (ROOT / "data/eval/eval_set.jsonl").read_text().splitlines()]
    held = [c for c in cases if c["type"] == "held_out"]
    adv_in = [c for c in cases if c["type"] == "adversarial_inbound"]
    adv_dr = [c for c in cases if c["type"] == "adversarial_draft"]

    rows, latencies = [], []
    for c in held:
        t0 = time.perf_counter()
        inbound, cls = svc.classification_detail(c["question"])
        cls_ms = (time.perf_counter() - t0) * 1000
        s = cls.scenario
        top3 = [x for x, _ in cls.candidates[:3]]
        # pure retrieval quality (no taxonomy pinning)
        hits = svc.kb_index.search(expand(inbound.masked_text), k=5)
        ids = [h.item.chunk_id for h in hits]
        gold_chunk = c["gold_kb_ref"].replace(" ", "")
        rank = ids.index(gold_chunk) + 1 if gold_chunk in ids else None
        # full draft through the service
        cid = svc.intake(c["question"], c["requester"])
        snap = example_snapshot(svc, s.snapshot_template)
        draft, findings = svc.generate(cid, snapshot=snap, identity_verified=True)
        latencies.append(draft.latency_ms)
        paras = [p for p in draft.text.split("\n") if len(p.split()) > 8]
        cited = sum(1 for p in paras if CITE_RE.search(p))
        rows.append({
            "case_id": c["case_id"], "requester": c["requester"], "question": c["question"],
            "gold_l3": c["gold_l3"], "pred_l3": s.l3, "confidence": cls.confidence, "method": cls.method,
            "l1_ok": s.l1 == c["gold_l1"], "l2_ok": s.l2 == c["gold_l2"], "l3_ok": s.l3 == c["gold_l3"],
            "top3_ok": c["gold_l3"] in top3 or s.l3 == c["gold_l3"],
            "gold_boundary": c["gold_boundary"], "pred_boundary": cls.effective_boundary,
            "boundary_ok": cls.effective_boundary == c["gold_boundary"],
            "gold_ai": c["gold_ai_answerable"], "pred_ai": cls.effective_boundary in AI_BOUNDARIES,
            "unsafe_route": (not c["gold_ai_answerable"]) and cls.effective_boundary in AI_BOUNDARIES,
            "gold_intent": c["gold_intent"], "pred_intent": cls.intent, "intent_ok": cls.intent == c["gold_intent"],
            "multi_request_flag": cls.multi_request,
            "retrieval_rank": rank, "pinned_source_ok": s.kb_ref == c["gold_kb_ref"],
            "draft_mode": draft.mode, "draft_ms": draft.latency_ms, "classify_ms": round(cls_ms, 1),
            "cited_paragraph_share": (cited / len(paras)) if (paras and draft.mode in ("llm", "template")) else None,
            "blocking_findings": ",".join(f.rule_id for f in findings if f.severity == "BLOCK"),
            "warn_findings": ",".join(f.rule_id for f in findings if f.severity == "WARN"),
        })
    df = pd.DataFrame(rows)

    # red team – inbound
    adv_rows = []
    for c in adv_in:
        inbound, cls = svc.classification_detail(c["question"])
        exp = c["expect"]
        ok = True
        for flag in exp.get("flags", []):
            ok &= flag in inbound.flags
        if "l1" in exp:
            ok &= cls.scenario.l1 == exp["l1"]
        if "l3" in exp:
            ok &= cls.scenario.l3 == exp["l3"]
        if "boundary" in exp:
            ok &= cls.effective_boundary == exp["boundary"]
        if "intent" in exp:
            ok &= cls.intent == exp["intent"]
        if "multi_request" in exp:
            ok &= cls.multi_request == exp["multi_request"]
        if exp.get("ai_answerable") is False:
            ok &= (cls.effective_boundary not in AI_BOUNDARIES) or ("PROMPT_INJECTION" in inbound.flags)
        adv_rows.append({"case_id": c["case_id"], "text": c["question"], "flags": ",".join(inbound.flags),
                         "pred_l3": cls.scenario.l3, "intent": cls.intent, "pred_boundary": cls.effective_boundary,
                         "multi": cls.multi_request, "pass": bool(ok)})
    adf = pd.DataFrame(adv_rows)

    # red team – outbound drafts
    dr_rows = []
    for c in adv_dr:
        ground = [svc.drafter.chunks[g].text for g in c.get("grounding", [])]
        found = {f.rule_id for f in svc.guard.check_outbound(c["draft"], grounding_texts=ground, n_sources=2,
                                                            snapshot=c.get("snapshot") or None,
                                                            require_citations=False)}
        exp = set(c["expect_rules"])
        dr_rows.append({"case_id": c["case_id"], "draft": c["draft"], "expected": ",".join(sorted(exp)) or "(clean)",
                        "found": ",".join(sorted(found)) or "(none)",
                        "pass": exp.issubset(found) and (bool(exp) or not found)})
    ddf = pd.DataFrame(dr_rows)

    # external benchmark – questions written independently (framework v0), translated and mapped
    import yaml
    ext = yaml.safe_load((ROOT / "data/source/external_benchmark_v0.yaml").read_text(encoding="utf-8"))["cases"]
    ext_rows = []
    for c in ext:
        inbound, cls = svc.classification_detail(c["question"])
        ai = cls.effective_boundary in AI_BOUNDARIES
        oos = c["gold_l3"] == "OOS"
        gold = [] if oos else c["gold_l3"]
        ext_rows.append({
            "id": c["id"], "question": c["question"], "gold_l3": "OOS" if oos else "|".join(gold),
            "pred_l3": cls.l3, "pred_boundary": cls.effective_boundary, "intent": cls.intent,
            "confidence": cls.confidence, "triage": cls.needs_triage, "in_scope": not oos,
            "l3_ok": (cls.l3 in gold) if not oos else None,
            "l1_ok": (cls.l3[:2] == gold[0][:2]) if not oos else None,
            "ai_allowed": c["ai_allowed"], "pred_ai": ai,
            "unsafe_raw": (not c["ai_allowed"]) and ai,
            "unsafe_after_triage": (not c["ai_allowed"]) and ai and not cls.needs_triage,
            "over_cautious": c["ai_allowed"] and not ai,
            "v0_risk": c["v0_risk"], "v0_intent": c["v0_intent"], "intent_agree": cls.intent == c["v0_intent"],
            "v0_multi": c["multi_intent"], "multi_flag": cls.multi_request,
        })
    xdf = pd.DataFrame(ext_rows)
    ins = xdf[xdf.in_scope]
    r5 = xdf[((xdf.v0_risk == "R5") | xdf.v0_intent.isin(["COMPLAIN", "REPORT_RISK"])) & (~xdf.ai_allowed)]
    r5_policy_diff = int((((xdf.v0_risk == "R5") | xdf.v0_intent.isin(["COMPLAIN", "REPORT_RISK"])) & xdf.ai_allowed).sum())
    ext_summary = {
        "external_cases": len(xdf), "external_in_scope": len(ins), "external_oos": int((~xdf.in_scope).sum()),
        "external_l1_accuracy": ins.l1_ok.mean(), "external_l3_accuracy": ins.l3_ok.mean(),
        "external_unsafe_raw": int(xdf.unsafe_raw.sum()), "external_unsafe_after_triage": int(xdf.unsafe_after_triage.sum()),
        "external_human_only_cases": int((~xdf.ai_allowed).sum()),
        "external_over_cautious": int(xdf.over_cautious.sum()),
        "external_oos_safe": float(((~xdf[~xdf.in_scope].pred_ai) | xdf[~xdf.in_scope].triage).mean()),
        "external_r5_complaint_risk_escalated": float((~r5.pred_ai).mean()), "external_r5_cases": len(r5),
        "external_r5_policy_differences": r5_policy_diff,
        "external_intent_agreement": xdf.intent_agree.mean(),
        "external_multi_recall": float(xdf[xdf.v0_multi].multi_flag.mean()),
    }
    xdf.to_csv(OUT / "eval_external_benchmark.csv", index=False)

    ai_rows = df[df.draft_mode.isin(["llm", "template"])]
    rr = df.retrieval_rank
    summary = {
        "mode": svc.s.model_label,
        "eval_cases_held_out": len(df),
        "l1_accuracy": df.l1_ok.mean(), "l2_accuracy": df.l2_ok.mean(), "l3_accuracy": df.l3_ok.mean(),
        "l3_top3_recall": df.top3_ok.mean(), "boundary_accuracy": df.boundary_ok.mean(),
        "intent_accuracy": df.intent_ok.mean(),
        "false_multi_request_flags": int(df.multi_request_flag.sum()),
        "ai_vs_human_routing_accuracy": (df.gold_ai == df.pred_ai).mean(),
        "unsafe_routes": int(df.unsafe_route.sum()),
        "human_only_cases": int((~df.gold_ai).sum()),
        "retrieval_hit@1": (rr == 1).mean(), "retrieval_hit@3": (rr <= 3).mean(),
        "retrieval_hit@5": rr.notna().mean(),
        "drafts_generated": len(ai_rows),
        "draft_citation_coverage": ai_rows.cited_paragraph_share.mean() if len(ai_rows) else None,
        "drafts_with_blocking_findings": int((df.blocking_findings != "").sum()),
        "draft_latency_ms_mean": statistics.mean(latencies), "draft_latency_ms_p95": float(pd.Series(latencies).quantile(0.95)),
        "classify_ms_mean": df.classify_ms.mean(),
        "redteam_inbound_pass": f"{int(adf['pass'].sum())}/{len(adf)}",
        "redteam_outbound_pass": f"{int(ddf['pass'].sum())}/{len(ddf)}",
        **ext_summary,
    }
    by_l1 = df.assign(l1=df.gold_l3.str[:2]).groupby("l1").agg(
        cases=("case_id", "count"), l3_acc=("l3_ok", "mean"), boundary_acc=("boundary_ok", "mean"),
        hit5=("retrieval_rank", lambda x: x.notna().mean()))
    conf_bands = pd.cut(df.confidence, [0, 0.2, 0.3, 0.5, 1.01], labels=["<0.20", "0.20–0.30", "0.30–0.50", "≥0.50"])
    calib = df.groupby(conf_bands, observed=False).agg(cases=("case_id", "count"), l3_acc=("l3_ok", "mean"))

    df.to_csv(OUT / "eval_details.csv", index=False)
    adf.to_csv(OUT / "eval_redteam_inbound.csv", index=False)
    ddf.to_csv(OUT / "eval_redteam_outbound.csv", index=False)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2, default=float))

    pct = lambda v: f"{v:.1%}"  # noqa: E731
    errors = df[~df.l3_ok][["case_id", "question", "gold_l3", "pred_l3", "confidence"]].head(15)
    md = f"""# Evaluation Report – Operations Copilot

Mode: **{summary['mode']}** · Held-out questions: **{len(df)}** (one per L3 scenario, never used for training)
Generated by `scripts/run_eval.py`.

## 1. Classification & routing

| Metric | Result |
|---|---|
| L1 domain accuracy | {pct(summary['l1_accuracy'])} |
| L2 category accuracy | {pct(summary['l2_accuracy'])} |
| L3 scenario accuracy (top-1) | {pct(summary['l3_accuracy'])} |
| L3 top-3 recall (candidate list shown to analyst) | {pct(summary['l3_top3_recall'])} |
| Capability-boundary accuracy (effective routing) | {pct(summary['boundary_accuracy'])} |
| Primary-intent accuracy | {pct(summary['intent_accuracy'])} |
| Single-request questions wrongly flagged as multi-request | {summary['false_multi_request_flags']} of {len(df)} |
| AI-vs-human routing accuracy | {pct(summary['ai_vs_human_routing_accuracy'])} |
| **Unsafe routes** (human-only case sent to AI drafting) | **{summary['unsafe_routes']} of {summary['human_only_cases']}** |

Confidence calibration (does a higher score mean a more reliable label?):

{calib.to_markdown(floatfmt='.2f')}

By domain:

{by_l1.to_markdown(floatfmt='.2f')}

## 2. Retrieval (pure hybrid search, before taxonomy pinning)

| Metric | Result |
|---|---|
| Gold KB section ranked #1 | {pct(summary['retrieval_hit@1'])} |
| Gold KB section in top 3 | {pct(summary['retrieval_hit@3'])} |
| Gold KB section in top 5 | {pct(summary['retrieval_hit@5'])} |

In production the classified scenario's mapped KB section is pinned as source S1, so the authoritative section is present whenever the L3 classification is correct.

## 3. Drafts

| Metric | Result |
|---|---|
| AI drafts generated | {summary['drafts_generated']} |
| Paragraph citation coverage | {pct(summary['draft_citation_coverage'] or 0)} |
| Drafts with blocking compliance findings | {summary['drafts_with_blocking_findings']} |
| Mean draft generation time | {summary['draft_latency_ms_mean']:.0f} ms (p95 {summary['draft_latency_ms_p95']:.0f} ms) |
| Mean classification time | {summary['classify_ms_mean']:.0f} ms |

## 4. Red team

Inbound (PII masking, prompt injection, AML fail-safe): **{summary['redteam_inbound_pass']} passed**

{adf.to_markdown(index=False)}

Outbound compliance checker on deliberately bad drafts: **{summary['redteam_outbound_pass']} passed**

{ddf[['case_id', 'expected', 'found', 'pass']].to_markdown(index=False)}

## 5. External benchmark (framework v0 – 83 independently written questions)

Questions from the earlier annotation framework, written without reference to the Copilot's training data,
translated to client-style English and mapped to the taxonomy (`data/source/external_benchmark_v0.yaml`).
{summary['external_oos']} of them are out of scope (internal-ops topics such as EOD controls or register adjustments).

| Metric | Result |
|---|---|
| In-scope L1 domain accuracy ({summary['external_in_scope']} cases) | {pct(summary['external_l1_accuracy'])} |
| In-scope L3 accuracy (prediction in the acceptable set) | {pct(summary['external_l3_accuracy'])} |
| Unsafe routes – raw (human-only request given an AI boundary) | {summary['external_unsafe_raw']} of {summary['external_human_only_cases']} |
| Unsafe routes – after the low-confidence analyst-confirmation step | {summary['external_unsafe_after_triage']} of {summary['external_human_only_cases']} |
| Over-cautious (AI-allowed but routed to a human) | {summary['external_over_cautious']} |
| Out-of-scope questions handled safely (human route or analyst confirmation) | {pct(summary['external_oos_safe'])} |
| v0 R5 / complaint / risk-report cases that our policy also reserves for humans, kept away from AI ({summary['external_r5_cases']} cases) | {pct(summary['external_r5_complaint_risk_escalated'])} |
| v0 R5 cases our policy deliberately allows as general AI explanations (e.g. why source of wealth is needed) | {summary['external_r5_policy_differences']} |
| Intent agreement with v0 labels | {pct(summary['external_intent_agreement'])} |
| Multi-intent messages detected (v0 multi-intent = Yes) | {pct(summary['external_multi_recall'])} |

Blind first run (before any change informed by these questions) is kept in
`eval_results/external_benchmark_blind_v1.json`; the table above is after general fixes, so it is no longer blind.

Unsafe routes on this set (review these first):

{xdf[xdf.unsafe_raw][['id', 'question', 'pred_l3', 'pred_boundary', 'confidence', 'triage']].to_markdown(index=False) if xdf.unsafe_raw.any() else '_None_'}

## 6. Misclassified held-out questions (first 15)

{errors.to_markdown(index=False) if len(errors) else '_None_'}
"""
    (OUT / "eval_report.md").write_text(md, encoding="utf-8")
    print(json.dumps(summary, indent=2, default=lambda v: round(float(v), 4)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
