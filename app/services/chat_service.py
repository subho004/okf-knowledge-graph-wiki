"""RAG chat over a project's OKF knowledge base.

Retrieval (hybrid search) + graph-neighborhood context -> Gemini streamed
answer, emitted as Server-Sent Events. User and assistant turns are
persisted to ``chat_messages``.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

import networkx as nx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.core.logging import get_logger
from app.db.base import AsyncSessionLocal
from app.db.models import OKFPage
from app.repositories.chat_message_repository import ChatMessageRepository
from app.services import graph as graph_service
from app.services.llm import GeminiService
from app.services.search_service import SearchService

logger = get_logger(__name__)

_TOP_K = 5
_EXCERPT_CHARS = 600

_SYSTEM = (
    "You are a knowledge base assistant for a company's engineering docs. "
    "Answer ONLY from the provided context. Cite the page slugs you used in "
    "parentheses, e.g. (services/payment-service). If the context does not "
    "contain the answer, say you don't have that information."
)


class ChatService:
    def __init__(self, session: AsyncSession, llm: GeminiService) -> None:
        self._session = session
        self._llm = llm
        self._search = SearchService(session, llm)

    async def stream_answer(
        self, project_id: str, question: str, session_id: str
    ) -> AsyncIterator[str]:
        """Yield SSE frames: `delta` chunks then a final `done` with sources."""

        pages = await self._search.search(project_id, question, k=_TOP_K)
        sources = [page.slug for page in pages]
        context = self._build_context(project_id, pages)
        prompt = f"Question: {question}\n\nContext:\n{context}"

        answer_parts: list[str] = []
        try:
            async for chunk in self._llm.stream_text(prompt, system_instruction=_SYSTEM):
                answer_parts.append(chunk)
                yield _sse({"type": "delta", "content": chunk})
        except NotFoundError:
            raise
        yield _sse({"type": "done", "sources": sources})

        await self._persist(
            project_id, session_id, question, "".join(answer_parts), sources
        )

    def _build_context(self, project_id: str, pages: list[OKFPage]) -> str:
        if not pages:
            return "(no relevant pages found)"
        blocks = [
            f"### {page.title} ({page.slug})\n{page.description}\n"
            f"{page.content_md[:_EXCERPT_CHARS]}"
            for page in pages
        ]
        neighborhood = self._graph_neighborhood(project_id, pages)
        if neighborhood:
            blocks.append("### Graph neighborhood\n" + neighborhood)
        return "\n\n".join(blocks)

    def _graph_neighborhood(self, project_id: str, pages: list[OKFPage]) -> str:
        try:
            graph = graph_service.load_graph(project_id)
        except NotFoundError:
            return ""
        slugs = {page.slug for page in pages}
        seed = [
            node
            for node, attrs in graph.nodes(data=True)
            if attrs.get("okf_slug") in slugs
        ]
        lines: list[str] = []
        for node in seed:
            for _, target, data in graph.out_edges(node, data=True):
                lines.append(
                    f"- {_label(graph, node)} "
                    f"{data.get('relationship', 'RELATED')} "
                    f"{_label(graph, target)}"
                )
        return "\n".join(lines[:20])

    async def _persist(
        self,
        project_id: str,
        session_id: str,
        question: str,
        answer: str,
        sources: list[str],
    ) -> None:
        # Use a fresh session: the request session may be closing as the
        # streaming response finishes.
        async with AsyncSessionLocal() as session:
            repo = ChatMessageRepository(session)
            await repo.add(project_id, session_id, "user", question)
            await repo.add(project_id, session_id, "assistant", answer, sources)
            await session.commit()


def _label(graph: nx.DiGraph, node: str) -> str:
    return str(graph.nodes[node].get("label", node))


def _sse(payload: dict[str, object]) -> str:
    return f"data: {json.dumps(payload)}\n\n"


__all__ = ["ChatService"]
