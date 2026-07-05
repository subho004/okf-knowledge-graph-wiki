"""Hybrid search over a project's OKF pages.

Combines BM25 keyword ranking (rebuilt in-memory per query — cheap at POC
scale) with sqlite-vec semantic KNN, fused via Reciprocal Rank Fusion.
"""

from __future__ import annotations

import re

from rank_bm25 import BM25Okapi
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.db.models import OKFPage
from app.repositories.okf_page_repository import OKFPageRepository
from app.services import embeddings
from app.services.llm import GeminiService

logger = get_logger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_RRF_K = 60


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


class SearchService:
    def __init__(self, session: AsyncSession, llm: GeminiService) -> None:
        self._session = session
        self._llm = llm
        self._pages = OKFPageRepository(session)

    async def search(
        self, project_id: str, query: str, mode: str = "hybrid", k: int = 5
    ) -> list[OKFPage]:
        pages = await self._pages.get_all_content(project_id)
        if not pages or not query.strip():
            return []
        by_id = {page.id: page for page in pages}

        if mode == "bm25":
            ranked = self._bm25_ranking(query, pages)
        elif mode == "vec":
            ranked = await self._vector_ranking(project_id, query, len(pages))
        else:
            bm25 = self._bm25_ranking(query, pages)
            vector = await self._vector_ranking(project_id, query, len(pages))
            ranked = _reciprocal_rank_fusion(bm25, vector)

        return [by_id[pid] for pid in ranked[:k] if pid in by_id]

    def _bm25_ranking(self, query: str, pages: list[OKFPage]) -> list[str]:
        corpus = [_tokenize(f"{p.title}\n{p.content_md}") for p in pages]
        bm25 = BM25Okapi(corpus)
        scores = bm25.get_scores(_tokenize(query))
        order = sorted(range(len(pages)), key=lambda i: scores[i], reverse=True)
        return [pages[i].id for i in order if scores[i] > 0]

    async def _vector_ranking(
        self, project_id: str, query: str, k: int
    ) -> list[str]:
        query_vector = (
            await self._llm.embed_texts([query], task_type="RETRIEVAL_QUERY")
        )[0]
        hits = await embeddings.knn(self._session, project_id, query_vector, k)
        return [page_id for page_id, _ in hits]


def _reciprocal_rank_fusion(*rankings: list[str]) -> list[str]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, page_id in enumerate(ranking):
            scores[page_id] = scores.get(page_id, 0.0) + 1.0 / (_RRF_K + rank + 1)
    return sorted(scores, key=lambda pid: scores[pid], reverse=True)


__all__ = ["SearchService"]
