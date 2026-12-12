"""Review Queue – second-level (maker-checker) review of drafts before they are sent."""
import json

import pandas as pd
import streamlit as st

from app.common import (REJECT_REASONS, boundary_badge, current_user, get_service, render_audit, render_findings,
                        render_sources, risk_badge)
from copilot.service import ApprovalError, client_version

svc = get_service()
user = current_user()
ss = st.session_state

st.title("Review Queue")
st.caption("Every outbound reply is approved by a human. High-risk scenarios need a second reviewer who did "
           "not generate the draft (maker-checker). Blocking compliance findings must be fixed first.")

pending = svc.store.cases("PENDING_REVIEW")
if not pending:
    st.success("Nothing waiting for review.", icon=":material/inbox:")
    st.stop()

df = pd.DataFrame([{
    "Case": c["id"], "Received": c["created_at"][5:16], "Requester": c["requester"], "L3": c["l3"],
    "Scenario": svc.tax.get(c["l3"]).l3_name, "Intent": c.get("intent") or "", "Boundary": c["boundary"],
    "Risk": c["risk"], "Tier": c.get("risk_tier") or "",
    "Mode": c["draft_mode"], "Blocking": sum(1 for f in json.loads(c["findings_json"] or "[]")
                                             if f["severity"] == "BLOCK"),
    "Drafted by": c["drafter"]} for c in pending])
st.dataframe(df, hide_index=True, use_container_width=True,
             column_config={"Blocking": st.column_config.NumberColumn(help="Blocking compliance findings")})

cid = st.selectbox("Open case", df["Case"].tolist(),
                   format_func=lambda x: f"#{x} · {df.set_index('Case').loc[x, 'Scenario']}")
case = svc.store.get_case(cid)
s = svc.tax.get(case["l3"])

c1, c2 = st.columns([5, 7], gap="large")
with c1:
    with st.container(border=True):
        st.subheader("Request")
        st.markdown(f"{boundary_badge(case['boundary'])} {risk_badge(case['risk'])} "
                    f":violet-badge[Intent: {svc.tax.intent_label(case.get('intent') or s.primary_intent)}]")
        st.markdown(f"**{s.l1_name}** › {s.l2_name} › **{s.l3_name}**")
        st.caption(f"{case['requester']} · {case['channel']} · confidence {case['confidence']:.0%} "
                   f"({case['method']})")
        st.text(case["masked_message"])
        snap = json.loads(case["snapshot_json"] or "{}")
        if any(snap.values()):
            st.markdown("**System snapshot (as entered by analyst)**")
            st.dataframe([{"Field": k, "Value": v} for k, v in snap.items() if v], hide_index=True)
            st.caption(f"Identity verified / distributor of record: {case['identity_verified']}")
    render_sources(svc, json.loads(case["sources_json"] or "[]"))
    render_audit(svc, cid)

with c2:
    with st.container(border=True):
        st.subheader("Draft")
        key = f"rq_text_{cid}"
        if key not in ss:
            ss[key] = case["draft_text"] or ""
        text = st.text_area("Edit if needed", key=key, height=320)
        if st.button("Re-run compliance check", icon=":material/fact_check:"):
            ss[f"rq_find_{cid}"] = [f.__dict__ for f in svc.check(case, text, mode=case["draft_mode"])]
        findings = ss.get(f"rq_find_{cid}", json.loads(case["findings_json"] or "[]"))
        render_findings(findings)
        blocking = any(f["severity"] == "BLOCK" for f in findings)
        if s.risk == "High" and user["id"] == case["drafter"]:
            st.warning("You generated this draft. A different reviewer must approve this high-risk case.",
                       icon=":material/group:")
        promote = st.checkbox("Propose as standard Q&A sample for the knowledge base",
                              disabled=case["boundary"] not in ("AI_KB", "AI_SNAPSHOT"), key=f"rq_promote_{cid}")
        if st.button("Approve & send", type="primary", disabled=blocking, icon=":material/send:"):
            try:
                r = svc.approve(cid, text, user["id"], promote_to_kb=promote)
                st.success(f"Approved and sent – {r['outcome']} (edit ratio {r['edit_ratio']:.1%}).")
                st.rerun()
            except ApprovalError as e:
                st.error(str(e))
        with st.expander("Reject"):
            reason = st.selectbox("Reason", list(REJECT_REASONS), format_func=REJECT_REASONS.get, key=f"rq_r_{cid}")
            note = st.text_input("Comment", key=f"rq_n_{cid}")
            if st.button("Reject draft", key=f"rq_rb_{cid}"):
                svc.reject(cid, user["id"], reason, note)
                st.rerun()
        with st.expander("Client-facing version"):
            st.text(client_version(text))
