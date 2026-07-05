"""Data access for ``okf_pages`` rows."""

from __future__ import annotations

import json

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import OKFPage
from app.pipeline.types import GeneratedPage


class OKFPageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def replace_for_project(
        self, project_id: str, pages: list[GeneratedPage]
    ) -> None:
        """Delete existing pages for a project and insert the new set."""

        await self._session.execute(
            delete(OKFPage).where(OKFPage.project_id == project_id)
        )
        self._session.add_all(
            OKFPage(
                project_id=project_id,
                slug=page.slug,
                type=page.type,
                title=page.title,
                description=page.description,
                content_md=page.content_md,
                frontmatter=json.dumps(page.frontmatter),
                tags=json.dumps(page.tags),
                freshness_score=page.freshness_score,
                file_path=page.file_path,
            )
            for page in pages
        )
        await self._session.flush()

    async def list_for_project(
        self, project_id: str, limit: int, offset: int, page_type: str | None = None
    ) -> list[OKFPage]:
        query = select(OKFPage).where(OKFPage.project_id == project_id)
        if page_type:
            query = query.where(OKFPage.type == page_type)
        query = query.order_by(OKFPage.slug).limit(limit).offset(offset)
        result = await self._session.execute(query)
        return list(result.scalars().all())

    async def count_for_project(
        self, project_id: str, page_type: str | None = None
    ) -> int:
        query = select(func.count()).select_from(OKFPage).where(
            OKFPage.project_id == project_id
        )
        if page_type:
            query = query.where(OKFPage.type == page_type)
        result = await self._session.execute(query)
        return int(result.scalar_one())

    async def get_by_slug(self, project_id: str, slug: str) -> OKFPage | None:
        result = await self._session.execute(
            select(OKFPage).where(
                OKFPage.project_id == project_id, OKFPage.slug == slug
            )
        )
        return result.scalar_one_or_none()

    async def get_all_content(self, project_id: str) -> list[OKFPage]:
        result = await self._session.execute(
            select(OKFPage).where(OKFPage.project_id == project_id)
        )
        return list(result.scalars().all())


__all__ = ["OKFPageRepository"]
