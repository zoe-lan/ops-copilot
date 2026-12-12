"""Service layer – orchestrates the end-to-end case flow used by the UI, scripts and tests.

  intake ──► inbound guardrails ──► classify ──► (IT_INCIDENT? auto ticket)
     │
  generate ──► sources ──► draft (LLM / template / holding) ──► outbound guardrails ──► PENDING_REVIEW
     │
  approve (maker-checker, BLOCK findings stop approval) ──► SENT ──► feedback ──► KB candidate
  reject  ──► REJECTED (reason captured for continuous improvement)
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
from collections import Counter

from .classifier import Classification, Classifier, Router
from .config import Settings, get_settings
from .drafter import Draft, Drafter
from .guardrails import CITE_RE, Finding, Guardrails
from .kb import QAItem, append_learned_qa, load_kb, load_qa
from .llm import LLMClient
from .retriever import IndexManager
from .store import Store
from .taxonomy import AI_BOUNDARIES, get_taxonomy
from .tickets import build_incident, build_security_incident


class ApprovalError(Exception):
    pass


def client_version(text: str) -> str:
    """Strip internal citation markers before the reply leaves the firm (KB-OPS-01 §8)."""
    t = CITE_RE.sub("", text)
    t = re.sub(r"[ \t]+([.,;:])", r"\1", t)
    return re.sub(r"[ \t]{2,}", " ", t).strip()


class CopilotService:
    def __init__(self, settings: Settings | None = None, rebuild: bool = False, db_path=None):
        self.s = settings or get_settings()
        self.tax = get_taxonomy()
        self.guard = Guardrails()
        self.llm = LLMClient(self.s)
        self.store = Store(db_path or self.s.db_path)
        self._load(rebuild)

    # ------------------------------------------------------------------ loading
    def _load(self, rebuild: bool = False) -> None:
        self.docs, self.chunks = load_kb()
        self.qa = load_qa()
        self.index_mgr = IndexManager(self.s, self.llm)
        self.kb_index, self.qa_index, self.index_rebuilt = self.index_mgr.build_or_load(
            self.chunks, self.qa, force=rebuild)
        labelled = [json.loads(x) for x in (self.s.data_dir / "training/labeled_requests.jsonl")
                    .read_text(encoding="utf-8").splitlines() if x.strip()]
        X, y = Router.training_data(self.tax, self.qa, self.chunks, labelled)
        key = hashlib.sha256(("\n".join(X) + "|".join(y)).encode()).hexdigest()[:16]
        self.router = Router(self.s)
        if rebuild or not self.router.load(key):
            self.router.fit(X, y, key)
        self.classifier = Classifier(self.tax, self.router, self.qa_index, self.llm, self.s)
        self.drafter = Drafter(self.tax, self.kb_index, self.chunks, self.qa, self.llm, self.guard,
                               top_k=self.s.top_k)

    def reload(self) -> None:
        """Re-read KB + QA bank and rebuild the index if content changed (called by KB Admin)."""
        self._load(rebuild=False)

    # ------------------------------------------------------------------ helpers
    def _cls_from_case(self, case: dict) -> Classification:
        return Classification(scenario=self.tax.get(case["l3"]), confidence=case["confidence"] or 0,
                              method=case["method"] or "", intent=case.get("intent") or "",
                              override_intent=case.get("override_intent") or "",
                              effective_boundary=case["boundary"], effective_team=case["team"],
                              risk_tier=case.get("risk_tier") or "",
                              atomic=json.loads(case.get("atomic_json") or "[]"))

    def _grounding(self, case: dict, draft_sources: list[str]) -> list[str]:
        s = self.tax.get(case["l3"])
        g = draft_sources + [case["masked_message"] or "", self.drafter.reference.get(s.l3, "")]
        for a in json.loads(case.get("atomic_json") or "[]"):
            g.append(self.drafter.reference.get(a["l3"], ""))
        if case["boundary"] not in AI_BOUNDARIES:
            g.append(self.tax.holding_reply_for(case["boundary"], case["team"],
                                                ticket_id=case.get("ticket_number") or ""))
            t = self.store.query("SELECT payload_json FROM tickets WHERE case_id=?", (case["id"],))
            if t:
                g.append(t[0]["payload_json"])
        return g

    # ------------------------------------------------------------------ intake
    def intake(self, message: str, requester: str, channel: str = "Email", subject: str = "",
               actor: str = "analyst", mail: dict | None = None) -> int:
        """Classify a new enquiry and open a case.

        ``mail`` carries the identifiers of the source email when the request comes from the Outlook
        add-in: ``internet_message_id`` (dedupe), ``conversation_id`` (thread linking) and ``item_id``.
        """
        inbound = self.guard.check_inbound(message)
        cls = self.classifier.classify(inbound.masked_text, inbound)
        s = cls.scenario
        escalated = cls.override_intent or (cls.effective_boundary != s.boundary and cls.risk_tier in ("R4", "R5"))
        risk = "High" if escalated else s.risk          # overrides / escalations need a second reviewer
        case_id = self.store.create_case(
            requester=requester, channel=channel, subject=subject, message=message,
            masked_message=inbound.masked_text, inbound_flags=json.dumps(inbound.flags),
            l1=s.l1, l2=s.l2, l3=s.l3, boundary=cls.effective_boundary, risk=risk, team=cls.effective_team,
            confidence=cls.confidence, method=cls.method, status="CLASSIFIED", drafter=actor,
            intent=cls.intent, override_intent=cls.override_intent, risk_tier=cls.risk_tier,
            atomic_json=json.dumps(cls.atomic),
            mail_message_id=(mail or {}).get("internet_message_id"),
            mail_conversation_id=(mail or {}).get("conversation_id"),
            mail_item_id=(mail or {}).get("item_id"))
        self.store.log(case_id, actor, "INTAKE", {"flags": inbound.flags, "pii_masked": len(inbound.pii_map),
                                                  "channel": channel})
        if mail and mail.get("conversation_id"):
            earlier = [c["id"] for c in self.store.cases_in_conversation(mail["conversation_id"], case_id)]
            self.store.log(case_id, actor, "MAIL_LINKED", {"thread_cases": earlier})
        self.store.log(case_id, "copilot", "CLASSIFIED", {
            "l3": s.l3, "topic_boundary": s.boundary, "effective_boundary": cls.effective_boundary,
            "intent": cls.intent, "risk_tier": cls.risk_tier, "confidence": cls.confidence,
            "method": cls.method, "candidates": cls.candidates, "atomic": cls.atomic,
            "rationale": cls.rationale})
        if inbound.injection:
            return case_id
        if cls.override_intent == "REPORT_RISK":
            self._create_security_ticket(case_id)
        elif not cls.override_intent:            # complaints / escalations are not IT faults
            it_l3 = next((a["l3"] for a in [{"l3": s.l3}] + cls.atomic
                          if self.tax.get(a["l3"]).boundary == "IT_INCIDENT"), None)
            if it_l3:
                self._create_ticket(case_id, it_l3)
        return case_id

    def classification_detail(self, message: str):
        inbound = self.guard.check_inbound(message)
        return inbound, self.classifier.classify(inbound.masked_text, inbound)

    def reclassify(self, case_id: int, l3: str, actor: str) -> None:
        case = self.store.get_case(case_id)
        s = self.tax.get(l3)
        self.store.update_case(case_id, l1=s.l1, l2=s.l2, l3=s.l3, boundary=s.boundary, risk=s.risk,
                               team=s.team, confidence=1.0, method="manual", status="CLASSIFIED",
                               intent=s.primary_intent, override_intent="", risk_tier=s.risk_tier,
                               atomic_json="[]")
        self.store.add_feedback(case_id=case_id, reviewer=actor, outcome="Reclassified",
                                reason_code="WRONG_CLASSIFICATION", comment=f"{case['l3']} -> {l3}",
                                corrected_l3=l3, edit_ratio=None)
        self.store.log(case_id, actor, "RECLASSIFIED", {"from": case["l3"], "to": l3})
        if s.boundary == "IT_INCIDENT" and not case.get("ticket_number"):
            self._create_ticket(case_id)

    def _create_security_ticket(self, case_id: int) -> dict:
        case = self.store.get_case(case_id)
        payload = build_security_incident(case_id, self.tax.intent_label(case["override_intent"]),
                                          self.tax.requester_label(case["requester"]), case["channel"],
                                          case["masked_message"], self.store.next_ticket_seq())
        self.store.add_ticket(payload)
        self.store.update_case(case_id, ticket_number=payload["number"])
        self.store.log(case_id, "copilot", "SECURITY_TICKET_CREATED", {"number": payload["number"]})
        return payload

    def _create_ticket(self, case_id: int, l3: str | None = None) -> dict:
        case = self.store.get_case(case_id)
        s = self.tax.get(l3 or case["l3"])
        payload = build_incident(case_id, s.l2, s.l3, s.l3_name, self.tax.requester_label(case["requester"]),
                                 case["channel"], case["masked_message"], case["requester"],
                                 self.store.next_ticket_seq())
        self.store.add_ticket(payload)
        self.store.update_case(case_id, ticket_number=payload["number"])
        self.store.log(case_id, "copilot", "TICKET_CREATED", {"number": payload["number"],
                                                              "priority": payload["priority"]})
        return payload

    # ------------------------------------------------------------------ drafting
    def generate(self, case_id: int, snapshot: dict | None = None, identity_verified: bool | None = None,
                 actor: str = "analyst") -> tuple[Draft, list[Finding]]:
        case = self.store.get_case(case_id)
        cls = self._cls_from_case(case)
        ticket = None
        if case.get("ticket_number"):
            t = self.store.query("SELECT payload_json FROM tickets WHERE number=?", (case["ticket_number"],))
            ticket = json.loads(t[0]["payload_json"]) if t else None
        flags = json.loads(case["inbound_flags"] or "[]")
        draft = self.drafter.draft(case["masked_message"], case["requester"], cls, snapshot,
                                   identity_verified, ticket=ticket, disable_ai="PROMPT_INJECTION" in flags)
        findings = self.check(case, draft.text, [c.text for c in draft.sources], snapshot, identity_verified,
                              len(draft.sources), draft.mode)
        self.store.update_case(
            case_id, status="PENDING_REVIEW" if draft.text else "MANUAL", draft_text=draft.text,
            draft_mode=draft.mode, draft_latency_ms=draft.latency_ms,
            sources_json=json.dumps([{"id": c.chunk_id, "citation": c.citation} for c in draft.sources]),
            snapshot_json=json.dumps(snapshot or {}),
            identity_verified={True: "Yes", False: "No"}.get(identity_verified, "N/A"),
            findings_json=json.dumps([f.__dict__ for f in findings]), prompt_version=draft.prompt_version,
            model=draft.model or self.s.model_label, drafter=actor)
        self.store.log(case_id, actor, "DRAFT_GENERATED", {
            "mode": draft.mode, "latency_ms": draft.latency_ms, "sources": [c.chunk_id for c in draft.sources],
            "findings": [f.rule_id for f in findings], "tokens": draft.prompt_tokens + draft.completion_tokens})
        return draft, findings

    def check(self, case: dict, text: str, source_texts: list[str] | None = None, snapshot: dict | None = None,
              identity_verified: bool | None = None, n_sources: int | None = None,
              mode: str = "llm") -> list[Finding]:
        if source_texts is None:   # re-check of an edited draft: reload the original sources
            ids = [s["id"] for s in json.loads(case.get("sources_json") or "[]")]
            source_texts = [self.drafter.chunks[i].text for i in ids if i in self.drafter.chunks]
            n_sources = len(ids)
            snapshot = json.loads(case.get("snapshot_json") or "{}")
            identity_verified = {"Yes": True, "No": False}.get(case.get("identity_verified"))
        s = self.tax.get(case["l3"])
        verify_scope = identity_verified if (s.boundary == "AI_SNAPSHOT" and case["requester"] == "INV") else None
        return self.guard.check_outbound(text, self._grounding(case, source_texts), snapshot, verify_scope,
                                         n_sources or 0, require_citations=(mode in ("llm", "template")
                                                                            and case["boundary"] in AI_BOUNDARIES))

    # ------------------------------------------------------------------ review
    def approve(self, case_id: int, final_text: str, reviewer: str, comment: str = "",
                promote_to_kb: bool = False) -> dict:
        case = self.store.get_case(case_id)
        findings = self.check(case, final_text, mode=case.get("draft_mode") or "llm")
        if Guardrails.blocking(findings):
            raise ApprovalError("Blocking compliance findings: " +
                                ", ".join(f.rule_id for f in findings if f.severity == "BLOCK"))
        if case["risk"] == "High" and reviewer == case.get("drafter"):
            raise ApprovalError("High-risk scenario: a second reviewer (different user) must approve (maker-checker).")
        ratio = 1 - difflib.SequenceMatcher(None, case.get("draft_text") or "", final_text).ratio()
        outcome = "Accepted as-is" if ratio < 0.02 else "Edited"
        self.store.update_case(case_id, status="SENT", final_text=client_version(final_text), reviewer=reviewer,
                               outcome=outcome, approved_at=self.store.query("SELECT datetime('now','localtime') t")[0]["t"],
                               findings_json=json.dumps([f.__dict__ for f in findings]))
        self.store.add_feedback(case_id=case_id, reviewer=reviewer, outcome=outcome, reason_code="",
                                comment=comment, corrected_l3=None, edit_ratio=round(ratio, 3))
        self.store.log(case_id, reviewer, "APPROVED_SENT", {"outcome": outcome, "edit_ratio": round(ratio, 3)})
        if promote_to_kb and case["boundary"] in AI_BOUNDARIES:
            cid = self.store.add_kb_candidate(case_id=case_id, l3=case["l3"], requester=case["requester"],
                                              question=case["masked_message"], answer=client_version(final_text),
                                              proposed_by=reviewer)
            self.store.log(case_id, reviewer, "KB_CANDIDATE_PROPOSED", {"candidate_id": cid})
        return {"outcome": outcome, "edit_ratio": ratio}

    def reject(self, case_id: int, reviewer: str, reason_code: str, comment: str = "") -> None:
        self.store.update_case(case_id, status="REJECTED", reviewer=reviewer, outcome="Rejected",
                               reject_reason=reason_code)
        self.store.add_feedback(case_id=case_id, reviewer=reviewer, outcome="Rejected", reason_code=reason_code,
                                comment=comment, corrected_l3=None, edit_ratio=None)
        self.store.log(case_id, reviewer, "REJECTED", {"reason": reason_code, "comment": comment})

    # ------------------------------------------------------------------ knowledge base loop
    def approve_kb_candidate(self, cid: int, reviewer: str, answer_override: str | None = None) -> None:
        cand = [c for c in self.store.kb_candidates() if c["id"] == cid][0]
        s = self.tax.get(cand["l3"])
        n = sum(1 for q in self.qa if q.l3 == s.l3) + 1
        append_learned_qa(QAItem(qa_id=f"QA-{s.l3}-L{cid}", l3=s.l3, l2=s.l2, l1=s.l1, boundary=s.boundary,
                                 requester=cand["requester"], question=cand["question"],
                                 answer=answer_override or cand["answer"], answer_type="learned",
                                 kb_ref=s.kb_ref, status="approved", source=f"case#{cand['case_id']}",
                                 version=n))
        self.store.review_kb_candidate(cid, "APPROVED", reviewer)
        self.store.log(cand["case_id"], reviewer, "KB_CANDIDATE_APPROVED", {"candidate_id": cid})
        self.reload()

    def reject_kb_candidate(self, cid: int, reviewer: str, note: str) -> None:
        self.store.review_kb_candidate(cid, "REJECTED", reviewer, note)

    # ------------------------------------------------------------------ metrics
    def metrics(self) -> dict:
        cases = self.store.cases(limit=100000)
        fb = self.store.query("SELECT * FROM feedback")
        drafted = [c for c in cases if c["draft_mode"] in ("llm", "template")]
        findings = Counter()
        for c in cases:
            for f in json.loads(c["findings_json"] or "[]"):
                findings[f["rule_id"]] += 1
        sent = [c for c in cases if c["status"] == "SENT"]
        return {
            "cases": len(cases),
            "by_status": Counter(c["status"] for c in cases),
            "by_l1": Counter(c["l1"] for c in cases),
            "by_boundary": Counter(c["boundary"] for c in cases),
            "by_intent": Counter(c.get("intent") or "" for c in cases),
            "overrides": Counter(c.get("override_intent") for c in cases if c.get("override_intent")),
            "multi_request": sum(1 for c in cases if len({a["l3"] for a in json.loads(c.get("atomic_json") or "[]")}) >= 2),
            "ai_answerable_share": (sum(1 for c in cases if c["boundary"] in ("AI_KB", "AI_SNAPSHOT")) / len(cases)
                                    if cases else 0),
            "avg_latency_ms": (sum(c["draft_latency_ms"] or 0 for c in drafted) / len(drafted) if drafted else 0),
            "outcomes": Counter(c["outcome"] for c in sent + [c for c in cases if c["status"] == "REJECTED"]),
            "findings": findings,
            "reject_reasons": Counter(f["reason_code"] for f in fb if f["outcome"] == "Rejected"),
            "reclassified": sum(1 for f in fb if f["outcome"] == "Reclassified"),
            "tickets": len(self.store.tickets()),
            "kb_pending": len(self.store.kb_candidates("PENDING")),
        }
