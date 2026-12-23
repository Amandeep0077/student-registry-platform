"""Health and readiness endpoints."""

from __future__ import annotations

import time

from fastapi import APIRouter, Request

from backend.database import check_database_health
from backend.schemas import HealthResponse

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse, summary="Check API and database health")
def health_check(request: Request) -> HealthResponse:
    """Return service metadata, database connectivity status, and uptime."""
    settings = request.app.state.settings
    started_at: float = request.app.state.started_at
    try:
        ok, count = check_database_health(settings.database_path)
        db_status = "connected" if ok else "unavailable"
    except Exception:
        ok, count, db_status = False, 0, "error"

    return HealthResponse(
        status="ok" if ok else "degraded",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        database=db_status,
        student_count=count,
        uptime_seconds=round(time.monotonic() - started_at, 2),
    )
