"""Database and filesystem initialisation for the POC.

Called once at application startup: creates the ``data/`` directory tree,
creates all ORM tables, and creates the ``sqlite-vec`` virtual table used
for embedding storage. All operations are idempotent (``IF NOT EXISTS``).
"""

from __future__ import annotations

from sqlalchemy import text

from app.core.config import settings
from app.core.logging import get_logger
from app.db import models  # noqa: F401  (register mappers on Base.metadata)
from app.db.base import Base, engine

logger = get_logger(__name__)

_VEC_TABLE_DDL = (
    f"CREATE VIRTUAL TABLE IF NOT EXISTS page_vectors USING vec0("
    f"page_id TEXT, project_id TEXT, embedding FLOAT[{settings.embed_dimensions}])"
)


def ensure_data_dirs() -> None:
    """Create the runtime data directory tree if missing."""

    for path in (settings.data_dir, settings.uploads_dir, settings.projects_dir):
        path.mkdir(parents=True, exist_ok=True)
    logger.info("Data directories ready under %s", settings.data_dir)


async def init_db() -> None:
    """Create data dirs, ORM tables, and the sqlite-vec virtual table."""

    ensure_data_dirs()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(text(_VEC_TABLE_DDL))
    logger.info("SQLite schema initialised (tables + page_vectors vec0)")


__all__ = ["init_db", "ensure_data_dirs"]
