import json

import pytest

import copilot.service as service_mod
from copilot.service import ApprovalError, client_version


def test_kb_question_end_to_end(svc):
    cid = svc.intake("What time is the daily NAV published?", "INV", actor="alex")
    draft, findings = svc.generate(cid, actor="alex")
    assert draft.mode in ("template", "llm") and "[S1]" in draft.text
    assert not [f for f in findings if f.severity == "BLOCK"]
    r = svc.approve(cid, draft.text, "alex")
    case = svc.store.get_case(cid)
    assert case["status"] == "SENT" and "[S1]" not in case["final_text"]
    assert r["outcome"] == "Accepted as-is"


def test_snapshot_withheld_without_verification(svc):
    cid = svc.intake("Has my redemption been processed?", "INV")
    draft, _ = svc.generate(cid, snapshot={"order_ref": "R-123456", "order_status": "Dealt"},
                            identity_verified=False)
    assert "R-123456" not in draft.text
    assert "verify your identity" in draft.text


def test_blocking_finding_prevents_approval(svc):
    cid = svc.intake("When will I receive my redemption money?", "INV")
    svc.generate(cid, snapshot={"payment_ref": "PAY-1", "currency": "USD", "amount": "100.00",
                                "value_date": "13 Jun 2025", "payment_status": "Released"},
                 identity_verified=True)
    with pytest.raises(ApprovalError):
        svc.approve(cid, "Dear [Name], your money is guaranteed to arrive today. Kind regards", "priya")


def test_high_risk_requires_second_reviewer(svc):
    cid = svc.intake("My father passed away and held Northwind funds. What do we need to do?", "INV", actor="alex")
    draft, _ = svc.generate(cid, actor="alex")
    assert svc.store.get_case(cid)["risk"] == "High"
    with pytest.raises(ApprovalError):
        svc.approve(cid, draft.text, "alex")
    svc.approve(cid, draft.text, "priya")


def test_it_incident_creates_ticket_and_holding_reply(svc):
    cid = svc.intake("We cannot connect to your SFTP server since yesterday.", "DIST")
    case = svc.store.get_case(cid)
    assert case["boundary"] == "IT_INCIDENT" and case["ticket_number"].startswith("INC")
    draft, _ = svc.generate(cid)
    assert draft.mode == "holding" and case["ticket_number"] in draft.text


def test_feedback_loop_promotes_to_kb(svc, monkeypatch):
    captured = []
    monkeypatch.setattr(service_mod, "append_learned_qa", lambda item: captured.append(item))
    monkeypatch.setattr(svc, "reload", lambda: None)
    cid = svc.intake("Where can I check the daily fund prices?", "INV")
    draft, _ = svc.generate(cid)
    svc.approve(cid, draft.text, "priya", promote_to_kb=True)
    cand = [c for c in svc.store.kb_candidates("PENDING") if c["case_id"] == cid][0]
    svc.approve_kb_candidate(cand["id"], "weiling")
    assert captured and captured[0].l3 == svc.store.get_case(cid)["l3"]


def test_client_version_strips_citations():
    assert client_version("Paid on T+3 [S1]. Status dealt [Snapshot].") == "Paid on T+3. Status dealt."


def test_audit_trail_recorded(svc):
    cid = svc.intake("What is the minimum investment for Class A?", "IFA")
    svc.generate(cid)
    actions = [e["action"] for e in svc.store.events(cid)]
    assert actions[:3] == ["INTAKE", "CLASSIFIED", "DRAFT_GENERATED"]
    assert json.loads(svc.store.events(cid)[1]["detail"])["l3"]


def test_report_risk_raises_security_ticket(svc):
    cid = svc.intake("I did not submit this redemption. Please help.", "INV")
    case = svc.store.get_case(cid)
    assert case["boundary"] == "HUMAN_SPECIALIST" and case["team"] == "SEC" and case["risk"] == "High"
    t = svc.store.query("SELECT payload_json FROM tickets WHERE number=?", (case["ticket_number"],))
    assert json.loads(t[0]["payload_json"])["priority"] == "P1"
    draft, _ = svc.generate(cid)
    assert draft.mode == "holding" and "security team" in draft.text


def test_entity_prefill():
    from copilot.entities import extract
    e = extract("Proceeds for order R-2291 of USD 48,215.60 from the Multi-Asset Income Fund A USD MDis")
    assert e["order_ref"] == "R-2291" and e["amount"] == "USD 48,215.60"
    assert e["fund_class"].endswith("Multi-Asset Income Fund A USD MDis")


def test_complaint_override_does_not_raise_it_ticket(svc):
    cid = svc.intake("Nobody has replied to my emails about my redemption for two weeks. "
                     "I want to make a formal complaint.", "INV")
    case = svc.store.get_case(cid)
    assert case["team"] == "CMP" and not case["ticket_number"]
