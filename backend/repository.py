"""Parameterized SQLite repository layer for student records."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any

from backend.database import db_session, utc_now_iso
from backend.schemas import (
    GRADES,
    PASS_MARKS,
    SortField,
    SortOrder,
    StudentCreate,
    StudentResponse,
    StudentUpdate,
    compute_grade,
)

# Whitelist mapping prevents SQL injection in dynamic ORDER BY clauses.
SORT_COLUMN_MAP: dict[SortField, str] = {
    "id": "id",
    "name": "name COLLATE NOCASE",
    "age": "age",
    "course": "course COLLATE NOCASE",
    "marks": "marks",
    "created_at": "created_at",
    "updated_at": "updated_at",
}

GRADE_RANGE_MAP: dict[str, tuple[int, int]] = {
    "A+": (90, 100),
    "A": (80, 89),
    "B": (70, 79),
    "C": (60, 69),
    "F": (0, 59),
}


def _row_to_student(row: sqlite3.Row) -> StudentResponse:
    return StudentResponse(
        id=row["id"],
        name=row["name"],
        age=row["age"],
        course=row["course"],
        marks=row["marks"],
        email=row["email"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _build_filters(
    *,
    search: str | None = None,
    course: str | None = None,
    grade: str | None = None,
    min_marks: int | None = None,
    max_marks: int | None = None,
) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    if search and search.strip():
        like_term = f"%{search.strip()}%"
        clauses.append(
            "(id LIKE ? COLLATE NOCASE OR name LIKE ? COLLATE NOCASE "
            "OR email LIKE ? COLLATE NOCASE OR course LIKE ? COLLATE NOCASE)"
        )
        params.extend([like_term, like_term, like_term, like_term])

    if course and course.strip():
        clauses.append("LOWER(course) = LOWER(?)")
        params.append(course.strip())

    if grade and grade.strip().upper() in GRADE_RANGE_MAP:
        lo, hi = GRADE_RANGE_MAP[grade.strip().upper()]
        clauses.append("marks BETWEEN ? AND ?")
        params.extend([lo, hi])

    if min_marks is not None:
        clauses.append("marks >= ?")
        params.append(min_marks)

    if max_marks is not None:
        clauses.append("marks <= ?")
        params.append(max_marks)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params


class StudentRepository:
    """Data-access layer encapsulating all SQL queries for students."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def list_students(
        self,
        *,
        search: str | None = None,
        course: str | None = None,
        grade: str | None = None,
        min_marks: int | None = None,
        max_marks: int | None = None,
        sort_by: SortField = "id",
        order: SortOrder = "asc",
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[StudentResponse], int]:
        where_sql, params = _build_filters(
            search=search,
            course=course,
            grade=grade,
            min_marks=min_marks,
            max_marks=max_marks,
        )
        order_col = SORT_COLUMN_MAP.get(sort_by, "id")
        direction = "DESC" if order == "desc" else "ASC"
        offset = (page - 1) * limit

        with db_session(self.db_path) as conn:
            total = int(
                conn.execute(
                    f"SELECT COUNT(*) FROM students {where_sql}",
                    params,
                ).fetchone()[0]
            )
            rows = conn.execute(
                f"""
                SELECT id, name, age, course, marks, email, created_at, updated_at
                FROM students
                {where_sql}
                ORDER BY {order_col} {direction}, id ASC
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()
            return [_row_to_student(row) for row in rows], total

    def list_all(
        self,
        *,
        search: str | None = None,
        course: str | None = None,
        grade: str | None = None,
        min_marks: int | None = None,
        max_marks: int | None = None,
        sort_by: SortField = "id",
        order: SortOrder = "asc",
    ) -> list[StudentResponse]:
        where_sql, params = _build_filters(
            search=search,
            course=course,
            grade=grade,
            min_marks=min_marks,
            max_marks=max_marks,
        )
        order_col = SORT_COLUMN_MAP.get(sort_by, "id")
        direction = "DESC" if order == "desc" else "ASC"

        with db_session(self.db_path) as conn:
            rows = conn.execute(
                f"""
                SELECT id, name, age, course, marks, email, created_at, updated_at
                FROM students
                {where_sql}
                ORDER BY {order_col} {direction}, id ASC
                """,
                params,
            ).fetchall()
            return [_row_to_student(row) for row in rows]

    def get_by_id(self, student_id: str) -> StudentResponse | None:
        with db_session(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT id, name, age, course, marks, email, created_at, updated_at
                FROM students
                WHERE UPPER(id) = UPPER(?)
                """,
                (student_id.strip(),),
            ).fetchone()
            return _row_to_student(row) if row else None

    def get_by_email(self, email: str) -> StudentResponse | None:
        with db_session(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT id, name, age, course, marks, email, created_at, updated_at
                FROM students
                WHERE LOWER(email) = LOWER(?)
                """,
                (email.strip(),),
            ).fetchone()
            return _row_to_student(row) if row else None

    def create(self, payload: StudentCreate) -> StudentResponse:
        now = utc_now_iso()
        with db_session(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO students
                    (id, name, age, course, marks, email, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.id,
                    payload.name,
                    payload.age,
                    payload.course,
                    payload.marks,
                    payload.email,
                    now,
                    now,
                ),
            )
            row = conn.execute(
                """
                SELECT id, name, age, course, marks, email, created_at, updated_at
                FROM students WHERE id = ?
                """,
                (payload.id,),
            ).fetchone()
            return _row_to_student(row)

    def update(self, student_id: str, payload: StudentUpdate) -> StudentResponse | None:
        updates = payload.model_dump(exclude_unset=True)
        with db_session(self.db_path) as conn:
            existing = conn.execute(
                "SELECT id FROM students WHERE UPPER(id) = UPPER(?)",
                (student_id.strip(),),
            ).fetchone()
            if not existing:
                return None

            canonical_id = existing["id"]
            if updates:
                set_clauses = [f"{col} = ?" for col in updates]
                set_clauses.append("updated_at = ?")
                values = [*updates.values(), utc_now_iso(), canonical_id]
                conn.execute(
                    f"UPDATE students SET {', '.join(set_clauses)} WHERE id = ?",
                    values,
                )

            row = conn.execute(
                """
                SELECT id, name, age, course, marks, email, created_at, updated_at
                FROM students WHERE id = ?
                """,
                (canonical_id,),
            ).fetchone()
            return _row_to_student(row)

    def delete(self, student_id: str) -> bool:
        with db_session(self.db_path) as conn:
            cursor = conn.execute(
                "DELETE FROM students WHERE UPPER(id) = UPPER(?)",
                (student_id.strip(),),
            )
            return cursor.rowcount > 0

    def list_courses(self) -> list[str]:
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                "SELECT DISTINCT course FROM students ORDER BY course COLLATE NOCASE ASC"
            ).fetchall()
            return [row["course"] for row in rows]

    def suggest_next_id(self) -> str:
        with db_session(self.db_path) as conn:
            rows = conn.execute("SELECT id FROM students").fetchall()
        nums = [int(m.group(1)) for r in rows if (m := re.fullmatch(r"S(\d+)", r["id"]))]
        next_num = (max(nums) + 1) if nums else 1
        return f"S{next_num:03d}"

    def compute_analytics_raw(self) -> dict[str, Any]:
        """Fetch raw rows once and compute exact cohort stats consistently."""
        students = self.list_all(sort_by="marks", order="desc")
        if not students:
            return {
                "total_students": 0,
                "total_courses": 0,
                "avg_marks": 0.0,
                "median_marks": 0.0,
                "avg_age": 0.0,
                "pass_count": 0,
                "pass_rate": 0.0,
                "top_scorer": None,
                "courses": [],
                "grade_distribution": [
                    {"grade": g, "count": 0, "percentage": 0.0} for g in GRADES
                ],
            }

        total = len(students)
        marks_sorted = sorted(s.marks for s in students)
        mid = total // 2
        median_marks = (
            float(marks_sorted[mid])
            if total % 2 == 1
            else (marks_sorted[mid - 1] + marks_sorted[mid]) / 2.0
        )
        pass_count = sum(1 for s in students if s.marks >= PASS_MARKS)

        by_course: dict[str, list[StudentResponse]] = {}
        grade_counts: dict[str, int] = {g: 0 for g in GRADES}
        for student in students:
            by_course.setdefault(student.course, []).append(student)
            grade_counts[compute_grade(student.marks)] += 1

        courses_stats = []
        for course_name, group in sorted(by_course.items(), key=lambda kv: kv[0].lower()):
            group_marks = [s.marks for s in group]
            group_passed = sum(1 for m in group_marks if m >= PASS_MARKS)
            courses_stats.append(
                {
                    "course": course_name,
                    "student_count": len(group),
                    "avg_marks": round(sum(group_marks) / len(group), 1),
                    "min_marks": min(group_marks),
                    "max_marks": max(group_marks),
                    "pass_rate": round((group_passed / len(group)) * 100, 1),
                }
            )
        courses_stats.sort(key=lambda c: (-c["avg_marks"], c["course"].lower()))

        grade_dist = [
            {
                "grade": g,
                "count": grade_counts[g],
                "percentage": round((grade_counts[g] / total) * 100, 1),
            }
            for g in GRADES
        ]

        return {
            "total_students": total,
            "total_courses": len(by_course),
            "avg_marks": round(sum(marks_sorted) / total, 1),
            "median_marks": round(median_marks, 1),
            "avg_age": round(sum(s.age for s in students) / total, 1),
            "pass_count": pass_count,
            "pass_rate": round((pass_count / total) * 100, 1),
            "top_scorer": students[0],
            "courses": courses_stats,
            "grade_distribution": grade_dist,
        }
