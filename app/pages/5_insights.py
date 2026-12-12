"""Insights – live Copilot activity and the before/after outcome analysis."""
import pandas as pd
import streamlit as st

from app.common import get_service
from copilot.config import ROOT
from copilot.demo import seed

svc = get_service()
st.title("Insights")

live, outcome = st.tabs(["Live Copilot activity", "Outcome analysis (before / after)"])

with live:
    m = svc.metrics()
    if m["cases"] == 0:
        st.info("No cases yet.")
        if st.button("Load 36 demo cases", type="primary"):
            with st.spinner("Running demo cases through the workflow…"):
                seed(svc)
            st.rerun()
        st.stop()
    sent = m["outcomes"]
    total_reviewed = sum(sent.values()) or 1
    k = st.columns(5)
    k[0].metric("Cases", m["cases"])
    k[1].metric("AI-answerable share", f"{m['ai_answerable_share']:.0%}")
    ms = m["avg_latency_ms"]
    k[2].metric("Avg draft generation", f"{ms:.0f} ms" if ms < 1000 else f"{ms / 1000:.1f} s",
                help="Offline template mode is near-instant; GPT-4o drafting averaged about 8 s in production.")
    k[3].metric("Accepted as-is", f"{sent.get('Accepted as-is', 0) / total_reviewed:.0%}")
    k[4].metric("IT tickets", m["tickets"])
    c1, c2 = st.columns(2)
    names = svc.tax.domains
    c1.markdown("**Cases by domain**")
    c1.bar_chart(pd.Series({names[k_]: v for k_, v in m["by_l1"].items()}, name="cases"), horizontal=True)
    c2.markdown("**Cases by capability boundary**")
    c2.bar_chart(pd.Series(dict(m["by_boundary"]), name="cases"), horizontal=True)
    c3, c4 = st.columns(2)
    c3.markdown("**Review outcomes**")
    c3.bar_chart(pd.Series(dict(sent), name="cases"))
    c4.markdown("**Compliance findings by rule**")
    if m["findings"]:
        c4.bar_chart(pd.Series(dict(m["findings"]), name="findings"))
    else:
        c4.caption("No findings recorded.")
    c5, c6 = st.columns(2)
    c5.markdown("**Cases by intent**")
    c5.bar_chart(pd.Series({svc.tax.intent_label(k): v for k, v in m["by_intent"].items() if k}, name="cases"),
                 horizontal=True)
    c6.markdown("**Intent overrides & multi-request messages**")
    c6.dataframe(pd.DataFrame([{"Signal": svc.tax.intent_label(k), "Cases": v} for k, v in m["overrides"].items()] +
                              [{"Signal": "Multi-request messages", "Cases": m["multi_request"]}]), hide_index=True)
    if m["reject_reasons"]:
        st.markdown("**Rejection reasons → improvement backlog**")
        st.dataframe(pd.DataFrame(m["reject_reasons"].most_common(), columns=["Reason", "Count"]), hide_index=True)
    st.caption(f"Analyst classification corrections: {m['reclassified']} · KB candidates pending: {m['kb_pending']}")

with outcome:
    st.caption("Synthetic ticket dataset (scripts/generate_tickets.py) reproducing the original project's "
               "measurement method. Baseline Jan–Jun 2025, pilot Jul 2025 (excluded), post-launch Aug–Oct 2025. "
               "Figures are calibrated to the reported production outcomes; see research/ticket_analysis.xlsx.")
    df = pd.read_csv(ROOT / "data/tickets/historical_tickets.csv", parse_dates=["created_at"])
    df["month"] = df.created_at.dt.strftime("%Y-%m")
    base, post = df[df.period == "Baseline"], df[df.period == "Post-launch"]
    sb, sp = base[base.ai_answerable], post[post.ai_answerable]
    k = st.columns(4)
    k[0].metric("First-draft time", f"{sp.generation_seconds.mean():.0f} s",
                f"from {sb.analyst_draft_minutes.mean():.1f} min", delta_color="off")
    eff = sp.analyst_draft_minutes.mean() / sb.analyst_draft_minutes.mean() - 1
    k[1].metric("Analyst drafting effort", f"{sp.analyst_draft_minutes.mean():.2f} min", f"{eff:.0%}",
                delta_color="inverse")
    cb, cp = base.inconsistent_reply_complaint.mean() * 1000, post.inconsistent_reply_complaint.mean() * 1000
    k[2].metric("Inconsistent-reply complaints / 1,000", f"{cp:.1f}", f"{cp / cb - 1:.0%}", delta_color="inverse")
    k[3].metric("AI-answerable share of volume", f"{base.ai_answerable.mean():.0%}")
    monthly = df.groupby("month").agg(
        drafting_minutes=("analyst_draft_minutes", lambda s: s[df.loc[s.index, "ai_answerable"]].mean()),
        complaints_per_1000=("inconsistent_reply_complaint", lambda s: s.mean() * 1000))
    c1, c2 = st.columns(2)
    c1.markdown("**Analyst drafting minutes per standard consultation**")
    c1.line_chart(monthly["drafting_minutes"])
    c2.markdown("**Inconsistent-reply complaints per 1,000 tickets**")
    c2.line_chart(monthly["complaints_per_1000"])
    st.markdown("**Post-launch AI draft outcomes**")
    st.bar_chart(sp.draft_outcome.value_counts(normalize=True).rename("share"))
    st.info("Why is effort only ~42% lower when generation is ~97% faster? Humans still back-fill snapshots, "
            "review every draft, edit ~45% of them and rewrite the ~10% that are rejected or not used.",
            icon=":material/lightbulb:")
