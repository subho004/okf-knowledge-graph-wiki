"""Ingestion-job routes: poll status of a pipeline run."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse, StreamingResponse

from app.api.v1.deps import get_job_repository
from app.core.exceptions import NotFoundError
from app.repositories.job_repository import JobRepository
from app.schemas.job import JobResponse
from app.services.job_stream import stream_job_events
from utils.response import success_response

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/{job_id}/status")
async def get_job_status(
    job_id: str,
    repo: JobRepository = Depends(get_job_repository),
) -> JSONResponse:
    """Return the current status/progress of an ingestion job."""

    job = await repo.get(job_id)
    if job is None:
        raise NotFoundError(f"Job '{job_id}' not found")
    data = JobResponse.model_validate(job).model_dump()
    return success_response(message="Job status retrieved", data=data)


@router.get("/{job_id}/stream")
async def stream_job(job_id: str) -> StreamingResponse:
    """Stream job progress as SSE until it completes or errors."""

    return StreamingResponse(
        stream_job_events(job_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


__all__ = ["router"]
