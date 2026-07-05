"""Search route: hybrid / BM25 / vector search over a project's OKF pages."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from app.api.v1.deps import get_search_service
from app.schemas.search import SearchResult
from app.services.search_service import SearchService
from utils.response import success_response

router = APIRouter(prefix="/projects", tags=["search"])


@router.get("/{project_id}/search")
async def search(
    project_id: str,
    q: str = Query(..., min_length=1),
    mode: Literal["hybrid", "bm25", "vec"] = "hybrid",
    k: int = Query(5, ge=1, le=50),
    service: SearchService = Depends(get_search_service),
) -> JSONResponse:
    """Return the top-``k`` OKF pages matching ``q`` (default: hybrid RRF)."""

    pages = await service.search(project_id, q, mode=mode, k=k)
    results = [SearchResult.model_validate(p).model_dump() for p in pages]
    return success_response(
        message="Search complete", data={"query": q, "mode": mode, "results": results}
    )


__all__ = ["router"]
