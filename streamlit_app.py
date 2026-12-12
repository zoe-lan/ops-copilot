"""Operations Copilot – Streamlit entry point.  Run:  streamlit run streamlit_app.py"""
import streamlit as st

st.set_page_config(page_title="Operations Copilot", page_icon=":material/support_agent:", layout="wide")

from app.common import sidebar  # noqa: E402

pages = {
    "Workspace": [
        st.Page("app/pages/1_workbench.py", title="Copilot Workbench", icon=":material/edit_note:", default=True),
        st.Page("app/pages/2_review_queue.py", title="Review Queue", icon=":material/fact_check:"),
        st.Page("app/pages/3_it_tickets.py", title="IT Tickets", icon=":material/confirmation_number:"),
    ],
    "Knowledge & insights": [
        st.Page("app/pages/4_knowledge_base.py", title="Knowledge Base", icon=":material/menu_book:"),
        st.Page("app/pages/5_insights.py", title="Insights", icon=":material/monitoring:"),
        st.Page("app/pages/6_taxonomy.py", title="Taxonomy", icon=":material/account_tree:"),
    ],
}
nav = st.navigation(pages)
sidebar()
nav.run()
