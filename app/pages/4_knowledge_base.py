"""Knowledge Base Admin – documents, Q&A candidates from the feedback loop, rules and glossary."""
from datetime import date, timedelta

import pandas as pd
import streamlit as st
import yaml

from app.common import current_user, get_service
from copilot.config import ROOT

svc = get_service()
user = current_user()
is_admin = user["role"] == "kb_admin"

st.title("Knowledge Base")
st.caption("Approved knowledge the Copilot is allowed to use. Every document is versioned with an owner, "
           "effective date and review date. Reviewer-approved replies come back here as Q&A candidates.")
if not is_admin:
    st.info("Read-only view. Switch to **Wei Ling Goh · KB Admin** in the sidebar to edit or approve.",
            icon=":material/lock:")

docs_tab, cand_tab, qa_tab, rules_tab = st.tabs(["Documents", "Q&A candidates", "Q&A bank", "Rules & glossary"])


def bump(v: str) -> str:
    major, _, minor = v.partition(".")
    return f"{major}.{int(minor or 0) + 1}"


# --------------------------------------------------------------------------- documents
with docs_tab:
    rows = [{"Doc": d.doc_id, "Title": d.title, "Type": d.doc_type, "Domain": d.domain, "Version": d.version,
             "Effective": d.effective_date, "Review due": d.review_due, "Owner": d.owner,
             "Status": "⚠️ Review overdue" if d.is_stale else "Current",
             "Sections": sum(1 for c in svc.chunks if c.doc_id == d.doc_id)} for d in svc.docs]
    stale = sum(1 for d in svc.docs if d.is_stale)
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Documents", len(svc.docs))
    k2.metric("Indexed sections", len(svc.chunks))
    k3.metric("Approved Q&A samples", len(svc.qa))
    k4.metric("Reviews overdue", stale)
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
    doc_id = st.selectbox("Open document", [d.doc_id for d in svc.docs],
                          format_func=lambda x: f"{x} · {next(d.title for d in svc.docs if d.doc_id == x)}")
    doc = next(d for d in svc.docs if d.doc_id == doc_id)
    st.caption(f"v{doc.version} · effective {doc.effective_date} · review due {doc.review_due} · owner "
               f"{doc.owner} · approver {doc.approver} · {doc.classification}")
    if is_admin:
        body = st.text_area("Edit document body (Markdown – keep '## N. Title' section headings)", doc.body,
                            height=420, key=f"doc_{doc_id}")
        note = st.text_input("Change note (required)", key=f"note_{doc_id}")
        if st.button("Publish new version", type="primary", disabled=not note.strip() or body == doc.body):
            path = ROOT / doc.path
            raw = path.read_text(encoding="utf-8")
            _, fm, _ = raw.split("---", 2)
            meta = yaml.safe_load(fm)
            meta.update(version=bump(str(doc.version)), effective_date=str(date.today()),
                        review_due=str(date.today() + timedelta(days=365)))
            fm_txt = "\n".join(f'{k}: "{v}"' for k, v in meta.items())
            path.write_text(f"---\n{fm_txt}\n---\n{body}\n", encoding="utf-8")
            with (ROOT / "data/kb/CHANGELOG.md").open("a", encoding="utf-8") as f:
                f.write(f"- {date.today()} · {doc_id} v{doc.version} → v{meta['version']} · {user['id']} · {note}\n")
            svc.store.log(None, user["id"], "KB_DOC_PUBLISHED", {"doc": doc_id, "version": meta["version"],
                                                                 "note": note})
            svc.reload()
            st.success(f"Published {doc_id} v{meta['version']} and re-indexed the knowledge base.")
            st.rerun()
    else:
        st.markdown(doc.body)

# --------------------------------------------------------------------------- candidates
with cand_tab:
    st.caption("Replies that reviewers flagged as good examples. Approving one adds it to the Q&A bank, "
               "retrains the router and re-indexes – the feedback loop.")
    pending = svc.store.kb_candidates("PENDING")
    if not pending:
        st.success("No pending candidates.")
    for c in pending:
        sc = svc.tax.get(c["l3"])
        with st.container(border=True):
            st.markdown(f"**Candidate #{c['id']}** · {sc.l3} {sc.l3_name} · from case #{c['case_id']} · "
                        f"proposed by {c['proposed_by']}")
            st.caption("Question (PII masked)")
            st.text(c["question"])
            ans = st.text_area("Answer to store", c["answer"], key=f"cand_{c['id']}", height=160,
                               disabled=not is_admin)
            b1, b2, _ = st.columns([1, 1, 4])
            if b1.button("Approve", key=f"ca_{c['id']}", disabled=not is_admin, type="primary"):
                svc.approve_kb_candidate(c["id"], user["id"], answer_override=ans)
                st.rerun()
            if b2.button("Reject", key=f"cr_{c['id']}", disabled=not is_admin):
                svc.reject_kb_candidate(c["id"], user["id"], "Not suitable as a standard answer")
                st.rerun()
    done = [c for c in svc.store.kb_candidates() if c["status"] != "PENDING"]
    if done:
        st.markdown("**History**")
        st.dataframe(pd.DataFrame(done)[["id", "l3", "status", "proposed_by", "reviewed_by", "reviewed_at"]],
                     hide_index=True)

# --------------------------------------------------------------------------- QA bank
with qa_tab:
    qtext = st.text_input("Search questions and answers")
    qa = pd.DataFrame([q.__dict__ for q in svc.qa])
    if qtext:
        mask = qa.question.str.contains(qtext, case=False) | qa.answer.str.contains(qtext, case=False)
        qa = qa[mask]
    st.caption(f"{len(qa)} approved samples · seed + learned from the feedback loop")
    st.dataframe(qa[["qa_id", "l3", "requester", "question", "answer", "answer_type", "source"]],
                 hide_index=True, use_container_width=True)

# --------------------------------------------------------------------------- rules
with rules_tab:
    cfg = svc.guard.cfg
    st.markdown(f"**Financial sensitive-term rules** · v{cfg['version']} · effective {cfg['effective_date']}")
    st.dataframe(pd.DataFrame([{"Rule": r["id"], "Category": r["category"], "Severity": r["severity"],
                                "Patterns": len(r["patterns"]), "Message": r["message"]} for r in cfg["outbound"]]),
                 hide_index=True, use_container_width=True)
    st.caption("Plus automatic checks: number grounding, citation coverage/validity, mandatory disclaimers, "
               "unverified disclosure. Rules are changed through Git pull requests approved by Compliance, "
               "and every change is regression-tested with scripts/run_eval.py.")
    gl = yaml.safe_load((ROOT / "data/taxonomy/glossary.yaml").read_text(encoding="utf-8"))
    st.markdown(f"**Business glossary** · v{gl['version']}")
    st.dataframe(pd.DataFrame([{"Client wording (pattern)": k, "Normalised to": v} for k, v in gl["terms"].items()]),
                 hide_index=True, use_container_width=True)
