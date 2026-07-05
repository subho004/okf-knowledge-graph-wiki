"""Graph route: serve a project's dependency graph (node-link JSON)."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.services import graph as graph_service
from utils.response import success_response

router = APIRouter(prefix="/projects", tags=["graph"])


@router.get("/{project_id}/graph")
async def get_graph(project_id: str) -> JSONResponse:
    """Return the NetworkX node-link JSON for a project's dependency graph."""

    data = graph_service.load_graph_data(project_id)
    return success_response(message="Graph retrieved", data=data)


__all__ = ["router"]
