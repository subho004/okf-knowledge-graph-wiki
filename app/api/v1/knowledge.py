"""Knowledge routes: read generated OKF pages."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from app.api.v1.deps import get_okf_page_repository
from app.core.exceptions import NotFoundError
from app.repositories.okf_page_repository import OKFPageRepository
from app.schemas.okf_page import OKFPageResponse
from app.schemas.search import SearchResult
from utils.pagination import offset_for, paginate
from utils.response import success_response

router = APIRouter(prefix="/projects", tags=["knowledge"])


@router.get("/{project_id}/pages")
async def list_pages(
    project_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    type: str | None = Query(None),
    repo: OKFPageRepository = Depends(get_okf_page_repository),
) -> JSONResponse:
    """List a project's OKF pages (paginated, optionally filtered by type)."""

    total = await repo.count_for_project(project_id, page_type=type)
    pages = await repo.list_for_project(
        project_id, limit=page_size, offset=offset_for(page, page_size), page_type=type
    )
    items = [SearchResult.model_validate(p).model_dump() for p in pages]
    page_data = paginate(items, total=total, page=page, page_size=page_size)
    return success_response(message="Pages retrieved", data=page_data.model_dump())


@router.get("/{project_id}/pages/{slug:path}")
async def get_page(
    project_id: str,
    slug: str,
    repo: OKFPageRepository = Depends(get_okf_page_repository),
) -> JSONResponse:
    """Return a single OKF page (markdown + metadata) by slug."""

    page = await repo.get_by_slug(project_id, slug)
    if page is None:
        raise NotFoundError(f"Page '{slug}' not found")
    data = OKFPageResponse.model_validate(page).model_dump()
    return success_response(message="Page retrieved", data=data)


__all__ = ["router"]
