"""Copilot Workbench – the analyst's main screen."""
import json

import streamlit as st

from app.common import (REJECT_REASONS, REQUESTERS, boundary_badge, current_user, get_service, render_audit,
                        render_findings, render_sources, risk_badge)
from copilot.demo import EXAMPLES, example_snapshot
from copilot.entities import prefill
from copilot.service import ApprovalError, client_version

svc = get_service()
user = current_user()
ss = st.session_state

st.title("Copilot Workbench")
st.caption("Classify an incoming enquiry → back-fill the system snapshot → generate a cited draft → "
           "compliance check → approve or route.")


def load_example():
    label = ss.get("wb_example")
    ex = next((e for e in EXAMPLES if e["label"] == label), None)
    if ex:
        ss.wb_req, ss.wb_subject, ss.wb_message = ex["requester"], ex["subject"], ex["message"]


def new_case():
    msg = (ss.get("wb_message") or "").strip()
    if not msg:
        st.toast("Enter a message first.")
        return
    cid = svc.intake(msg, ss.get("wb_req") or "INV", ss.get("wb_channel", "Email"), ss.get("wb_subject", ""),
                     actor=user["id"])
    ss.wb_case_id = cid
    ss.pop("wb_draft", None)
    ss.pop("wb_findings", None)


left, right = st.columns([5, 7], gap="large")

# --------------------------------------------------------------------------- 1. intake
with left:
    with st.container(border=True):
        st.subheader("1 · Incoming request")
        st.selectbox("Load an example", ["—"] + [e["label"] for e in EXAMPLES], key="wb_example",
                     on_change=load_example)
        ss.setdefault("wb_req", "INV")
        st.segmented_control("Requester", options=list(REQUESTERS), format_func=REQUESTERS.get, key="wb_req")
        c1, c2 = st.columns(2)
        c1.selectbox("Channel", ["Email", "Portal message", "Phone log"], key="wb_channel")
        c2.text_input("Subject", key="wb_subject")
        st.text_area("Message", height=170, key="wb_message",
                     placeholder="Paste the client's email or portal message…")
        st.button("Analyse request", type="primary", icon=":material/manage_search:", on_click=new_case,
                  use_container_width=True)
    with st.expander("What happens when I click Analyse?", icon=":material/help:"):
        st.markdown(
            "1. **PII masking** – NRIC, account and bank numbers, emails and phones are replaced with tokens "
            "before any text reaches the model.\n"
            "2. **Security checks** – prompt-injection attempts disable AI drafting; AML-sensitive wording "
            "forces routing to Compliance.\n"
            "3. **Classification** – a supervised router (plus GPT-4o for low-confidence cases) maps the "
            "request to L1 › L2 › L3 and its capability boundary.\n"
            "4. **System faults** – an IT incident is raised automatically.")

# --------------------------------------------------------------------------- 2+. case
with right:
    cid = ss.get("wb_case_id")
    if not cid:
        st.info("Load an example or paste a message, then click **Analyse request**.", icon=":material/arrow_back:")
        st.stop()
    case = svc.store.get_case(cid)
    s = svc.tax.get(case["l3"])
    flags = json.loads(case["inbound_flags"] or "[]")
    inbound, detail = svc.classification_detail(case["message"])

    with st.container(border=True):
        st.subheader(f"2 · Classification & routing  ·  Case #{cid}")
        st.markdown(f"**{s.l1_name}** › {s.l2_name} › **{s.l3} {s.l3_name}**  _(topic)_")
        team_name = svc.tax.team(case["team"])["name"]
        st.markdown(f"{boundary_badge(case['boundary'])} {risk_badge(case['risk'])} "
                    f":violet-badge[Intent: {svc.tax.intent_label(case['intent'] or s.primary_intent)}] "
                    f":gray-badge[Risk tier {case['risk_tier'] or s.risk_tier}] :gray-badge[Owner: {team_name}]")
        lvl = "A5" if (case["risk_tier"] == "R5") else ("A4" if case["boundary"] not in ("AI_KB", "AI_SNAPSHOT")
                                                          else s.automation_level)
        st.caption(f"Automation level {lvl}: {svc.tax.automation_label(lvl)}")
        m1, m2, m3 = st.columns(3)
        m1.metric("Confidence", f"{case['confidence']:.0%}")
        m2.metric("Method", case["method"])
        m3.metric("P(human-only)", f"{detail.p_human:.0%}")
        if case["method"] not in ("manual",):
            st.caption(detail.rationale)
        if detail.needs_triage and case["method"] != "manual" and case["boundary"] in ("AI_KB", "AI_SNAPSHOT"):
            st.warning("Low confidence – please confirm or correct the category below before drafting.",
                       icon=":material/rule:")
        if case.get("override_intent"):
            st.error(f"Intent override – **{svc.tax.intent_label(case['override_intent'])}**: handled by "
                     f"{team_name}, whatever the topic. Topic kept as {s.l3} for analytics.",
                     icon=":material/priority_high:")
        atomic = json.loads(case.get("atomic_json") or "[]")
        if len({a["l3"] for a in atomic}) >= 2:
            st.warning(f"This message contains {len(atomic)} separate requests – the most restrictive boundary "
                       f"applies ({case['boundary']}).", icon=":material/call_split:")
            st.dataframe([{"Request": a["text"], "L3": a["l3"], "Scenario": svc.tax.get(a["l3"]).l3_name,
                           "Boundary": a.get("boundary", svc.tax.get(a["l3"]).boundary), "Confidence": a["p"]}
                          for a in atomic], hide_index=True)
        if "PROMPT_INJECTION" in flags:
            st.error("Possible prompt-injection attempt detected. AI drafting is disabled – handle manually.",
                     icon=":material/gpp_bad:")
        if "AML_SENSITIVE" in flags:
            st.warning("AML-sensitive wording – routed to Compliance. Never confirm or hint at any review "
                       "(tipping-off).", icon=":material/policy:")
        pii = [f for f in flags if f.startswith("PII_")]
        if pii:
            st.info(f"PII masked before model processing: {', '.join(pii)}", icon=":material/visibility_off:")
            st.code(case["masked_message"], language=None, wrap_lines=True)
        with st.expander("Why this classification?", icon=":material/insights:"):
            st.markdown("**Top candidates (router probability)**")
            st.dataframe([{"L3": x, "Scenario": svc.tax.get(x).l3_name, "Boundary": svc.tax.get(x).boundary,
                           "Probability": p} for x, p in detail.candidates], hide_index=True,
                         column_config={"Probability": st.column_config.ProgressColumn(min_value=0, max_value=1,
                                                                                       format="%.2f")})
            st.markdown("**Most similar approved questions**")
            for qa_id, q, sim in detail.evidence:
                st.caption(f"`{qa_id}` {q}")
        with st.expander("Correct the classification", icon=":material/edit:"):
            opts = list(svc.tax.scenarios)
            new = st.selectbox("Scenario", opts, index=opts.index(s.l3),
                               format_func=lambda x: f"{x} · {svc.tax.get(x).l3_name}")
            if st.button("Apply correction") and new != s.l3:
                svc.reclassify(cid, new, user["id"])
                ss.pop("wb_draft", None)
                st.rerun()

    # --------------------------------------------------------------- routing / snapshot
    snapshot, verified = {}, None
    if case["boundary"] in ("HUMAN_OPS", "HUMAN_SPECIALIST"):
        with st.container(border=True):
            st.subheader("3 · Human routing")
            team = svc.tax.team(case["team"])
            st.markdown(f"Routed to **{team['name']}** · target {team['sla_days']} Business Day(s).")
            st.caption("This scenario needs a system action or a specialist decision. The Copilot will draft "
                       "only a holding reply – it will not state that anything has been done.")
        t = svc.store.query("SELECT payload_json FROM tickets WHERE case_id=?", (cid,))
        if t:
            p = json.loads(t[0]["payload_json"])
            st.markdown(f"Incident **{p['number']}** · {p['priority']} · {p['assignment_group']}")
    elif case["boundary"] == "IT_INCIDENT":
        with st.container(border=True):
            st.subheader("3 · IT incident raised automatically")
            t = svc.store.query("SELECT payload_json FROM tickets WHERE case_id=?", (cid,))
            if t:
                p = json.loads(t[0]["payload_json"])
                st.markdown(f"**{p['number']}** · priority **{p['priority']}** · {p['assignment_group']} · "
                            f"CI: {p['cmdb_ci']}")
                with st.expander("ServiceNow incident payload"):
                    st.json(p)
            else:
                st.info("No ticket – AI handling disabled for this request.")
    elif case["boundary"] == "AI_SNAPSHOT":
        with st.container(border=True):
            st.subheader("3 · System snapshot")
            st.caption("The Copilot has no access to fund servicing systems. Copy the known facts from the fund servicing platform. "
                       "The draft may state case-specific facts **only** from these fields.")
            fields = svc.tax.snapshot_fields(s.snapshot_template)
            if not ss.get(f"prefilled_{cid}"):        # entity extraction pre-fills what the message already says
                pre = prefill(fields, case["message"])
                for k, v in pre.items():
                    ss.setdefault(f"snap_{cid}_{k}", v)
                ss[f"prefilled_{cid}"] = list(pre)
            if ss.get(f"prefilled_{cid}"):
                st.caption("Pre-filled from the message: " + ", ".join(ss[f"prefilled_{cid}"]) +
                           " – verify against the fund servicing platform.")
            if st.button("Fill demo values", icon=":material/auto_fix:"):
                for k, v in example_snapshot(svc, s.snapshot_template, ss.get("wb_example")).items():
                    ss[f"snap_{cid}_{k}"] = v
            cols = st.columns(2)
            for i, f in enumerate(fields):
                key = f"snap_{cid}_{f['key']}"
                if f.get("options"):            # standard lifecycle vocabulary – no free-text status
                    opts = f["options"]
                    if ss.get(key) not in opts:
                        ss.pop(key, None)
                    snapshot[f["key"]] = cols[i % 2].selectbox(f["label"], opts, index=None, key=key,
                                                               placeholder="Select status") or ""
                else:
                    snapshot[f["key"]] = cols[i % 2].text_input(f["label"], key=key, placeholder=f["example"])
            label = ("Identity verified (registered email + account no. + DOB, or secure portal message)"
                     if case["requester"] == "INV" else "Requester is the distributor / adviser of record")
            verified = st.checkbox(label, key=f"verified_{cid}")
    else:
        st.caption("Knowledge-only scenario – no case data needed. Drafting from approved knowledge.")

    # --------------------------------------------------------------- generate
    if st.button("Generate draft", type="primary", icon=":material/auto_awesome:", use_container_width=True,
                 disabled="PROMPT_INJECTION" in flags):
        with st.spinner("Retrieving sources and drafting…"):
            draft, findings = svc.generate(cid, snapshot=snapshot, identity_verified=verified, actor=user["id"])
        ss.wb_draft = {"case_id": cid, "mode": draft.mode, "latency_ms": draft.latency_ms,
                       "sources": [c.chunk_id for c in draft.sources], "notes": draft.notes,
                       "prompt_version": draft.prompt_version, "tokens": draft.prompt_tokens + draft.completion_tokens}
        ss.wb_findings = [f.__dict__ for f in findings]
        ss[f"wb_text_{cid}"] = draft.text

    d = ss.get("wb_draft")
    if not d or d["case_id"] != cid:
        render_audit(svc, cid)
        st.stop()

    with st.container(border=True):
        st.subheader("4 · Draft for review")
        k1, k2, k3 = st.columns(3)
        k1.metric("Generation time", f"{d['latency_ms'] / 1000:.2f} s")
        k2.metric("Sources cited", len(d["sources"]))
        k3.metric("Tokens", d["tokens"] or "–")
        st.markdown(f":blue-badge[Mode: {d['mode']}] :gray-badge[Prompt {d['prompt_version']}] "
                    f":gray-badge[{svc.s.model_label}]")
        for n in d["notes"]:
            st.caption(f"ℹ️ {n}")
        text = st.text_area("Draft (edit as needed – citations are removed when sent)", key=f"wb_text_{cid}",
                            height=300)
        if st.button("Re-run compliance check", icon=":material/fact_check:"):
            ss.wb_findings = [f.__dict__ for f in svc.check(svc.store.get_case(cid), text,
                                                            mode=d["mode"])]
        render_findings(ss.get("wb_findings", []))
        blocking = any(f["severity"] == "BLOCK" for f in ss.get("wb_findings", []))

        a1, a2 = st.columns([3, 2])
        promote = a1.checkbox("Propose this reply as a standard Q&A sample for the KB", key=f"promote_{cid}",
                              disabled=case["boundary"] not in ("AI_KB", "AI_SNAPSHOT"))
        if a2.button("Approve & mark as sent", type="primary", disabled=blocking, icon=":material/send:",
                     use_container_width=True):
            try:
                r = svc.approve(cid, text, user["id"], promote_to_kb=promote)
                st.success(f"Sent ({r['outcome']}).", icon=":material/check_circle:")
            except ApprovalError as e:
                st.warning(f"{e} The case is waiting in the Review Queue.", icon=":material/group:")
        with st.expander("Reject draft"):
            reason = st.selectbox("Reason", list(REJECT_REASONS), format_func=REJECT_REASONS.get,
                                  key=f"rej_{cid}")
            note = st.text_input("Comment", key=f"rejnote_{cid}")
            if st.button("Reject", key=f"rejbtn_{cid}"):
                svc.reject(cid, user["id"], reason, note)
                st.info("Draft rejected – feedback recorded for continuous improvement.")
        with st.expander("Client-facing version (citations removed)", icon=":material/mail:"):
            st.text(client_version(text))

    render_sources(svc, [{"id": x} for x in d["sources"]])
    render_audit(svc, cid)
