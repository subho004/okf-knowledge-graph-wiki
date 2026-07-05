"""Project routes: create + ingest, list, and read a single project."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, UploadFile
from fastapi.responses import JSONResponse

from app.api.v1.deps import get_ingest_service, get_project_repository
from app.core.exceptions import NotFoundError
from app.repositories.project_repository import ProjectRepository
from app.schemas.project import ProjectResponse
from app.services.ingest_service import IngestService
from utils.pagination import offset_for, paginate
from utils.response import success_response

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("")
async def create_project(
    background: BackgroundTasks,
    files: list[UploadFile] = File(...),
    name: str = Form(...),
    description: str = Form(""),
    service: IngestService = Depends(get_ingest_service),
) -> JSONResponse:
    """Create a project from uploaded files and start the ingestion pipeline."""

    result = await service.create_and_ingest(name, description, files, background)
    return success_response(
        message="Project created; ingestion started",
        data=result.model_dump(),
        status_code=202,
    )


@router.get("")
async def list_projects(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    repo: ProjectRepository = Depends(get_project_repository),
) -> JSONResponse:
    """List projects (paginated)."""

    total = await repo.count()
    projects = await repo.list(limit=page_size, offset=offset_for(page, page_size))
    items = [ProjectResponse.model_validate(p).model_dump() for p in projects]
    page_data = paginate(items, total=total, page=page, page_size=page_size)
    return success_response(message="Projects retrieved", data=page_data.model_dump())


@router.get("/{project_id}/details")
async def get_project(
    project_id: str,
    repo: ProjectRepository = Depends(get_project_repository),
) -> JSONResponse:
    """Return a single project's details."""

    project = await repo.get(project_id)
    if project is None:
        raise NotFoundError(f"Project '{project_id}' not found")
    data = ProjectResponse.model_validate(project).model_dump()
    return success_response(message="Project retrieved", data=data)


__all__ = ["router"]
