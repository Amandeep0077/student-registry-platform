"""Student roster — server-side search, filter, sort, pagination, and full CRUD."""

from __future__ import annotations

import pandas as pd
import streamlit as st
from api_client import (
    API_PREFIX,
    ApiError,
    api_download_bytes,
    cached_all_students,
    cached_analytics,
    cached_courses,
    data_version,
    fetch_students,
    get_api_base,
)
from components import (
    GRADES,
    add_student_dialog,
    delete_student_dialog,
    edit_student_dialog,
    show_backend_offline,
    student_drawer,
)

if not st.session_state.get("backend_online"):
    st.title("Student roster", icon=":material/group:", anchor=False)
    show_backend_offline(st.session_state.get("backend_error") or "Backend is offline.")
    st.stop()

try:
    courses = cached_courses(get_api_base(), data_version())
    summary = cached_analytics(get_api_base(), data_version())
    all_students = cached_all_students(get_api_base(), data_version())
except Exception as exc:
    show_backend_offline(str(exc))
    st.stop()

class_avg = float(summary.get("avg_marks", 0.0))

# Header row with primary create action.
with st.container(horizontal=True, vertical_alignment="center"):
    with st.container(gap=None):
        st.title("Student roster", icon=":material/group:", anchor=False)
        st.caption("Server-side search, filtering, sorting, and pagination backed by SQLite.")
    with st.container(horizontal=True, horizontal_alignment="right", width="content"):
        if st.button("New student", type="primary", icon=":material/person_add:"):
            add_student_dialog(courses, class_avg)

# Filter toolbar (safe fields bound to query params for shareable views).
with st.container(border=True):
    top_row = st.columns([2.2, 1, 1, 1], vertical_alignment="bottom")
    search = top_row[0].text_input(
        "Search students",
        placeholder="Search by ID, name, email, or course",
        key="roster_search",
    )
    sort_label = top_row[1].selectbox(
        "Sort by",
        options=["ID", "Name", "Marks", "Age", "Course"],
        key="roster_sort",
        bind="query-params",
    )
    order_label = top_row[2].segmented_control(
        "Order",
        options=["Asc", "Desc"],
        default="Asc",
        required=True,
        key="roster_order",
        bind="query-params",
    )
    limit = top_row[3].selectbox(
        "Rows per page",
        options=[5, 10, 20, 50],
        index=1,
        key="roster_limit",
    )

    f_course_col, f_grade_col, f_marks_col = st.columns([1.8, 1.3, 1.5], vertical_alignment="center")
    course_filter = f_course_col.pills(
        "Course filter",
        options=courses,
        selection_mode="single",
        key="roster_course",
        bind="query-params",
    )
    grade_filter = f_grade_col.pills(
        "Grade filter",
        options=GRADES,
        selection_mode="single",
        key="roster_grade",
        bind="query-params",
    )
    marks_range = f_marks_col.slider(
        "Marks range",
        min_value=0,
        max_value=100,
        value=(0, 100),
        key="roster_marks_range",
    )

sort_by = (sort_label or "ID").lower()
order = (order_label or "Asc").lower()
min_marks, max_marks = marks_range

filter_sig = (search.strip(), course_filter, grade_filter, min_marks, max_marks, sort_by, order, limit)
if st.session_state.get("roster_sig") != filter_sig:
    st.session_state["roster_sig"] = filter_sig
    st.session_state["roster_page"] = 1

page_num = int(st.session_state.get("roster_page", 1))

try:
    result = fetch_students(
        search=search.strip() or None,
        course=course_filter,
        grade=grade_filter,
        min_marks=min_marks if min_marks > 0 else None,
        max_marks=max_marks if max_marks < 100 else None,
        sort_by=sort_by,
        order=order,
        page=page_num,
        limit=int(limit),
    )
except ApiError as exc:
    st.error(exc.message, title="Failed to load students", icon=":material/error:")
    st.stop()

items = result["items"]
total = int(result["total"])
total_pages = int(result["total_pages"])

# Result summary + CSV export bar.
export_params = {
    "sort_by": sort_by,
    "order": order,
    **({"search": search.strip()} if search.strip() else {}),
    **({"course": course_filter} if course_filter else {}),
    **({"grade": grade_filter} if grade_filter else {}),
    **({"min_marks": min_marks} if min_marks > 0 else {}),
    **({"max_marks": max_marks} if max_marks < 100 else {}),
}

with st.container(horizontal=True, vertical_alignment="center"):
    first_idx = (page_num - 1) * int(limit) + 1 if total else 0
    last_idx = min(total, page_num * int(limit))
    st.caption(f"Showing **{first_idx}–{last_idx}** of **{total}** matching students")
    with st.container(horizontal=True, horizontal_alignment="right", width="content"):
        if total:
            try:
                csv_bytes = api_download_bytes(f"{API_PREFIX}/students/export/csv", params=export_params)
                st.download_button(
                    "Export filtered CSV",
                    data=csv_bytes,
                    file_name="students_filtered.csv",
                    mime="text/csv",
                    icon=":material/download:",
                )
            except ApiError as exc:
                st.caption(f"Export unavailable: {exc.message}")

# Table with ButtonColumn for one-off row actions (View drawer / Edit / Delete).
if items:
    df = pd.DataFrame(items)[["id", "name", "course", "age", "marks", "grade", "passed", "email"]]
    df["actions"] = [
        [":material/visibility: View", ":material/edit: Edit", ":material/delete: Delete"]
        for _ in range(len(df))
    ]

    st.dataframe(
        df,
        hide_index=True,
        width="stretch",
        column_config={
            "id": st.column_config.TextColumn("ID", width="small", pinned=True),
            "name": st.column_config.TextColumn("Name", width="medium"),
            "course": st.column_config.TextColumn("Course"),
            "age": st.column_config.NumberColumn("Age", width="small"),
            "marks": st.column_config.ProgressColumn(
                "Marks", min_value=0, max_value=100, format="%d"
            ),
            "grade": st.column_config.TextColumn("Grade", width="small"),
            "passed": st.column_config.CheckboxColumn("Pass", width="small"),
            "email": st.column_config.TextColumn("Email"),
            "actions": st.column_config.ButtonColumn(
                "Actions",
                width="small",
                type="secondary",
                key="roster_row_action",
            ),
        },
        alt="Student roster table with per-row actions to view, edit, or delete each record",
    )

    click = st.session_state.get("roster_row_action")
    if click is not None:
        row_idx = int(click["row"])
        label = str(click["label"])
        if 0 <= row_idx < len(items):
            target = items[row_idx]
            if "View" in label:
                student_drawer(target, all_students, courses)
            elif "Edit" in label:
                edit_student_dialog(target, courses)
            elif "Delete" in label:
                delete_student_dialog(target)
else:
    with st.container(border=True):
        st.markdown("**No matching students**")
        st.caption("Try clearing the search query, course filter, grade filter, or marks range.")

# Pagination controls.
p_prev, p_mid, p_next = st.columns([1, 2, 1], vertical_alignment="center")
if p_prev.button(
    "Previous",
    icon=":material/arrow_back:",
    disabled=not result["has_prev"],
    width="stretch",
):
    st.session_state["roster_page"] = max(1, page_num - 1)
    st.rerun()

p_mid.caption(f"Page {page_num} of {total_pages}", text_alignment="center")

if p_next.button(
    "Next",
    icon=":material/arrow_forward:",
    icon_position="right",
    disabled=not result["has_next"],
    width="stretch",
):
    st.session_state["roster_page"] = min(total_pages, page_num + 1)
    st.rerun()
