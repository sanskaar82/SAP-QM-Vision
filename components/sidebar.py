"""Sidebar: branding, navigation, AI mode indicator, demo-data reset."""
import streamlit as st

from components.theme import esc
from database import db
from services import ai_service

PAGES = ["Dashboard", "Supplier Quality Cases", "8D Report Analysis", "Inspection Monitoring", "Feedback History"]


def render() -> str:
    with st.sidebar:
        st.markdown('<div class="brand"><div class="name">SAP QM-Vision</div>'
                    '<div class="sub">AI-Powered Supplier Quality Intelligence</div></div>', unsafe_allow_html=True)
        if "nav" not in st.session_state:  # optional deep links: ?page=3&case=QM-2026-001
            qp = st.query_params
            try:
                st.session_state["nav"] = PAGES[int(qp.get("page", 1)) - 1]
            except (ValueError, IndexError):
                st.session_state["nav"] = PAGES[0]
            if qp.get("case"):
                st.session_state["selected_case"] = qp["case"]
        page = st.radio("Navigation", PAGES, key="nav", label_visibility="collapsed")
        st.markdown("---")
        prov = ai_service.active_provider()
        if prov["mode"] == "live":
            st.markdown(f'<span class="mode-pill mode-live">LIVE AI · {esc(prov["provider"])} / {esc(prov["model"])}</span>',
                        unsafe_allow_html=True)
        else:
            st.markdown('<span class="mode-pill mode-demo">DEMONSTRATION MODE · no API key configured. '
                        'AI results come from prepared samples, not a live model.</span>', unsafe_allow_html=True)
        st.caption("User: Supplier Quality Engineer")
        st.caption("Simulated SAP-style records. No SAP system is connected. AI gives recommendations only; "
                   "the engineer decides.")
        with st.expander("Demo data"):
            st.caption("Restore the original synthetic dataset. This deletes every review, feedback item, uploaded "
                       "report and inspection record you created.")
            confirm = st.checkbox("I understand", key="reset_confirm")
            if st.button("Reset demo data", disabled=not confirm):
                from database import seed
                seed.seed_all(reset=True)
                for k in list(st.session_state.keys()):
                    if k not in ("nav",):
                        del st.session_state[k]
                st.success("Demo data restored.")
                st.rerun()
        c = db.fetch_one("SELECT COUNT(*) n FROM human_feedback")
        st.caption(f"Stored engineer feedback items: {c['n']}")
    return page
