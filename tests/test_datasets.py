import json
import re

import pandas as pd

from conftest import ROOT


def test_taxonomy_shape():
    tax = pd.read_csv(ROOT / "data/taxonomy/taxonomy.csv")
    assert tax.l1.nunique() == 8
    assert len(tax) >= 120
    assert tax.l3.is_unique


def test_qa_bank_size_and_eval_leakage():
    qa = [json.loads(x) for x in (ROOT / "data/qa/qa_bank.jsonl").read_text().splitlines()]
    assert len(qa) >= 280
    ev = [json.loads(x) for x in (ROOT / "data/eval/eval_set.jsonl").read_text().splitlines()]
    held = {e["question"].lower() for e in ev if e["type"] == "held_out"}
    lab = [json.loads(x) for x in (ROOT / "data/training/labeled_requests.jsonl").read_text().splitlines()]
    assert not held & {q["question"].lower() for q in qa}
    assert not held & {r["text"].lower() for r in lab}


def test_every_kb_reference_resolves():
    sections = set()
    for p in (ROOT / "data/kb").glob("KB-*.md"):
        t = p.read_text()
        did = re.search(r"doc_id: \"?([\w-]+)", t).group(1)
        sections |= {f"{did} §{m}" for m in re.findall(r"^## (\d+)\. ", t, re.M)}
    tax = pd.read_csv(ROOT / "data/taxonomy/taxonomy.csv")
    assert set(tax.kb_ref) <= sections
