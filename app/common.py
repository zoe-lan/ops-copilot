"""Shared UI helpers for the Streamlit pages."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from copilot.service import CopilotService  # noqa: E402

USERS = {
    "Alex Tan · Ops Analyst": {"id": "alex.tan", "role": "analyst"},
    "Priya Nair · Team Lead (Reviewer)": {"id": "priya.nair", "role": "reviewer"},
    "Wei Ling Goh · KB Admin": {"id": "weiling.goh", "role": "kb_admin"},
}
BOUNDARY_STYLE = {
    "AI_KB": ("green", "AI draft · knowledge"),
    "AI_SNAPSHOT": ("blue", "AI draft · knowledge + snapshot"),
    "HUMAN_OPS": ("orange", "Human · system operation"),
    "HUMAN_SPECIALIST": ("red", "Human · specialist / restricted"),
    "IT_INCIDENT": ("violet", "IT incident · auto ticket"),
}
RISK_STYLE = {"Low": "gray", "Medium": "orange", "High": "red"}
REQUESTERS = {"INV": "Individual investor", "IFA": "Fund broker / adviser", "DIST": "Distributor"}
REJECT_REASONS = {
    "WRONG_CLASSIFICATION": "Wrong classification",
    "WRONG_FACTS": "Incorrect or outdated facts",
    "MISSING_INFO": "Missing information",
    "TONE": "Tone / style not appropriate",
    "COMPLIANCE": "Compliance concern",
    "KB_GAP": "Knowledge base gap",
}


@st.cache_resource(show_spinner="Loading knowledge base and models…")
def get_service() -> CopilotService:
    return CopilotService()


def current_user() -> dict:
    name = st.session_state.get("user_name", list(USERS)[0])
    return {"name": name, **USERS[name]}


def boundary_badge(b: str) -> str:
    color, label = BOUNDARY_STYLE.get(b, ("gray", b))
    return f":{color}-badge[{label}]"


def risk_badge(r: str) -> str:
    return f":{RISK_STYLE.get(r, 'gray')}-badge[Risk: {r}]"


def render_findings(findings: list) -> None:
    if not findings:
        st.success("Compliance check passed – no findings.", icon=":material/verified_user:")
        return
    for f in findings:
        f = f if isinstance(f, dict) else f.__dict__
        text = f"**{f['rule_id']}** · {f['category']} — {f['message']}"
        if f.get("match"):
            text += f"  \n_Matched:_ `{f['match']}`"
        if f.get("suggestion"):
            text += f"  \n_Fix:_ {f['suggestion']}"
        (st.error if f["severity"] == "BLOCK" else st.warning)(
            text, icon=":material/block:" if f["severity"] == "BLOCK" else ":material/warning:")


def render_sources(svc: CopilotService, sources: list) -> None:
    for i, s in enumerate(sources, start=1):
        cid = s["id"] if isinstance(s, dict) else s.chunk_id
        c = svc.drafter.chunks.get(cid)
        if not c:
            continue
        label = f"[S{i}] {c.doc_id} {c.section} – {c.heading}"
        with st.expander(label + ("  · pinned by taxonomy" if i == 1 else "")):
            st.caption(f"{c.title} · v{c.version} · effective {c.effective_date}")
            st.markdown(c.text)


def render_audit(svc: CopilotService, case_id: int) -> None:
    ev = svc.store.events(case_id)
    if not ev:
        return
    with st.expander(f"Audit trail ({len(ev)} events)", icon=":material/history:"):
        for e in ev:
            try:
                detail = json.loads(e["detail"]) if e["detail"] else ""
            except json.JSONDecodeError:
                detail = e["detail"]
            st.markdown(f"`{e['ts']}` **{e['action']}** · {e['actor']}")
            if detail:
                st.caption(json.dumps(detail, ensure_ascii=False)[:400])


def sidebar() -> None:
    svc = get_service()
    with st.sidebar:
        st.selectbox("Signed in as (demo)", list(USERS), key="user_name")
        mode = svc.s.model_label
        if svc.s.llm_enabled:
            st.success(mode, icon=":material/smart_toy:")
        else:
            st.info(mode, icon=":material/offline_bolt:")
            st.caption("Add an OpenAI or Azure OpenAI key in `.env` to enable GPT-4o drafting.")
        m = svc.metrics()
        st.caption(f"{m['by_status'].get('PENDING_REVIEW', 0)} awaiting review · {m['tickets']} IT tickets · "
                   f"{m['kb_pending']} KB candidates")
        st.caption("All funds, clients and data are fictional (Northwind Global Funds).")
