"""Data access for ``projects`` rows. All ORM queries for projects live here."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Project


class ProjectRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, name: str, description: str) -> Project:
        project = Project(name=name, description=description, status="pending")
        self._session.add(project)
        await self._session.flush()
        return project

    async def get(self, project_id: str) -> Project | None:
        return await self._session.get(Project, project_id)

    async def list(self, limit: int, offset: int) -> list[Project]:
        result = await self._session.execute(
            select(Project)
            .order_by(Project.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    async def count(self) -> int:
        result = await self._session.execute(select(func.count()).select_from(Project))
        return int(result.scalar_one())

    async def set_status(
        self, project_id: str, status: str, health_score: float | None = None
    ) -> None:
        project = await self._session.get(Project, project_id)
        if project is None:
            return
        project.status = status
        if health_score is not None:
            project.health_score = health_score


__all__ = ["ProjectRepository"]
