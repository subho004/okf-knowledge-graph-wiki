"""AI insight routes: impact analysis, onboarding, documentation health."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.api.v1.deps import get_health_service, get_insights_service
from app.services.health_service import HealthService
from app.services.insights_service import InsightsService
from utils.response import success_response

router = APIRouter(prefix="/projects", tags=["insights"])


@router.post("/{project_id}/impact/{slug:path}")
async def impact_analysis(
    project_id: str,
    slug: str,
    service: InsightsService = Depends(get_insights_service),
) -> JSONResponse:
    """Analyze what breaks if the given page's component changes."""

    report = await service.impact(project_id, slug)
    return success_response(message="Impact analysis complete", data=report.model_dump())


@router.post("/{project_id}/onboarding")
async def onboarding(
    project_id: str,
    service: InsightsService = Depends(get_insights_service),
) -> JSONResponse:
    """Generate a foundational-first onboarding learning path."""

    plan = await service.onboarding(project_id)
    return success_response(message="Onboarding path generated", data=plan.model_dump())


@router.get("/{project_id}/health")
async def health_report(
    project_id: str,
    service: HealthService = Depends(get_health_service),
) -> JSONResponse:
    """Return the documentation health report for a project."""

    report = await service.report(project_id)
    return success_response(message="Health report generated", data=report.model_dump())


__all__ = ["router"]
