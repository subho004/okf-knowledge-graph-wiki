"""Data access for ``chat_messages`` rows."""

from __future__ import annotations

import json

from app.db.models import ChatMessage
from sqlalchemy.ext.asyncio import AsyncSession


class ChatMessageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(
        self,
        project_id: str,
        session_id: str,
        role: str,
        content: str,
        sources: list[str] | None = None,
    ) -> None:
        self._session.add(
            ChatMessage(
                project_id=project_id,
                session_id=session_id,
                role=role,
                content=content,
                sources=json.dumps(sources or []),
            )
        )
        await self._session.flush()


__all__ = ["ChatMessageRepository"]
