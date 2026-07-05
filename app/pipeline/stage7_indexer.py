"""Stage 7 — Embedder & Indexer.

Embed every OKF page with Gemini and store the vectors in the sqlite-vec
``page_vectors`` table for semantic search. The BM25 keyword index is built
on demand at query time (cheap at POC scale), so nothing is persisted here
for it.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.repositories.okf_page_repository import OKFPageRepository
from app.services import embeddings
from app.services.llm import GeminiService

logger = get_logger(__name__)

_MAX_EMBED_CHARS = 8_000


async def run(llm: GeminiService, session: AsyncSession, project_id: str) -> int:
    """Embed all OKF pages for a project into sqlite-vec; return the count."""

    pages = await OKFPageRepository(session).get_all_content(project_id)
    if not pages:
        logger.info("Stage 7: no pages to embed for project %s", project_id)
        return 0

    vectors = await llm.embed_texts(
        [page.content_md[:_MAX_EMBED_CHARS] for page in pages]
    )
    items = [(page.id, vector) for page, vector in zip(pages, vectors, strict=True)]
    await embeddings.store_embeddings(session, project_id, items)
    logger.info("Stage 7 embedded %d pages for project %s", len(items), project_id)
    return len(items)


__all__ = ["run"]
