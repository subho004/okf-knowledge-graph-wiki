"""Data access for ``graph_edges`` rows (a SQL mirror of graph.json)."""

from __future__ import annotations

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import GraphEdge


class GraphEdgeRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def replace_for_project(
        self, project_id: str, edges: list[tuple[str, str, str]]
    ) -> None:
        """Delete existing edges for a project and insert the new set."""

        await self._session.execute(
            delete(GraphEdge).where(GraphEdge.project_id == project_id)
        )
        self._session.add_all(
            GraphEdge(
                project_id=project_id,
                source_slug=source,
                target_slug=target,
                relationship=relationship,
            )
            for source, target, relationship in edges
        )
        await self._session.flush()


__all__ = ["GraphEdgeRepository"]
