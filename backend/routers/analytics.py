"""Analytics endpoints for cohort KPIs and breakdowns."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.dependencies import get_student_service
from backend.schemas import AnalyticsSummaryResponse
from backend.services import StudentService

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get(
    "/summary",
    response_model=AnalyticsSummaryResponse,
    summary="Get cohort KPIs, course performance, and grade distribution",
)
def analytics_summary(
    service: StudentService = Depends(get_student_service),
) -> AnalyticsSummaryResponse:
    """Compute summary metrics across all enrolled students."""
    return service.get_analytics()
