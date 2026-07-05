"""SSE event source for ingestion-job progress.

Polls the ``ingest_jobs`` row on a short interval (the POC has no message
broker) and yields ``progress`` events until the job reaches a terminal
state, then a final ``complete`` or ``error`` event.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import datetime, timezone

from app.core.logging import get_logger
from app.db.base import AsyncSessionLocal
from app.db.models import IngestJob
from app.repositories.job_repository import JobRepository

logger = get_logger(__name__)

_TOTAL_STAGES = 7
_POLL_SECONDS = 1.0
_MAX_POLLS = 900  # ~15 min safety cap


def _eta_seconds(job: IngestJob) -> int | None:
    if not job.started_at or job.stage <= 0:
        return None
    try:
        started = datetime.fromisoformat(job.started_at)
    except ValueError:
        return None
    elapsed = (datetime.now(timezone.utc) - started).total_seconds()
    per_stage = elapsed / job.stage
    remaining = max(_TOTAL_STAGES - job.stage, 0)
    return int(per_stage * remaining)


def _sse(event: str, data: dict[str, object]) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _progress_event(job: IngestJob) -> str:
    return _sse(
        "progress",
        {
            "stage": job.stage,
            "stage_name": job.stage_name,
            "stage_progress": job.progress,
            "current_item": job.current_item,
            "items_done": job.items_done,
            "items_total": job.items_total,
            "eta_seconds": _eta_seconds(job),
        },
    )


async def stream_job_events(job_id: str) -> AsyncIterator[str]:
    """Yield SSE frames tracking a job until it completes or errors."""

    for _ in range(_MAX_POLLS):
        async with AsyncSessionLocal() as session:
            job = await JobRepository(session).get(job_id)

        if job is None:
            yield _sse("error", {"message": f"Job '{job_id}' not found"})
            return

        yield _progress_event(job)

        if job.status == "complete":
            yield _sse("complete", {"project_id": job.project_id})
            return
        if job.status == "error":
            yield _sse("error", {"message": job.error_msg or "Pipeline failed"})
            return

        await asyncio.sleep(_POLL_SECONDS)

    yield _sse("error", {"message": "Job stream timed out"})


__all__ = ["stream_job_events"]
