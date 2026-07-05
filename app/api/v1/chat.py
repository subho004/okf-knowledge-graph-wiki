"""Chat route: RAG answer streamed over Server-Sent Events.

Uses GET so the browser ``EventSource`` API can consume it directly.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from app.api.v1.deps import get_chat_service
from app.services.chat_service import ChatService

router = APIRouter(prefix="/projects", tags=["chat"])


@router.get("/{project_id}/chat/stream")
async def chat_stream(
    project_id: str,
    q: str = Query(..., min_length=1),
    session_id: str = Query("default"),
    service: ChatService = Depends(get_chat_service),
) -> StreamingResponse:
    """Stream a cited RAG answer as SSE (`delta` chunks then `done`)."""

    return StreamingResponse(
        service.stream_answer(project_id, q, session_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


__all__ = ["router"]
