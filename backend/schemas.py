"""Pydantic v2 request and response schemas for Student Registry."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field, field_validator

Grade = Literal["A+", "A", "B", "C", "F"]
SortField = Literal["id", "name", "age", "course", "marks", "created_at", "updated_at"]
SortOrder = Literal["asc", "desc"]

GRADES: tuple[Grade, ...] = ("A+", "A", "B", "C", "F")
PASS_MARKS = 60
STUDENT_ID_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9_-]{1,19}$")


def compute_grade(marks: int) -> Grade:
    """Map numeric marks (0–100) to a letter grade."""
    if marks >= 90:
        return "A+"
    if marks >= 80:
        return "A"
    if marks >= 70:
        return "B"
    if marks >= 60:
        return "C"
    return "F"


class StudentBase(BaseModel):
    """Shared validated fields for student records."""

    name: str = Field(..., min_length=2, max_length=50, examples=["Diya Patel"])
    age: int = Field(..., ge=1, le=100, examples=[21])
    course: str = Field(..., min_length=1, max_length=50, examples=["Gen AI"])
    marks: int = Field(..., ge=0, le=100, examples=[92])
    email: EmailStr = Field(..., examples=["diya.patel@example.com"])

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned or not cleaned.replace(" ", "").isalpha():
            raise ValueError("Name must contain only letters and spaces.")
        if not (2 <= len(cleaned) <= 50):
            raise ValueError("Name must be between 2 and 50 characters.")
        return cleaned.title()

    @field_validator("course")
    @classmethod
    def validate_course(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Course cannot be blank.")
        return cleaned

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class StudentCreate(StudentBase):
    """Payload to create a new student record."""

    id: str = Field(
        ...,
        min_length=2,
        max_length=20,
        description="Unique student identifier (e.g. S013).",
        examples=["S013"],
    )

    @field_validator("id")
    @classmethod
    def validate_student_id(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not STUDENT_ID_PATTERN.match(cleaned):
            raise ValueError(
                "ID must be 2–20 chars using letters, digits, '-' or '_'."
            )
        return cleaned


class StudentUpdate(BaseModel):
    """Partial update payload — only supplied fields are modified."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(None, min_length=2, max_length=50)
    age: int | None = Field(None, ge=1, le=100)
    course: str | None = Field(None, min_length=1, max_length=50)
    marks: int | None = Field(None, ge=0, le=100)
    email: EmailStr | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split())
        if not cleaned or not cleaned.replace(" ", "").isalpha():
            raise ValueError("Name must contain only letters and spaces.")
        if not (2 <= len(cleaned) <= 50):
            raise ValueError("Name must be between 2 and 50 characters.")
        return cleaned.title()

    @field_validator("course")
    @classmethod
    def validate_course(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Course cannot be blank.")
        return cleaned

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr | None) -> str | None:
        if value is None:
            return None
        return str(value).strip().lower()


class StudentResponse(StudentBase):
    """Full student representation returned by API endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    created_at: str
    updated_at: str

    @computed_field
    @property
    def grade(self) -> Grade:
        return compute_grade(self.marks)

    @computed_field
    @property
    def passed(self) -> bool:
        return self.marks >= PASS_MARKS


class PaginatedStudentsResponse(BaseModel):
    """Paginated student listing response with metadata."""

    items: list[StudentResponse]
    page: int
    limit: int
    total: int
    total_pages: int
    has_next: bool
    has_prev: bool


class StudentActionResponse(BaseModel):
    """Envelope returned on create and update operations."""

    message: str
    student: StudentResponse


class MessageResponse(BaseModel):
    """Simple confirmation message response."""

    message: str


class NextIdResponse(BaseModel):
    """Suggested next sequential student ID."""

    next_id: str


class HealthResponse(BaseModel):
    """Service and database readiness payload."""

    status: Literal["ok", "degraded"]
    service: str
    version: str
    environment: str
    database: str
    student_count: int
    uptime_seconds: float


class CourseStats(BaseModel):
    """Aggregated performance stats per course."""

    course: str
    student_count: int
    avg_marks: float
    min_marks: int
    max_marks: int
    pass_rate: float


class GradeBucket(BaseModel):
    """Count of students in a grade band."""

    grade: Grade
    count: int
    percentage: float


class AnalyticsSummaryResponse(BaseModel):
    """Cohort-wide metrics and breakdowns powering the dashboard."""

    total_students: int
    total_courses: int
    avg_marks: float
    median_marks: float
    avg_age: float
    pass_count: int
    pass_rate: float
    top_scorer: StudentResponse | None
    courses: list[CourseStats]
    grade_distribution: list[GradeBucket]


class BulkImportError(BaseModel):
    """Single row-level validation or conflict error from CSV import."""

    row_number: int
    student_id: str | None = None
    reason: str


class BulkImportResponse(BaseModel):
    """Result summary for bulk CSV ingestion."""

    dry_run: bool
    total_rows: int
    valid_rows: int
    imported_count: int
    skipped_count: int
    errors: list[BulkImportError]
    preview: list[StudentCreate] = Field(default_factory=list)
