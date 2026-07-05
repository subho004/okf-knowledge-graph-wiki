"""Ingestion use-case: create a project, persist uploads, start the pipeline.

Orchestrates repositories and the filesystem; contains no HTTP types and no
raw ORM queries (those live in repositories).
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi import BackgroundTasks, UploadFile

from app.core.config import settings
from app.core.exceptions import BadRequestError
from app.core.logging import get_logger
from app.pipeline.orchestrator import run_pipeline
from app.repositories.job_repository import JobRepository
from app.repositories.project_repository import ProjectRepository
from app.schemas.project import ProjectCreatedResponse
from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)


class IngestService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._projects = ProjectRepository(session)
        self._jobs = JobRepository(session)

    async def create_and_ingest(
        self,
        name: str,
        description: str,
        files: list[UploadFile],
        background: BackgroundTasks,
    ) -> ProjectCreatedResponse:
        if not files:
            raise BadRequestError("At least one file is required")

        project = await self._projects.create(name=name, description=description)
        job = await self._jobs.create(project_id=project.id)
        # Commit so the background task's own session can read these rows.
        await self._session.commit()

        saved_paths = await self._save_uploads(project.id, files)
        background.add_task(run_pipeline, project.id, job.id, saved_paths)

        logger.info(
            "Project %s created with %d uploads; ingestion scheduled",
            project.id,
            len(saved_paths),
        )
        return ProjectCreatedResponse(
            project_id=project.id, job_id=job.id, status=project.status
        )

    async def _save_uploads(
        self, project_id: str, files: list[UploadFile]
    ) -> list[Path]:
        dest_dir = settings.uploads_dir / project_id
        dest_dir.mkdir(parents=True, exist_ok=True)
        saved: list[Path] = []
        for upload in files:
            filename = Path(upload.filename or "upload").name
            target = dest_dir / filename
            content = await upload.read()
            await asyncio.to_thread(target.write_bytes, content)
            saved.append(target)
        return saved


__all__ = ["IngestService"]
