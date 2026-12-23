"""FastAPI dependency providers."""

from __future__ import annotations

from fastapi import Depends, Request

from backend.repository import StudentRepository
from backend.services import StudentService


def get_repository(request: Request) -> StudentRepository:
    """Return a repository bound to the app's configured SQLite database."""
    return StudentRepository(request.app.state.settings.database_path)


def get_student_service(
    repo: StudentRepository = Depends(get_repository),
) -> StudentService:
    """Build a StudentService using the injected repository."""
    return StudentService(repo)
