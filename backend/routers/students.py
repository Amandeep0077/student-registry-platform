"""RESTful CRUD, search, filter, sort, pagination, and CSV endpoints for students."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Path, Query, UploadFile, status
from fastapi.responses import Response

from backend.dependencies import get_student_service
from backend.schemas import (
    BulkImportResponse,
    Grade,
    MessageResponse,
    NextIdResponse,
    PaginatedStudentsResponse,
    SortField,
    SortOrder,
    StudentActionResponse,
    StudentCreate,
    StudentResponse,
    StudentUpdate,
)
from backend.services import StudentService

router = APIRouter(prefix="/students", tags=["Students"])


@router.get(
    "",
    response_model=PaginatedStudentsResponse,
    summary="List students with filtering, sorting, and pagination",
)
def list_students(
    search: str | None = Query(
        None,
        max_length=100,
        description="Case-insensitive match on ID, name, email, or course.",
    ),
    course: str | None = Query(None, max_length=50, description="Exact course match."),
    grade: Grade | None = Query(None, description="Filter by computed letter grade."),
    min_marks: int | None = Query(None, ge=0, le=100, description="Minimum marks inclusive."),
    max_marks: int | None = Query(None, ge=0, le=100, description="Maximum marks inclusive."),
    sort_by: SortField = Query("id", description="Field to sort results by."),
    order: SortOrder = Query("asc", description="Sort direction."),
    page: int = Query(1, ge=1, description="1-based page number."),
    limit: int = Query(10, ge=1, le=200, description="Records per page (1–200)."),
    service: StudentService = Depends(get_student_service),
) -> PaginatedStudentsResponse:
    return service.list_paginated(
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


@router.get(
    "/courses",
    response_model=list[str],
    summary="List distinct enrolled courses",
)
def list_courses(
    service: StudentService = Depends(get_student_service),
) -> list[str]:
    return service.get_courses()


@router.get(
    "/next-id",
    response_model=NextIdResponse,
    summary="Suggest the next sequential student ID",
)
def get_next_id(
    service: StudentService = Depends(get_student_service),
) -> NextIdResponse:
    return NextIdResponse(next_id=service.get_next_id())


@router.get(
    "/export/csv",
    summary="Export matching students as CSV",
    responses={200: {"content": {"text/csv": {}}}},
)
def export_students_csv(
    search: str | None = Query(None, max_length=100),
    course: str | None = Query(None, max_length=50),
    grade: Grade | None = Query(None),
    min_marks: int | None = Query(None, ge=0, le=100),
    max_marks: int | None = Query(None, ge=0, le=100),
    sort_by: SortField = Query("id"),
    order: SortOrder = Query("asc"),
    service: StudentService = Depends(get_student_service),
) -> Response:
    csv_payload = service.export_csv(
        search=search,
        course=course,
        grade=grade,
        min_marks=min_marks,
        max_marks=max_marks,
        sort_by=sort_by,
        order=order,
    )
    return Response(
        content=csv_payload,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="students.csv"'},
    )


@router.post(
    "/import/csv",
    response_model=BulkImportResponse,
    summary="Validate or import students in bulk from a CSV file",
)
async def import_students_csv(
    file: UploadFile = File(..., description="UTF-8 CSV with columns: id,name,age,course,marks,email"),
    dry_run: bool = Query(
        False,
        description="When true, validate and preview records without writing to SQLite.",
    ),
    service: StudentService = Depends(get_student_service),
) -> BulkImportResponse:
    content = await file.read()
    return service.import_csv(content, dry_run=dry_run)


@router.get(
    "/{student_id}",
    response_model=StudentResponse,
    summary="Fetch a single student by ID",
)
def get_student(
    student_id: str = Path(..., min_length=2, max_length=20, examples=["S001"]),
    service: StudentService = Depends(get_student_service),
) -> StudentResponse:
    return service.get_student(student_id)


@router.post(
    "",
    response_model=StudentActionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new student",
)
def create_student(
    payload: StudentCreate,
    service: StudentService = Depends(get_student_service),
) -> StudentActionResponse:
    student = service.create_student(payload)
    return StudentActionResponse(
        message=f"Student '{student.id}' created successfully.",
        student=student,
    )


@router.put(
    "/{student_id}",
    response_model=StudentActionResponse,
    summary="Update a student's fields",
)
@router.patch(
    "/{student_id}",
    response_model=StudentActionResponse,
    summary="Partially update a student's fields",
)
def update_student(
    payload: StudentUpdate,
    student_id: str = Path(..., min_length=2, max_length=20, examples=["S001"]),
    service: StudentService = Depends(get_student_service),
) -> StudentActionResponse:
    student = service.update_student(student_id, payload)
    return StudentActionResponse(
        message=f"Student '{student.id}' updated successfully.",
        student=student,
    )


@router.delete(
    "/{student_id}",
    response_model=MessageResponse,
    summary="Delete a student by ID",
)
def delete_student(
    student_id: str = Path(..., min_length=2, max_length=20, examples=["S001"]),
    service: StudentService = Depends(get_student_service),
) -> MessageResponse:
    service.delete_student(student_id)
    return MessageResponse(message=f"Student '{student_id.upper()}' deleted successfully.")
