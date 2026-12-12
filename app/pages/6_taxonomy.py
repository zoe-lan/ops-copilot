"""Taxonomy Explorer – the 3-level problem taxonomy and the capability boundary."""
import pandas as pd
import streamlit as st

from app.common import BOUNDARY_STYLE, get_service

svc = get_service()
tax = svc.tax.df.copy()
st.title("Taxonomy & Capability Boundary")
st.caption(f"{tax.l1.nunique()} business domains (L1) · {tax.l2.nunique()} categories (L2) · "
           f"{len(tax)} scenarios (L3). Built from labelled historical tickets during business research.")

k = st.columns(5)
for i, (b, (color, label)) in enumerate(BOUNDARY_STYLE.items()):
    k[i].metric(label, int((tax.boundary == b).sum()))

st.markdown("**How the boundary is decided (applied to every L3 scenario, highest risk first)**")
st.graphviz_chart("""
digraph G {
  rankdir=LR; node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11, fillcolor="#F5F7FA"];
  q1 [label="Compliance-sensitive, advisory\\nor needs an approval?\\n(AML case, tax advice,\\nprice correction, fees)"];
  q2 [label="System fault?"]; q3 [label="Needs an action in\\nthe fund servicing system?"]; q4 [label="Answer depends on\\ncase-specific data?"];
  s [label="HUMAN_SPECIALIST\\nroute to specialist", fillcolor="#FDE2E1"];
  it [label="IT_INCIDENT\\nauto ticket to IT", fillcolor="#EDE7F6"];
  ops [label="HUMAN_OPS\\nops queue, holding reply", fillcolor="#FFF1DC"];
  snap [label="AI_SNAPSHOT\\nanalyst back-fills facts,\\nAI drafts", fillcolor="#E3EEFC"];
  kb [label="AI_KB\\nAI drafts from knowledge", fillcolor="#E3F5E8"];
  q1 -> s [label="yes"]; q1 -> q2 [label="no"]; q2 -> it [label="yes"]; q2 -> q3 [label="no"];
  q3 -> ops [label="yes"]; q3 -> q4 [label="no"]; q4 -> snap [label="yes"]; q4 -> kb [label="no"];
}""")

st.markdown("**Intent × boundary – topic is not intent**")
st.caption("Action intents (Execute, Modify, Cancel, Compare, Request document) never sit in an AI boundary. "
           "Complain, Report risk and Escalate are detected in the message and override the topic's boundary.")
st.dataframe(pd.crosstab(tax.primary_intent, tax.boundary, margins=True, margins_name="Total"),
             use_container_width=True)
ic = svc.tax.intents
with st.expander("Intent dictionary (16 intents)", icon=":material/psychology:"):
    st.dataframe(pd.DataFrame([{"Intent": k, "Label": v["label"], "Definition": v["definition"],
                                "Example": v["example"], "AI handling": v["ai_handling"], "Routing": v["routing"]}
                               for k, v in ic["intents"].items()]), hide_index=True, use_container_width=True)
with st.expander("Risk tiers R0–R5 and automation ladder", icon=":material/stairs:"):
    c1, c2 = st.columns(2)
    c1.dataframe(pd.DataFrame([{"Tier": k, **v, "Scenarios": int((tax.risk_tier == k).sum())}
                               for k, v in ic["risk_tiers"].items()]), hide_index=True)
    c2.dataframe(pd.DataFrame([{"Level": k, "Label": v["label"], "Scenarios": int((tax.automation_level == k).sum())}
                               for k, v in ic["automation_levels"].items()]), hide_index=True)

st.markdown("**Scenarios by domain and boundary**")
pivot = pd.crosstab(tax.l1_name, tax.boundary, margins=True, margins_name="Total")
st.dataframe(pivot, use_container_width=True)

f1, f2, f3 = st.columns(3)
dom = f1.multiselect("Domain", sorted(tax.l1_name.unique()))
bnd = f2.multiselect("Boundary", list(BOUNDARY_STYLE))
q = f3.text_input("Search scenario")
view = tax
if dom:
    view = view[view.l1_name.isin(dom)]
if bnd:
    view = view[view.boundary.isin(bnd)]
if q:
    view = view[view.l3_name.str.contains(q, case=False)]
st.dataframe(view[["l1", "l2_name", "l3", "l3_name", "primary_intent", "boundary", "risk_tier", "automation_level",
                   "risk", "team_name", "snapshot_template", "kb_ref", "volume_band"]],
             hide_index=True, use_container_width=True)
