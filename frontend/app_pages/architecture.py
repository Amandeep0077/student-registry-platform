"""Architecture overview, live diagnostics, and REST API reference."""

from __future__ import annotations

import pandas as pd
import streamlit as st
from api_client import get_api_base
from components import show_backend_offline

st.title("Architecture & API", icon=":material/hub:", anchor=False)
st.caption("System design, live backend diagnostics, and versioned REST endpoint catalog.")

base_url = get_api_base()
health = st.session_state.get("backend_health")

if st.session_state.get("backend_online") and health:
    with st.grid(4, gap="medium"):
        st.metric("Service status", health["status"].upper(), border=True, height="stretch")
        st.metric("API version", f"v{health['version']}", border=True, height="stretch")
        st.metric("Database", health["database"].title(), f"{health['student_count']} rows", delta_color="off", border=True, height="stretch")
        st.metric("Uptime", f"{health['uptime_seconds']:.0f}s", health["environment"], delta_color="off", border=True, height="stretch")
else:
    show_backend_offline(st.session_state.get("backend_error") or "Backend is offline.")

with st.container(border=True):
    st.subheader("System architecture", anchor=False)
    st.caption("Decoupled frontend and backend layers connected over REST/JSON.")
    st.mermaid_chart(
        """
flowchart LR
    UI["Streamlit 1.68 Frontend<br/>(Multipage UI + ECharts)"]
    API["FastAPI Backend<br/>(Routers + Middleware)"]
    VAL["Pydantic v2<br/>(Validation + Computed Fields)"]
    SVC["Service & Repository<br/>(Business Logic + Param SQL)"]
    DB[("SQLite (WAL Mode)<br/>Indexed + Constraints")]

    UI -->|HTTP / JSON| API
    API --> VAL
    VAL --> SVC
    SVC --> DB
        """,
        alt="Architecture diagram showing Streamlit communicating over HTTP JSON with FastAPI, Pydantic v2, service and repository layers, and SQLite in WAL mode",
    )

with st.container(border=True):
    with st.container(horizontal=True, vertical_alignment="center"):
        st.subheader("REST endpoint catalog", anchor=False)
        with st.container(horizontal=True, horizontal_alignment="right", width="content"):
            st.link_button("Swagger UI", f"{base_url}/docs", icon=":material/open_in_new:")
            st.link_button("ReDoc", f"{base_url}/redoc", icon=":material/menu_book:")

    endpoints = pd.DataFrame(
        [
            {"Method": "GET", "Path": "/api/v1/health", "Purpose": "Database readiness probe, version, uptime, and row count"},
            {"Method": "GET", "Path": "/api/v1/students", "Purpose": "Search, filter (course, grade, marks), sort, and paginate"},
            {"Method": "GET", "Path": "/api/v1/students/courses", "Purpose": "Distinct enrolled course names"},
            {"Method": "GET", "Path": "/api/v1/students/next-id", "Purpose": "Next sequential student ID suggestion"},
            {"Method": "GET", "Path": "/api/v1/students/{id}", "Purpose": "Retrieve a single student record"},
            {"Method": "POST", "Path": "/api/v1/students", "Purpose": "Create student with uniqueness and Pydantic v2 validation"},
            {"Method": "PUT / PATCH", "Path": "/api/v1/students/{id}", "Purpose": "Update full or partial student fields"},
            {"Method": "DELETE", "Path": "/api/v1/students/{id}", "Purpose": "Permanently delete a student record"},
            {"Method": "GET", "Path": "/api/v1/students/export/csv", "Purpose": "Download filtered students as CSV"},
            {"Method": "POST", "Path": "/api/v1/students/import/csv", "Purpose": "Bulk validate (dry_run) or import students from CSV"},
            {"Method": "GET", "Path": "/api/v1/analytics/summary", "Purpose": "Cohort KPIs, course stats, and grade distribution"},
        ]
    )
    st.dataframe(
        endpoints,
        hide_index=True,
        width="stretch",
        column_config={
            "Method": st.column_config.TextColumn("Method", width="small"),
            "Path": st.column_config.TextColumn("Path", width="medium"),
            "Purpose": st.column_config.TextColumn("Purpose", width="large"),
        },
        alt="Table of versioned FastAPI REST endpoints and their purposes",
    )
