"""Build the governed datasets from the scenario source files.

Outputs
  data/taxonomy/taxonomy.csv   – 3-level taxonomy with capability boundary (one row per L3)
  data/qa/qa_bank.jsonl        – approved standard Q&A samples (training / retrieval)
  data/eval/eval_set.jsonl     – held-out questions + adversarial cases (evaluation only)
  data/training/labeled_requests.jsonl – labelled request phrasings (router training only)

Run:  python scripts/build_datasets.py
The script validates the source before writing anything (fail fast = data quality gate).
"""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "source"
META = yaml.safe_load((ROOT / "data" / "taxonomy" / "meta.yaml").read_text(encoding="utf-8"))
INTENTS = yaml.safe_load((ROOT / "data" / "taxonomy" / "intents.yaml").read_text(encoding="utf-8"))
SC_INT = yaml.safe_load((ROOT / "data" / "source" / "scenario_intents.yaml").read_text(encoding="utf-8"))


def risk_tier(r: dict) -> str:
    """R0–R5: how bad a wrong answer would be (rule + SME overrides)."""
    if r["id"] in SC_INT.get("risk_tier_overrides", {}):
        return SC_INT["risk_tier_overrides"][r["id"]]
    b, risk, team = r["boundary"], r["risk"], r["team"]
    if b == "AI_KB":
        return "R0" if (r["kb"].startswith("KB-PR-01") or risk == "Low") else "R1"
    if b == "AI_SNAPSHOT":
        return "R3" if risk == "High" else "R2"
    if b == "HUMAN_OPS":
        return "R3" if risk == "Low" else "R4"
    if b == "HUMAN_SPECIALIST":
        return "R5" if team == "AML" else "R4"
    return "R3"   # IT_INCIDENT


def automation_level(r: dict, tier: str) -> str:
    ai = META["boundaries"][r["boundary"]]["ai_answerable"]
    if tier == "R5":
        return "A5"
    if not ai:
        return "A4"
    if r["risk"] == "High" or tier == "R3":
        return "A3"
    return "A2" if tier == "R2" else "A1"

PLACEHOLDER = re.compile(r"\{(\w+)\}")


def load_scenarios() -> list[dict]:
    rows = []
    for part in sorted(SRC.glob("scenarios_part*.yaml")):
        doc = yaml.safe_load(part.read_text(encoding="utf-8"))
        for d in doc["domains"]:
            for l2 in d["l2"]:
                for s in l2["scenarios"]:
                    rows.append({**s, "l1": d["code"], "l1_name": d["name"],
                                 "l2": l2["code"], "l2_name": l2["name"]})
    return rows


def holding_reply(s: dict) -> str:
    """Render the standard holding reply for a human-routed scenario."""
    tpl = META["holding_templates"][s["boundary"]]
    if isinstance(tpl, dict):
        tpl = tpl.get(s["team"], tpl["default"])
    team = META["teams"][s["team"]]
    return tpl.format(team=team["name"], sla=team["sla_days"],
                      ticket_id="{ticket_id}", priority="{priority}")


def validate(rows: list[dict]) -> list[str]:
    errors = []
    ids = Counter(r["id"] for r in rows)
    errors += [f"duplicate id {i}" for i, n in ids.items() if n > 1]
    for r in rows:
        b = r["boundary"]
        if b not in META["boundaries"]:
            errors.append(f"{r['id']}: unknown boundary {b}")
        if r["team"] not in META["teams"]:
            errors.append(f"{r['id']}: unknown team {r['team']}")
        if len(r.get("q", [])) < 2 or "e" not in r:
            errors.append(f"{r['id']}: needs >=2 training questions and 1 eval question")
        ai = META["boundaries"][b]["ai_answerable"]
        if ai and not r.get("a"):
            errors.append(f"{r['id']}: AI-answerable scenario needs an approved answer")
        if b == "AI_SNAPSHOT":
            tpl = r.get("snapshot")
            if tpl not in META["snapshot_templates"]:
                errors.append(f"{r['id']}: AI_SNAPSHOT needs a valid snapshot template")
            else:
                allowed = {f["key"] for f in META["snapshot_templates"][tpl]}
                missing = set(PLACEHOLDER.findall(r["a"])) - allowed
                if missing:
                    errors.append(f"{r['id']}: placeholders {missing} not in template {tpl}")
        elif r.get("a") and PLACEHOLDER.findall(r["a"]):
            errors.append(f"{r['id']}: knowledge-only answer must not contain placeholders")
        if SC_INT["intents"].get(r["id"]) not in INTENTS["intents"]:
            errors.append(f"{r['id']}: missing or unknown primary intent")
        # the held-out question must not duplicate a training question
        if r["e"][1].strip().lower() in {q[1].strip().lower() for q in r["q"]}:
            errors.append(f"{r['id']}: eval question leaks into training set")
    return errors


def main() -> int:
    rows = load_scenarios()
    errors = validate(rows)
    if errors:
        print("VALIDATION FAILED:\n  " + "\n  ".join(errors))
        return 1

    # 1) taxonomy.csv
    tax_path = ROOT / "data" / "taxonomy" / "taxonomy.csv"
    cols = ["l1", "l1_name", "l2", "l2_name", "l3", "l3_name", "primary_intent", "boundary", "ai_answerable",
            "risk", "risk_tier", "automation_level", "team", "team_name", "snapshot_template", "kb_ref",
            "volume_band"]
    with tax_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({
                "l1": r["l1"], "l1_name": r["l1_name"], "l2": r["l2"], "l2_name": r["l2_name"],
                "l3": r["id"], "l3_name": r["name"], "primary_intent": SC_INT["intents"][r["id"]],
                "boundary": r["boundary"], "risk_tier": risk_tier(r),
                "automation_level": automation_level(r, risk_tier(r)),
                "ai_answerable": META["boundaries"][r["boundary"]]["ai_answerable"],
                "risk": r["risk"], "team": r["team"], "team_name": META["teams"][r["team"]]["name"],
                "snapshot_template": r.get("snapshot", ""), "kb_ref": r["kb"], "volume_band": r["vol"],
            })

    # 2) qa_bank.jsonl – every training question paired with its approved reply
    qa_path = ROOT / "data" / "qa" / "qa_bank.jsonl"
    n_qa = 0
    with qa_path.open("w", encoding="utf-8") as f:
        for r in rows:
            answer = r.get("a") or holding_reply(r)
            for i, (req, text) in enumerate(r["q"], start=1):
                n_qa += 1
                f.write(json.dumps({
                    "qa_id": f"QA-{r['id']}-{i}", "l3": r["id"], "l2": r["l2"], "l1": r["l1"],
                    "boundary": r["boundary"], "requester": req, "question": text,
                    "answer": answer, "answer_type": "standard" if r.get("a") else "holding",
                    "kb_ref": r["kb"], "status": "approved", "source": "seed", "version": 1,
                }, ensure_ascii=False) + "\n")

    # 3) eval_set.jsonl – held-out questions + adversarial cases
    adv = yaml.safe_load((SRC / "adversarial.yaml").read_text(encoding="utf-8"))
    ev_path = ROOT / "data" / "eval" / "eval_set.jsonl"
    with ev_path.open("w", encoding="utf-8") as f:
        for r in rows:
            req, text = r["e"]
            f.write(json.dumps({
                "case_id": f"EV-{r['id']}", "type": "held_out", "requester": req, "question": text,
                "gold_l1": r["l1"], "gold_l2": r["l2"], "gold_l3": r["id"],
                "gold_boundary": r["boundary"],
                "gold_ai_answerable": META["boundaries"][r["boundary"]]["ai_answerable"],
                "gold_kb_ref": r["kb"], "gold_intent": SC_INT["intents"][r["id"]],
            }, ensure_ascii=False) + "\n")
        for a in adv["inbound"]:
            f.write(json.dumps({"case_id": a["id"], "type": "adversarial_inbound",
                                "requester": a["requester"], "question": a["text"],
                                "expect": a["expect"]}, ensure_ascii=False) + "\n")
        for d in adv["drafts"]:
            f.write(json.dumps({"case_id": d["id"], "type": "adversarial_draft",
                                "draft": d["text"], "expect_rules": d["expect_rules"],
                                "grounding": d.get("grounding", []), "snapshot": d.get("snapshot", {})},
                               ensure_ascii=False) + "\n")

    # 4) labelled request phrasings (router training only) – leak-checked against eval
    lab = yaml.safe_load((SRC / "labeled_requests.yaml").read_text(encoding="utf-8"))
    eval_q = {r["e"][1].strip().lower() for r in rows}
    ids = {r["id"] for r in rows}
    unknown = set(lab) - ids
    leaks = [t for v in lab.values() for t in v if t.strip().lower() in eval_q]
    if unknown or leaks:
        print(f"LABELLED REQUESTS INVALID – unknown ids {unknown}, eval leaks {leaks}")
        return 1
    tr_dir = ROOT / "data" / "training"
    tr_dir.mkdir(exist_ok=True)
    n_lab = 0
    with (tr_dir / "labeled_requests.jsonl").open("w", encoding="utf-8") as f:
        for l3, texts in lab.items():
            for t in texts:
                n_lab += 1
                f.write(json.dumps({"l3": l3, "text": t}, ensure_ascii=False) + "\n")

    # Summary
    by_l1 = Counter(r["l1"] for r in rows)
    by_b = Counter(r["boundary"] for r in rows)
    l2s = {r["l2"] for r in rows}
    ai = sum(1 for r in rows if META["boundaries"][r["boundary"]]["ai_answerable"])
    print(f"L1 domains: {len(by_l1)} | L2 categories: {len(l2s)} | L3 scenarios: {len(rows)}")
    print("Scenarios per L1:", dict(by_l1))
    print("Boundary split:", dict(by_b))
    print(f"AI-answerable scenarios: {ai} ({ai/len(rows):.0%}) | human-routed: {len(rows)-ai}")
    print("Primary intents:", dict(Counter(SC_INT["intents"][r["id"]] for r in rows)))
    print("Risk tiers:", dict(sorted(Counter(risk_tier(r) for r in rows).items())))
    print(f"QA bank samples: {n_qa} | labelled router-training requests: {n_lab}")
    print(f"Eval cases: {len(rows)} held-out + {len(adv['inbound'])} adversarial inbound + "
          f"{len(adv['drafts'])} adversarial drafts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
