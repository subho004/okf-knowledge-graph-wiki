"""Async SQLite engine, session factory, and ORM declarative base.

The POC uses a single on-disk SQLite file (`data/okf.db`) accessed
asynchronously via ``aiosqlite``. The ``sqlite-vec`` extension is loaded
onto every new connection so vector KNN queries run inside the same file.
Sessions are provided only through the FastAPI ``get_session`` dependency —
never instantiated inside services (see the engineering guide).
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator

import sqlite_vec
from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.util import await_only

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# aiosqlite logs every driver operation at DEBUG; keep it off the app logs.
logging.getLogger("aiosqlite").setLevel(logging.WARNING)


class Base(DeclarativeBase):
    """Declarative base shared by all ORM models."""


engine = create_async_engine(settings.database_url, echo=False, future=True)


@event.listens_for(engine.sync_engine, "connect")
def _load_sqlite_vec(dbapi_connection: object, _: object) -> None:
    """Load the ``sqlite-vec`` extension onto each new aiosqlite connection.

    The connect event fires inside SQLAlchemy's async greenlet, so the
    ``aiosqlite`` coroutines are driven with ``await_only`` to run on the
    connection's own worker thread.
    """

    raw = dbapi_connection.driver_connection  # type: ignore[attr-defined]
    await_only(raw.enable_load_extension(True))
    await_only(raw.load_extension(sqlite_vec.loadable_path()))
    await_only(raw.enable_load_extension(False))


AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding an async session with commit/rollback."""

    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


__all__ = ["Base", "engine", "AsyncSessionLocal", "get_session"]
