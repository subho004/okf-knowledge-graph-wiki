"""Data access for ``source_documents`` rows."""

from __future__ import annotations

import json

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import SourceDocument as SourceDocumentRow
from app.pipeline.types import SourceDocument


class SourceDocumentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def bulk_create(
        self, project_id: str, documents: list[SourceDocument]
    ) -> None:
        rows = [
            SourceDocumentRow(
                id=doc.id,
                project_id=project_id,
                source_type=doc.source_type,
                filename=doc.filename,
                file_path=doc.metadata.get("file_path", doc.filename),
                raw_markdown=doc.raw_content,
                doc_metadata=json.dumps(doc.metadata),
            )
            for doc in documents
        ]
        self._session.add_all(rows)
        await self._session.flush()

    async def count_for_project(self, project_id: str) -> int:
        result = await self._session.execute(
            select(func.count())
            .select_from(SourceDocumentRow)
            .where(SourceDocumentRow.project_id == project_id)
        )
        return int(result.scalar_one())


__all__ = ["SourceDocumentRepository"]
