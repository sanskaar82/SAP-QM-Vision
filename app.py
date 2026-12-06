"""SAP QM-Vision: AI-Powered Supplier Quality Intelligence (Streamlit entry point)."""
import streamlit as st

st.set_page_config(page_title="SAP QM-Vision", layout="wide", initial_sidebar_state="expanded")

from components import sidebar, theme  # noqa: E402
from database import db, seed  # noqa: E402
from views import dashboard, feedback_history, inspection_monitoring, quality_cases, report_analysis  # noqa: E402

ROUTES = {
    "Dashboard": dashboard.render,
    "Supplier Quality Cases": quality_cases.render,
    "8D Report Analysis": report_analysis.render,
    "Inspection Monitoring": inspection_monitoring.render,
    "Feedback History": feedback_history.render,
}


def main():
    db.init_db()
    if not db.is_seeded():
        with st.spinner("Loading synthetic demonstration data…"):
            seed.seed_all(reset=True)
    theme.inject_css()
    page = sidebar.render()
    ROUTES[page]()


main()
