"""Data access for ``ingest_jobs`` rows."""

from __future__ import annotations

from app.db.models import IngestJob
from sqlalchemy.ext.asyncio import AsyncSession


class JobRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, project_id: str) -> IngestJob:
        job = IngestJob(project_id=project_id, status="pending")
        self._session.add(job)
        await self._session.flush()
        return job

    async def get(self, job_id: str) -> IngestJob | None:
        return await self._session.get(IngestJob, job_id)

    async def mark(
        self,
        job_id: str,
        status: str,
        started_at: str | None = None,
        completed_at: str | None = None,
        error_msg: str | None = None,
    ) -> None:
        job = await self._session.get(IngestJob, job_id)
        if job is None:
            return
        job.status = status
        if started_at is not None:
            job.started_at = started_at
        if completed_at is not None:
            job.completed_at = completed_at
        if error_msg is not None:
            job.error_msg = error_msg

    async def update_progress(
        self,
        job_id: str,
        stage: int,
        stage_name: str,
        progress: float,
        current_item: str = "",
        items_done: int = 0,
        items_total: int = 0,
    ) -> None:
        job = await self._session.get(IngestJob, job_id)
        if job is None:
            return
        job.stage = stage
        job.stage_name = stage_name
        job.progress = progress
        job.current_item = current_item
        job.items_done = items_done
        job.items_total = items_total


__all__ = ["JobRepository"]
