"""Exercise the GPT-4o code path with a fake client (no network)."""
import json

from copilot.llm import ChatResult
from copilot.service import CopilotService


class FakeLLM:
    available = True

    def __init__(self):
        self.calls = []

    def chat(self, messages, json_mode=False, max_tokens=700):
        self.calls.append(messages)
        if json_mode:   # classifier adjudication
            return ChatResult(json.dumps({"l3": "DL-09", "confidence": 0.9, "rationale": "status question"}), 5)
        return ChatResult("Dear [Name],\n\nThank you for your enquiry. Our records show that subscription order "
                          "S-250610-0042 is Dealt – awaiting settlement [Snapshot]. Contract notes are issued on "
                          "the Business Day after the NAV is calculated [S1].\n\nKind regards,\nClient Services",
                          1200, 900, 120, "gpt-4o")


def test_llm_drafting_and_adjudication(tmp_path):
    svc = CopilotService(db_path=tmp_path / "llm.db")
    fake = FakeLLM()
    svc.drafter.llm = fake
    svc.classifier.llm = fake
    svc.s = svc.s.__class__(**{**svc.s.__dict__, "provider": "openai"})
    svc.classifier.s = svc.s
    _, cls = svc.classification_detail("hmm, my thing from tuesday – done or not?")
    assert cls.method in ("router+llm", "router", "router+safety")
    cid = svc.intake("Has my purchase of the Multi-Asset Income Fund gone through yet? Account NWA-0048213.", "INV")
    draft, findings = svc.generate(cid, snapshot={"order_ref": "S-250610-0042",
                                                  "order_status": "Dealt – awaiting settlement"},
                                   identity_verified=True)
    assert draft.mode == "llm" and draft.prompt_tokens == 900
    prompt = fake.calls[-1][1]["content"]
    assert "SOURCES:" in prompt and "[S1]" in prompt and "IDENTITY VERIFIED: Yes" in prompt
    assert "NWA-" not in prompt          # PII never reaches the model
    assert not [f for f in findings if f.severity == "BLOCK"]


def test_llm_failure_falls_back_to_template(tmp_path):
    svc = CopilotService(db_path=tmp_path / "llm2.db")

    class Broken(FakeLLM):
        def chat(self, *a, **k):
            raise TimeoutError("simulated outage")

    svc.drafter.llm = Broken()
    cid = svc.intake("What time is the daily NAV published?", "INV")
    draft, _ = svc.generate(cid)
    assert draft.mode == "template" and any("LLM unavailable" in n for n in draft.notes)
