"""Domain service layer with conflict checks and CSV import/export."""

from __future__ import annotations

import csv
import io
import math
import sqlite3

from fastapi import HTTPException, status
from pydantic import ValidationError

from backend.repository import StudentRepository
from backend.schemas import (
    AnalyticsSummaryResponse,
    BulkImportError,
    BulkImportResponse,
    PaginatedStudentsResponse,
    SortField,
    SortOrder,
    StudentCreate,
    StudentResponse,
    StudentUpdate,
)

CSV_COLUMNS = ("id", "name", "age", "course", "marks", "email")


class StudentService:
    """Application services orchestrating validation, rules, and persistence."""

    def __init__(self, repo: StudentRepository) -> None:
        self.repo = repo

    def list_paginated(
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
    ) -> PaginatedStudentsResponse:
        if min_marks is not None and max_marks is not None and min_marks > max_marks:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="min_marks cannot be greater than max_marks.",
            )

        items, total = self.repo.list_students(
            search=search,
            course=course,
            grade=grade,
            min_marks=min_marks,
            max_marks=max_marks,
            sort_by=sort_by,
            order=order,
            page=page,
            limit=limit,
        )
        total_pages = max(1, math.ceil(total / limit))
        return PaginatedStudentsResponse(
            items=items,
            page=page,
            limit=limit,
            total=total,
            total_pages=total_pages,
            has_next=page < total_pages,
            has_prev=page > 1,
        )

    def get_student(self, student_id: str) -> StudentResponse:
        student = self.repo.get_by_id(student_id)
        if not student:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Student '{student_id}' not found.",
            )
        return student

    def create_student(self, payload: StudentCreate) -> StudentResponse:
        if self.repo.get_by_id(payload.id):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Student with ID '{payload.id}' already exists.",
            )
        if self.repo.get_by_email(payload.email):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Email '{payload.email}' is already registered.",
            )
        try:
            return self.repo.create(payload)
        except sqlite3.IntegrityError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Student ID or email already exists.",
            ) from exc

    def update_student(self, student_id: str, payload: StudentUpdate) -> StudentResponse:
        existing = self.repo.get_by_id(student_id)
        if not existing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Student '{student_id}' not found.",
            )

        updates = payload.model_dump(exclude_unset=True)
        if "email" in updates and updates["email"] is not None:
            owner = self.repo.get_by_email(updates["email"])
            if owner and owner.id != existing.id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Email '{updates['email']}' is already registered to {owner.id}.",
                )

        try:
            updated = self.repo.update(existing.id, payload)
        except sqlite3.IntegrityError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Update conflicts with an existing student email.",
            ) from exc

        if not updated:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Student '{student_id}' not found.",
            )
        return updated

    def delete_student(self, student_id: str) -> None:
        if not self.repo.delete(student_id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Student '{student_id}' not found.",
            )

    def get_courses(self) -> list[str]:
        return self.repo.list_courses()

    def get_next_id(self) -> str:
        return self.repo.suggest_next_id()

    def get_analytics(self) -> AnalyticsSummaryResponse:
        raw = self.repo.compute_analytics_raw()
        return AnalyticsSummaryResponse(**raw)

    def export_csv(
        self,
        *,
        search: str | None = None,
        course: str | None = None,
        grade: str | None = None,
        min_marks: int | None = None,
        max_marks: int | None = None,
        sort_by: SortField = "id",
        order: SortOrder = "asc",
    ) -> str:
        students = self.repo.list_all(
            search=search,
            course=course,
            grade=grade,
            min_marks=min_marks,
            max_marks=max_marks,
            sort_by=sort_by,
            order=order,
        )
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["id", "name", "age", "course", "marks", "grade", "passed", "email", "created_at", "updated_at"])
        for s in students:
            writer.writerow(
                [s.id, s.name, s.age, s.course, s.marks, s.grade, s.passed, s.email, s.created_at, s.updated_at]
            )
        return buffer.getvalue()

    def import_csv(self, content: bytes, *, dry_run: bool = False) -> BulkImportResponse:
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="CSV file must be UTF-8 encoded.",
            ) from exc

        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="CSV file is empty or missing a header row.",
            )

        normalized_headers = {h.strip().lower() for h in reader.fieldnames if h}
        missing = [col for col in CSV_COLUMNS if col not in normalized_headers]
        if missing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"CSV is missing required columns: {', '.join(missing)}.",
            )

        existing_ids = {s.id.upper() for s in self.repo.list_all()}
        existing_emails = {s.email.lower() for s in self.repo.list_all()}
        seen_ids: set[str] = set()
        seen_emails: set[str] = set()

        valid_records: list[StudentCreate] = []
        errors: list[BulkImportError] = []
        total_rows = 0

        for idx, raw_row in enumerate(reader, start=2):
            row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw_row.items()}
            if not any(row.values()):
                continue
            total_rows += 1
            raw_id = row.get("id", "") or None

            try:
                record = StudentCreate(
                    id=row.get("id", ""),
                    name=row.get("name", ""),
                    age=int(row.get("age", "")),
                    course=row.get("course", ""),
                    marks=int(row.get("marks", "")),
                    email=row.get("email", ""),
                )
            except (ValidationError, ValueError) as exc:
                if isinstance(exc, ValidationError):
                    msg = "; ".join(
                        f"{e['loc'][-1]}: {e['msg'].removeprefix('Value error, ')}"
                        for e in exc.errors()
                    )
                else:
                    msg = "age and marks must be valid integers."
                errors.append(BulkImportError(row_number=idx, student_id=raw_id, reason=msg))
                continue

            if record.id in existing_ids or record.id in seen_ids:
                errors.append(
                    BulkImportError(
                        row_number=idx,
                        student_id=record.id,
                        reason=f"Duplicate student ID '{record.id}'.",
                    )
                )
                continue

            if record.email in existing_emails or record.email in seen_emails:
                errors.append(
                    BulkImportError(
                        row_number=idx,
                        student_id=record.id,
                        reason=f"Duplicate email '{record.email}'.",
                    )
                )
                continue

            seen_ids.add(record.id)
            seen_emails.add(record.email)
            valid_records.append(record)

        imported_count = 0
        if not dry_run:
            for record in valid_records:
                try:
                    self.repo.create(record)
                    imported_count += 1
                except sqlite3.IntegrityError:
                    errors.append(
                        BulkImportError(
                            row_number=0,
                            student_id=record.id,
                            reason="Conflict while inserting record into database.",
                        )
                    )

        return BulkImportResponse(
            dry_run=dry_run,
            total_rows=total_rows,
            valid_rows=len(valid_records),
            imported_count=imported_count,
            skipped_count=len(errors),
            errors=errors,
            preview=valid_records[:25],
        )
