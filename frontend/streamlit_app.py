"""Student Registry — Streamlit 1.68 multipage frontend for the FastAPI backend.

Run the backend:
    uvicorn backend.main:app --reload

Run this frontend:
    streamlit run frontend/streamlit_app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

FRONTEND_DIR = Path(__file__).resolve().parent
if str(FRONTEND_DIR) not in sys.path:
    sys.path.insert(0, str(FRONTEND_DIR))

from api_client import DEFAULT_API_BASE, bump_data_version, fetch_health
from components import show_flash_toast

st.set_page_config(
    page_icon=":material/school:",
    layout="wide",
)

# Initialize shared session state once per session.
if "api_base" not in st.session_state:
    st.session_state["api_base"] = DEFAULT_API_BASE
if "api_log" not in st.session_state:
    st.session_state["api_log"] = []
if "data_version" not in st.session_state:
    st.session_state["data_version"] = 0

show_flash_toast()

with st.sidebar:
    st.markdown("**Student Registry**")
    st.caption("FastAPI · SQLite · Streamlit")

    st.text_input(
        "API base URL",
        key="api_base",
        help="Base URL of your running FastAPI server.",
    )

    is_online, health, health_err = fetch_health()
    if is_online and health:
        st.badge(
            f"Online · {health['student_count']} students",
            icon=":material/check_circle:",
            color="green",
        )
        st.caption(f"API v{health['version']} · DB: {health['database']}")
    else:
        st.badge("Offline", icon=":material/cloud_off:", color="red")
        if health_err:
            st.caption("Start backend to load data.")

    if st.button("Refresh data", icon=":material/refresh:", width="stretch"):
        bump_data_version()
        st.rerun()

    st.caption(f"[Swagger docs]({st.session_state['api_base'].rstrip('/')}/docs)")

page = st.navigation(
    [
        st.Page(
            "app_pages/overview.py",
            title="Overview",
            icon=":material/analytics:",
            help=(
                "Cohort KPIs, average marks by course, grade distribution, "
                "and top performers loaded from the FastAPI analytics endpoint."
            ),
            default=True,
        ),
        st.Page(
            "app_pages/roster.py",
            title="Student roster",
            icon=":material/group:",
            help=(
                "Search, filter, sort, and paginate students on the server. "
                "Add, edit, inspect, or delete records and export CSV."
            ),
        ),
        st.Page(
            "app_pages/bulk_tools.py",
            title="Bulk tools & logs",
            icon=":material/upload_file:",
            help=(
                "Download a CSV template, validate and bulk-import students "
                "with dry-run preview, and inspect live API request telemetry."
            ),
        ),
        st.Page(
            "app_pages/architecture.py",
            title="Architecture & API",
            icon=":material/hub:",
            help=(
                "System architecture diagram, backend health diagnostics, "
                "and REST endpoint directory."
            ),
        ),
    ],
    position="top",
)

st.session_state["backend_online"] = is_online
st.session_state["backend_health"] = health
st.session_state["backend_error"] = health_err

page.run()
