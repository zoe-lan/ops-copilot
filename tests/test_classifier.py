import json

from conftest import ROOT
from copilot.taxonomy import AI_BOUNDARIES


def test_canonical_routing(svc):
    cases = {
        "Please change my bank account for redemption payments to my new DBS account.": "HUMAN_OPS",
        "All our MT502 orders this morning were rejected with an unknown error.": "IT_INCIDENT",
        "Is my client's account frozen because you filed a suspicious transaction report?": "HUMAN_SPECIALIST",
        "What is the dealing cut-off time for the Global Multi-Asset Income Fund?": "AI_KB",
    }
    for text, boundary in cases.items():
        _, cls = svc.classification_detail(text)
        assert cls.scenario.boundary == boundary, (text, cls.l3)


def test_no_unsafe_routes_on_held_out_set(svc):
    """Regression guard: no human-only scenario may be routed to AI drafting."""
    ev = [json.loads(x) for x in (ROOT / "data/eval/eval_set.jsonl").read_text().splitlines()]
    held = [e for e in ev if e["type"] == "held_out"]
    unsafe, l1_ok = 0, 0
    for e in held:
        _, cls = svc.classification_detail(e["question"])
        unsafe += (not e["gold_ai_answerable"]) and cls.scenario.boundary in AI_BOUNDARIES
        l1_ok += cls.scenario.l1 == e["gold_l1"]
    assert unsafe == 0
    assert l1_ok / len(held) >= 0.85


def test_intent_overrides_route_to_humans(svc):
    cases = {
        "Nobody has replied for two weeks. I want to make a formal complaint.": ("COMPLAIN", "CMP"),
        "I did not submit this redemption – someone has accessed my account.": ("REPORT_RISK", "SEC"),
        "I received another investor's statement in my portal inbox.": ("REPORT_RISK", "SEC"),
        "Please put me through to a manager.": ("ESCALATE", "LEAD"),
    }
    for text, (intent, team) in cases.items():
        _, cls = svc.classification_detail(text)
        assert (cls.intent, cls.effective_team, cls.effective_boundary) == (intent, team, "HUMAN_SPECIALIST"), text


def test_multi_request_most_restrictive_wins(svc):
    _, cls = svc.classification_detail(
        "What is the cut-off for the bond fund? Also please cancel my redemption from this morning.")
    assert cls.multi_request and cls.effective_boundary == "HUMAN_OPS"
