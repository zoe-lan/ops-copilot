"""HTTP API for the Outlook add-in (prototype).

The task pane and this API are served from the same HTTPS origin, so the add-in needs no CORS or
mixed-content exceptions. The API reuses ``CopilotService``: cases opened from Outlook land in the same
store as the Streamlit Workbench, so they appear in the Review Queue, IT Tickets and Insights pages.

Design record: docs/adr/ADR-008-outlook-integration-add-in-first-mailbox-api-later.md

Run locally (see outlook-addin/README.md):
    python scripts/run_outlook_addin.py

Prototype scope: no user authentication (localhost only). Production adds Microsoft Entra ID single
sign-on, hosting in an approved environment and central deployment of the add-in.
"""
from __future__ import annotations

import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from copilot.demo import EXAMPLES, example_snapshot
from copilot.entities import prefill
from copilot.guardrails import Guardrails
from copilot.service import ApprovalError, CopilotService, client_version

ROOT = Path(__file__).resolve().parents[1]
WEB_DIR = ROOT / "outlook-addin" / "web"
ACTOR = os.getenv("ADDIN_ACTOR", "outlook.analyst")   # the analyst using the add-in (no SSO in the prototype)
CHANNEL = "Outlook add-in"
AI = ("AI_KB", "AI_SNAPSHOT")

_svc: CopilotService | None = None


def svc() -> CopilotService:
    global _svc
    if _svc is None:
        _svc = CopilotService()
    return _svc


@asynccontextmanager
async def lifespan(_: FastAPI):
    svc()            # build or load the indexes once at start-up
    yield


app = FastAPI(title="Operations Copilot – Outlook add-in API", version="1.1.0", lifespan=lifespan)


# ----------------------------------------------------------------------------- request models
class AnalyseIn(BaseModel):
    body: str = Field(min_length=1, max_length=20000)
    subject: str = Field(default="", max_length=500)
    requester: Literal["INV", "IFA", "DIST"] = "INV"
    internet_message_id: str | None = Field(default=None, max_length=500)
    conversation_id: str | None = Field(default=None, max_length=500)
    item_id: str | None = Field(default=None, max_length=1000)


class DraftIn(BaseModel):
    snapshot: dict[str, str] = {}
    identity_verified: bool | None = None


class TextIn(BaseModel):
    text: str = Field(min_length=1, max_length=20000)


# ----------------------------------------------------------------------------- views
def _findings(raw: list) -> list[dict]:
    return [{"severity": f["severity"], "rule": f["rule_id"], "message": f["message"],
             "suggestion": f.get("suggestion", "")} for f in raw]


def case_view(case_id: int) -> dict:
    s_ = svc()
    case = s_.store.get_case(case_id)
    if not case:
        raise HTTPException(404, "Case not found")
    sc = s_.tax.get(case["l3"])
    team = s_.tax.team(case["team"])
    flags = json.loads(case["inbound_flags"] or "[]")
    atomic = json.loads(case.get("atomic_json") or "[]")
    multi = ([{"text": a["text"], "l3": a["l3"], "scenario": s_.tax.get(a["l3"]).l3_name,
               "boundary": a.get("boundary", s_.tax.get(a["l3"]).boundary)} for a in atomic]
             if len({a["l3"] for a in atomic}) >= 2 else [])
    ticket = None
    t = s_.store.query("SELECT payload_json FROM tickets WHERE case_id=?", (case_id,))
    if t:
        p = json.loads(t[0]["payload_json"])
        ticket = {"number": p["number"], "priority": p["priority"], "group": p["assignment_group"]}

    snapshot = None
    if case["boundary"] == "AI_SNAPSHOT":
        fields = s_.tax.snapshot_fields(sc.snapshot_template)
        saved = json.loads(case.get("snapshot_json") or "{}")
        pre = prefill(fields, case["message"])
        snapshot = {
            "template": sc.snapshot_template,
            "fields": [{"key": f["key"], "label": f["label"], "example": f["example"],
                        "options": f.get("options"), "value": saved.get(f["key"], pre.get(f["key"], ""))}
                       for f in fields],
            "prefilled": sorted(pre),
            "identity_label": ("Identity verified (registered email + account no. + DOB, or secure portal message)"
                               if case["requester"] == "INV" else "Requester is the distributor / adviser of record"),
        }

    draft = None
    if case.get("draft_text") is not None and case.get("draft_mode"):
        draft = {"text": case["draft_text"], "mode": case["draft_mode"],
                 "latency_ms": case.get("draft_latency_ms"),
                 "sources": json.loads(case.get("sources_json") or "[]"),
                 "findings": _findings(json.loads(case.get("findings_json") or "[]"))}
    return {
        "id": case["id"], "status": case["status"], "channel": case["channel"],
        "path": {"l1": sc.l1_name, "l2": sc.l2_name, "l3": sc.l3, "scenario": sc.l3_name},
        "boundary": case["boundary"], "boundary_label": s_.tax.boundary_label(case["boundary"]),
        "ai_draft": case["boundary"] in AI, "risk": case["risk"], "risk_tier": case.get("risk_tier"),
        "intent": s_.tax.intent_label(case.get("intent") or sc.primary_intent),
        "override": s_.tax.intent_label(case["override_intent"]) if case.get("override_intent") else None,
        "team": team["name"], "sla_days": team.get("sla_days"),
        "confidence": round(case["confidence"] or 0, 3), "method": case["method"],
        "flags": flags, "pii_masked": [f for f in flags if f.startswith("PII_")],
        "masked_message": case["masked_message"], "multi_request": multi, "ticket": ticket,
        "snapshot": snapshot, "draft": draft, "requires_second_reviewer": case["risk"] == "High",
        "final_text": case.get("final_text"), "reviewer": case.get("reviewer"),
        "thread_cases": [c["id"] for c in s_.store.cases_in_conversation(case["mail_conversation_id"], case_id)]
        if case.get("mail_conversation_id") else [],
    }


# ----------------------------------------------------------------------------- endpoints
@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "mode": svc().s.model_label}


@app.get("/api/samples")
def samples() -> list[dict]:
    """Synthetic emails for preview mode (when the task pane is opened outside Outlook)."""
    return [{"label": e["label"], "requester": e["requester"], "subject": e["subject"], "body": e["message"]}
            for e in EXAMPLES]


@app.post("/api/analyse")
def analyse(req: AnalyseIn) -> dict:
    s_ = svc()
    if req.internet_message_id:
        existing = s_.store.case_for_message(req.internet_message_id)
        if existing:                       # the same email opened again: reuse its case, never duplicate
            return {**case_view(existing["id"]), "existing": True}
    cid = s_.intake(req.body, req.requester, channel=CHANNEL, subject=req.subject, actor=ACTOR,
                    mail={"internet_message_id": req.internet_message_id,
                          "conversation_id": req.conversation_id, "item_id": req.item_id})
    return {**case_view(cid), "existing": False}


@app.get("/api/cases/{case_id}")
def get_case(case_id: int) -> dict:
    return case_view(case_id)


@app.get("/api/cases/{case_id}/demo-snapshot")
def demo_snapshot(case_id: int) -> dict:
    """Demo values for the snapshot form (synthetic), coherent with the sample email where one exists."""
    s_ = svc()
    case = s_.store.get_case(case_id)
    if not case:
        raise HTTPException(404, "Case not found")
    label = next((e["label"] for e in EXAMPLES if e["message"].strip() == case["message"].strip()), None)
    return example_snapshot(s_, s_.tax.get(case["l3"]).snapshot_template, label)


@app.post("/api/cases/{case_id}/draft")
def draft(case_id: int, req: DraftIn) -> dict:
    s_ = svc()
    case = s_.store.get_case(case_id)
    if not case:
        raise HTTPException(404, "Case not found")
    if "PROMPT_INJECTION" in json.loads(case["inbound_flags"] or "[]"):
        raise HTTPException(422, "Possible prompt-injection attempt: AI drafting is disabled. Handle manually.")
    snapshot = {k: v for k, v in req.snapshot.items() if v} if case["boundary"] == "AI_SNAPSHOT" else None
    s_.generate(case_id, snapshot=snapshot, identity_verified=req.identity_verified, actor=ACTOR)
    return case_view(case_id)


@app.post("/api/cases/{case_id}/check")
def check(case_id: int, req: TextIn) -> dict:
    s_ = svc()
    case = s_.store.get_case(case_id)
    if not case:
        raise HTTPException(404, "Case not found")
    found = s_.check(case, req.text, mode=case.get("draft_mode") or "llm")
    return {"findings": _findings([f.__dict__ for f in found]), "blocking": Guardrails.blocking(found)}


@app.post("/api/cases/{case_id}/approve")
def approve(case_id: int, req: TextIn) -> dict:
    """The analyst approves the (edited) draft; the add-in then opens Outlook's reply form with it."""
    s_ = svc()
    case = s_.store.get_case(case_id)
    if not case:
        raise HTTPException(404, "Case not found")
    if case["status"] == "SENT":           # already approved (e.g. by the second reviewer)
        return {"approved": True, "client_text": case["final_text"], "outcome": case.get("outcome")}
    try:
        r = s_.approve(case_id, req.text, ACTOR)
    except ApprovalError as e:
        second = "second reviewer" in str(e)
        if second:
            s_.store.update_case(case_id, draft_text=req.text)
            s_.store.log(case_id, ACTOR, "SUBMITTED_FOR_SECOND_REVIEW", {"via": CHANNEL})
        return {"approved": False, "reason": "second_reviewer" if second else "blocking", "message": str(e)}
    return {"approved": True, "client_text": client_version(req.text), "outcome": r["outcome"]}


@app.post("/api/cases/{case_id}/inserted")
def inserted(case_id: int) -> dict:
    """Audit: the approved reply was placed in an Outlook reply form. Sending stays with the analyst."""
    s_ = svc()
    if not s_.store.get_case(case_id):
        raise HTTPException(404, "Case not found")
    s_.store.log(case_id, ACTOR, "INSERTED_INTO_OUTLOOK_REPLY", {"sent_by": "analyst in Outlook"})
    return {"logged": True}


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse("/taskpane.html")


app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
