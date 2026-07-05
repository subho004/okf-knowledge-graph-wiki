"""Embedding storage + vector KNN over the sqlite-vec ``page_vectors`` table.

Wraps the raw ``vec0`` SQL so the rest of the app deals in page ids and
float vectors, not extension syntax. Vectors are project-scoped via a
metadata column so KNN can filter before ranking.
"""

from __future__ import annotations

import sqlite_vec
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger

logger = get_logger(__name__)

_INSERT = text(
    "INSERT INTO page_vectors(page_id, project_id, embedding) "
    "VALUES (:page_id, :project_id, :embedding)"
)
_DELETE = text("DELETE FROM page_vectors WHERE project_id = :project_id")
_KNN = text(
    "SELECT page_id, distance FROM page_vectors "
    "WHERE project_id = :project_id AND embedding MATCH :embedding AND k = :k "
    "ORDER BY distance"
)


async def delete_for_project(session: AsyncSession, project_id: str) -> None:
    await session.execute(_DELETE, {"project_id": project_id})


async def store_embeddings(
    session: AsyncSession,
    project_id: str,
    items: list[tuple[str, list[float]]],
) -> None:
    """Replace all vectors for a project with the given (page_id, vector) set."""

    await delete_for_project(session, project_id)
    for page_id, vector in items:
        await session.execute(
            _INSERT,
            {
                "page_id": page_id,
                "project_id": project_id,
                "embedding": sqlite_vec.serialize_float32(vector),
            },
        )
    logger.info("Stored %d embeddings for project %s", len(items), project_id)


async def knn(
    session: AsyncSession,
    project_id: str,
    query_vector: list[float],
    k: int,
) -> list[tuple[str, float]]:
    """Return the ``k`` nearest (page_id, distance) pairs within a project."""

    result = await session.execute(
        _KNN,
        {
            "project_id": project_id,
            "embedding": sqlite_vec.serialize_float32(query_vector),
            "k": k,
        },
    )
    return [(row[0], float(row[1])) for row in result.fetchall()]


__all__ = ["delete_for_project", "store_embeddings", "knn"]
