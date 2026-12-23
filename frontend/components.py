"""Reusable native Streamlit UI helpers and CRUD dialogs."""

from __future__ import annotations

import re
from typing import Any

import streamlit as st
from api_client import (
    ApiError,
    create_student,
    delete_student,
    fetch_next_id,
    update_student,
)

GRADES = ["A+", "A", "B", "C", "F"]
PASS_MARKS = 60
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
STUDENT_ID_RE = re.compile(r"^[A-Z0-9][A-Z0-9_-]{1,19}$")

GRADE_BADGE_COLOR: dict[str, str] = {
    "A+": "green",
    "A": "blue",
    "B": "violet",
    "C": "orange",
    "F": "red",
}


def compute_grade(marks: int) -> str:
    if marks >= 90:
        return "A+"
    if marks >= 80:
        return "A"
    if marks >= 70:
        return "B"
    if marks >= 60:
        return "C"
    return "F"


def grade_badge_md(grade: str) -> str:
    color = GRADE_BADGE_COLOR.get(grade, "gray")
    return f":{color}-badge[{grade}]"


def validate_student_form(values: dict[str, Any], *, editing: bool = False) -> dict[str, str]:
    errors: dict[str, str] = {}
    if not editing:
        sid = str(values.get("id", "")).strip().upper()
        if not STUDENT_ID_RE.match(sid):
            errors["id"] = "Use 2–20 letters, digits, hyphens, or underscores."

    name = " ".join(str(values.get("name", "")).split())
    if not (2 <= len(name) <= 50):
        errors["name"] = "Name must be between 2 and 50 characters."
    elif not name.replace(" ", "").isalpha():
        errors["name"] = "Name must contain only letters and spaces."

    email = str(values.get("email", "")).strip()
    if not EMAIL_RE.match(email):
        errors["email"] = "Enter a valid email address."

    course = " ".join(str(values.get("course", "")).split())
    if not (1 <= len(course) <= 50):
        errors["course"] = "Select or enter a course (1–50 characters)."

    return errors


def show_backend_offline(error_message: str) -> None:
    st.error(
        error_message,
        title="Backend unavailable",
        icon=":material/cloud_off:",
    )
    st.info(
        "Launch the API in a terminal, then click **Refresh** in the sidebar.",
        icon=":material/terminal:",
    )
    st.code("uvicorn backend.main:app --reload", language="bash")


def show_flash_toast() -> None:
    flash = st.session_state.pop("flash_message", None)
    if flash:
        msg, icon = flash
        st.toast(msg, icon=icon)


def set_flash(message: str, icon: str = ":material/check_circle:") -> None:
    st.session_state["flash_message"] = (message, icon)


@st.dialog("Add student", width="medium")
def add_student_dialog(courses: list[str], class_avg: float) -> None:
    st.caption("Creates a student record via `POST /api/v1/students`.")
    if "add_suggested_id" not in st.session_state:
        try:
            st.session_state["add_suggested_id"] = fetch_next_id()
        except ApiError:
            st.session_state["add_suggested_id"] = "S001"

    col_id, col_name = st.columns([1, 2])
    sid = col_id.text_input(
        "Student ID",
        value=st.session_state["add_suggested_id"],
        key="add_sid",
        help="Uppercase letters, digits, '-' or '_'.",
    )
    name = col_name.text_input(
        "Full name",
        placeholder="e.g. Riya Sharma",
        key="add_name",
    )
    email = st.text_input(
        "Email address",
        placeholder="name@example.com",
        key="add_email",
    )
    course = st.selectbox(
        "Course",
        options=courses,
        index=None,
        accept_new_options=True,
        placeholder="Choose an existing course or type a new one",
        key="add_course",
    )
    col_age, col_marks = st.columns(2)
    age = col_age.number_input("Age", min_value=1, max_value=100, value=21, step=1, key="add_age")
    marks = col_marks.slider("Marks", min_value=0, max_value=100, value=78, key="add_marks")

    preview_grade = compute_grade(int(marks))
    delta = marks - class_avg
    st.markdown(
        f"Projected grade: {grade_badge_md(preview_grade)} · "
        f"`{delta:+.1f}` vs class average ({class_avg:.1f})"
    )

    values = {
        "id": sid.strip().upper(),
        "name": name,
        "email": email.strip().lower(),
        "course": course or "",
        "age": int(age),
        "marks": int(marks),
    }
    touched = bool(name or email or course)
    errors = validate_student_form(values, editing=False) if touched else {}
    if errors:
        for field_name, msg in errors.items():
            st.caption(f":red[:material/error:] **{field_name}**: {msg}")

    c_cancel, c_save = st.columns(2)
    if c_cancel.button("Cancel", width="stretch", key="add_cancel"):
        st.session_state.pop("add_suggested_id", None)
        st.rerun()

    if c_save.button(
        "Create student",
        type="primary",
        icon=":material/person_add:",
        width="stretch",
        disabled=(not touched or bool(errors)),
        key="add_submit",
    ):
        try:
            response = create_student(values)
            st.session_state.pop("add_suggested_id", None)
            student = response["student"]
            set_flash(f"Created {student['name']} ({student['id']}) · Grade {student['grade']}")
            st.rerun()
        except ApiError as exc:
            st.error(exc.message, title="Could not create student", icon=":material/error:")


@st.dialog("Edit student", width="medium")
def edit_student_dialog(student: dict[str, Any], courses: list[str]) -> None:
    sid = student["id"]
    st.caption(f"Sends only modified fields via `PATCH /api/v1/students/{sid}`.")

    name = st.text_input("Full name", value=student["name"], key=f"edit_name_{sid}")
    email = st.text_input("Email address", value=student["email"], key=f"edit_email_{sid}")
    course_idx = courses.index(student["course"]) if student["course"] in courses else None
    course = st.selectbox(
        "Course",
        options=courses,
        index=course_idx,
        accept_new_options=True,
        key=f"edit_course_{sid}",
    )
    col_age, col_marks = st.columns(2)
    age = col_age.number_input(
        "Age", min_value=1, max_value=100, value=int(student["age"]), step=1, key=f"edit_age_{sid}"
    )
    marks = col_marks.slider(
        "Marks", min_value=0, max_value=100, value=int(student["marks"]), key=f"edit_marks_{sid}"
    )

    candidate = {
        "name": " ".join(name.split()).title(),
        "email": email.strip().lower(),
        "course": " ".join((course or "").split()),
        "age": int(age),
        "marks": int(marks),
    }
    errors = validate_student_form(candidate, editing=True)
    if errors:
        for field_name, msg in errors.items():
            st.caption(f":red[:material/error:] **{field_name}**: {msg}")

    changes = {k: v for k, v in candidate.items() if v != student[k]}
    if changes:
        with st.container(border=True):
            st.caption("Pending changes")
            for field_name, new_val in changes.items():
                st.markdown(f"- **{field_name}**: `{student[field_name]}` → `{new_val}`")
    else:
        st.caption("No changes yet.")

    c_cancel, c_save = st.columns(2)
    if c_cancel.button("Cancel", width="stretch", key=f"edit_cancel_{sid}"):
        st.rerun()

    if c_save.button(
        "Save changes",
        type="primary",
        icon=":material/save:",
        width="stretch",
        disabled=(not changes or bool(errors)),
        key=f"edit_save_{sid}",
    ):
        try:
            response = update_student(sid, changes)
            updated = response["student"]
            set_flash(f"Updated {updated['name']} ({', '.join(changes)})")
            st.rerun()
        except ApiError as exc:
            st.error(exc.message, title="Could not update student", icon=":material/error:")


@st.dialog("Delete student")
def delete_student_dialog(student: dict[str, Any]) -> None:
    sid = student["id"]
    st.warning(
        f"This permanently deletes **{student['name']}** (`{sid}`) from SQLite. "
        "This action cannot be undone.",
        icon=":material/warning:",
    )
    confirm = st.text_input(
        f"Type {sid} to confirm deletion",
        placeholder=sid,
        key=f"del_confirm_{sid}",
    )
    c_cancel, c_del = st.columns(2)
    if c_cancel.button("Cancel", width="stretch", key=f"del_cancel_{sid}"):
        st.rerun()
    if c_del.button(
        "Delete permanently",
        type="primary",
        icon=":material/delete:",
        width="stretch",
        disabled=(confirm.strip().upper() != sid.upper()),
        key=f"del_go_{sid}",
    ):
        try:
            delete_student(sid)
            set_flash(f"Deleted {student['name']} ({sid})", icon=":material/delete:")
            st.rerun()
        except ApiError as exc:
            st.error(exc.message, title="Could not delete student", icon=":material/error:")


@st.dialog("Student profile", position="right", width=440)
def student_drawer(student: dict[str, Any], all_students: list[dict[str, Any]], courses: list[str]) -> None:
    sid = student["id"]
    total = len(all_students)
    class_avg = sum(s["marks"] for s in all_students) / total if total else 0.0
    overall_rank = 1 + sum(1 for s in all_students if s["marks"] > student["marks"])
    cohort = [s for s in all_students if s["course"] == student["course"]]
    course_rank = 1 + sum(1 for s in cohort if s["marks"] > student["marks"])
    delta = student["marks"] - class_avg
    status_badge = ":green-badge[Passing]" if student["marks"] >= PASS_MARKS else ":red-badge[Needs support]"

    st.caption(f"Student ID · `{sid}`")
    st.subheader(student["name"], anchor=False)
    st.markdown(f"{grade_badge_md(student['grade'])} {status_badge}")

    c1, c2 = st.columns(2)
    c1.metric("Marks", f"{student['marks']}/100", f"{delta:+.1f} vs avg", border=True)
    c2.metric("Overall rank", f"#{overall_rank}", f"of {total} students", delta_color="off", border=True)

    st.progress(student["marks"] / 100.0, text=f"Score progress ({student['marks']}%)")

    st.table(
        {
            ":material/school: Course": student["course"],
            ":material/leaderboard: Course rank": f"#{course_rank} of {len(cohort)}",
            ":material/cake: Age": f"{student['age']} years",
            ":material/mail: Email": f"[{student['email']}](mailto:{student['email']})",
            ":material/schedule: Created": str(student["created_at"]).replace("T", " ").replace("+00:00", " UTC"),
            ":material/update: Updated": str(student["updated_at"]).replace("T", " ").replace("+00:00", " UTC"),
        },
        border="horizontal",
        width="stretch",
        alt=f"Profile details for {student['name']}",
    )

    st.space("small")
    st.caption("To edit or remove this record, use the **Actions** menu on its row in the roster table.")
