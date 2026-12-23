"""Bulk CSV import/export workflows and live API request telemetry."""

from __future__ import annotations

import pandas as pd
import streamlit as st
from api_client import (
    API_PREFIX,
    ApiError,
    api_download_bytes,
    import_students_csv,
)
from components import set_flash, show_backend_offline

SAMPLE_CSV = """id,name,age,course,marks,email
S101,Aarav Kulkarni,21,Gen AI,91,aarav.kulkarni@example.com
S102,Ishita Sen,22,Data Science,84,ishita.sen@example.com
S103,Devansh Roy,20,Python,72,devansh.roy@example.com
"""

st.title("Bulk tools & API logs", icon=":material/upload_file:", anchor=False)
st.caption("Validate and import cohorts via CSV, export records, and inspect live FastAPI request telemetry.")

if not st.session_state.get("backend_online"):
    show_backend_offline(st.session_state.get("backend_error") or "Backend is offline.")
    st.stop()

col_import, col_export = st.columns([1.6, 1], gap="medium")

with col_import:
    with st.container(border=True, height="stretch"):
        st.subheader("Bulk CSV import", anchor=False)
        st.caption(
            "Required columns: `id`, `name`, `age`, `course`, `marks`, `email`. "
            "Every row is validated by Pydantic v2 before committing to SQLite."
        )
        uploaded = st.file_uploader(
            "Upload CSV file",
            type=["csv"],
            key="bulk_csv_upload",
        )
        if uploaded is not None:
            file_bytes = uploaded.getvalue()
            b_val, b_imp = st.columns(2)
            if b_val.button(
                "Validate (dry run)",
                icon=":material/fact_check:",
                width="stretch",
                key="csv_dry_run",
            ):
                try:
                    res = import_students_csv(uploaded.name, file_bytes, dry_run=True)
                    st.session_state["last_import_report"] = res
                except ApiError as exc:
                    st.error(exc.message, title="CSV validation failed", icon=":material/error:")

            if b_imp.button(
                "Import valid rows",
                type="primary",
                icon=":material/cloud_upload:",
                width="stretch",
                key="csv_commit",
            ):
                try:
                    res = import_students_csv(uploaded.name, file_bytes, dry_run=False)
                    st.session_state["last_import_report"] = res
                    if res["imported_count"] > 0:
                        set_flash(f"Imported {res['imported_count']} students from {uploaded.name}")
                except ApiError as exc:
                    st.error(exc.message, title="CSV import failed", icon=":material/error:")

        report = st.session_state.get("last_import_report")
        if report:
            mode_label = "Dry-run validation" if report["dry_run"] else "Commit completed"
            st.markdown(f"**{mode_label}**")
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Rows", report["total_rows"], border=True)
            m2.metric("Valid", report["valid_rows"], border=True)
            m3.metric("Imported", report["imported_count"], border=True)
            m4.metric("Skipped", report["skipped_count"], border=True)

            if report["preview"]:
                st.caption("Valid record preview (up to 25 rows)")
                st.dataframe(
                    pd.DataFrame(report["preview"]),
                    hide_index=True,
                    width="stretch",
                    alt="Preview of valid student rows ready for import",
                )
            if report["errors"]:
                st.warning(
                    f"{len(report['errors'])} row(s) had validation or duplicate errors.",
                    icon=":material/warning:",
                )
                st.dataframe(
                    pd.DataFrame(report["errors"]),
                    hide_index=True,
                    width="stretch",
                    alt="Row-level CSV validation errors",
                )

with col_export:
    with st.container(border=True, height="stretch"):
        st.subheader("Templates & exports", anchor=False)
        st.caption("Download a starter CSV template or a full database snapshot.")
        st.download_button(
            "Download sample CSV template",
            data=SAMPLE_CSV.encode("utf-8"),
            file_name="student_import_template.csv",
            mime="text/csv",
            icon=":material/description:",
            width="stretch",
        )
        try:
            full_csv = api_download_bytes(f"{API_PREFIX}/students/export/csv")
            st.download_button(
                "Export all students (CSV)",
                data=full_csv,
                file_name="students_all.csv",
                mime="text/csv",
                type="primary",
                icon=":material/download:",
                width="stretch",
            )
        except ApiError as exc:
            st.error(exc.message, title="Export unavailable", icon=":material/error:")

        st.code(SAMPLE_CSV.strip(), language="csv")

# API Activity log section
st.space("small")
with st.container(border=True):
    with st.container(horizontal=True, vertical_alignment="center"):
        with st.container(gap=None):
            st.subheader("API activity log", anchor=False)
            st.caption("Recent requests made from this session, including server-assigned `X-Request-ID` and latency.")
        with st.container(horizontal=True, horizontal_alignment="right", width="content"):
            if st.button("Clear log", icon=":material/delete_sweep:", key="clear_api_log"):
                st.session_state["api_log"] = []
                st.rerun()

    log_entries = st.session_state.get("api_log", [])
    if log_entries:
        log_df = pd.DataFrame(log_entries)
        st.dataframe(
            log_df[["time", "method", "path", "status", "ms", "ok", "request_id"]],
            hide_index=True,
            width="stretch",
            column_config={
                "time": st.column_config.TextColumn("Time", width="small"),
                "method": st.column_config.TextColumn("Method", width="small"),
                "path": st.column_config.TextColumn("Path", width="large"),
                "status": st.column_config.TextColumn("Status", width="small"),
                "ms": st.column_config.NumberColumn("Latency (ms)", format="%.1f", width="small"),
                "ok": st.column_config.CheckboxColumn("OK", width="small"),
                "request_id": st.column_config.TextColumn("Request ID", width="small"),
            },
            alt="Log of recent FastAPI HTTP requests with status codes, latency, and request IDs",
        )
    else:
        st.caption("No API requests recorded yet.")
