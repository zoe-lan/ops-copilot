"""IT Tickets – incidents raised automatically for system-fault enquiries."""
import json

import pandas as pd
import streamlit as st

from app.common import get_service

svc = get_service()
st.title("IT Tickets")
st.caption("System-fault enquiries create an incident in ServiceNow format, assigned to "
           "'IT Service Desk – Fund Servicing Applications'. Client data is minimised – the ticket references the case number.")

tickets = svc.store.tickets()
if not tickets:
    st.info("No incidents yet. Try the 'SWIFT orders rejected' example in the Workbench.")
    st.stop()

rows = []
for t in tickets:
    p = json.loads(t["payload_json"])
    rows.append({"Number": t["number"], "Opened": t["created_at"][:16], "Priority": t["priority"],
                 "State": t["state"], "Short description": p["short_description"], "CI": p["cmdb_ci"],
                 "Case": t["case_id"]})
df = pd.DataFrame(rows)
c1, c2, c3 = st.columns(3)
c1.metric("Open incidents", int((df.State != "Resolved").sum()))
c2.metric("P1 / P2", int(df.Priority.isin(["P1", "P2"]).sum()))
c3.metric("Resolved", int((df.State == "Resolved").sum()))
st.dataframe(df, hide_index=True, use_container_width=True)

num = st.selectbox("Open incident", df.Number.tolist())
t = next(x for x in tickets if x["number"] == num)
p = json.loads(t["payload_json"])
left, right = st.columns([3, 2])
with left:
    st.json(p)
with right:
    state = st.radio("State", ["New", "In Progress", "Resolved"], index=["New", "In Progress", "Resolved"].index(t["state"]),
                     horizontal=True)
    if st.button("Update state") and state != t["state"]:
        svc.store.set_ticket_state(num, state)
        svc.store.log(t["case_id"], "it.servicedesk", "TICKET_STATE", {"number": num, "state": state})
        st.rerun()
    st.markdown("**Production integration (ServiceNow Table API)**")
    st.code(f"""POST https://<instance>.service-now.com/api/now/table/incident
Authorization: Bearer <OAuth token from Key Vault>
Content-Type: application/json

{json.dumps({k: p[k] for k in ('short_description', 'category', 'subcategory', 'impact', 'urgency',
                                 'assignment_group', 'cmdb_ci', 'u_source_case')}, indent=2)}""", language="http")
    st.caption("Priority is derived by ServiceNow from impact × urgency (ITIL matrix), mirrored here as "
               f"{p['priority']}.")
