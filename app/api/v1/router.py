"""Aggregate API router.

Collects all v1 feature routers. Health lives at the root (`/`, `/health`)
for probes; feature routers are mounted under `/api/v1`.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.chat import router as chat_router
from app.api.v1.graph import router as graph_router
from app.api.v1.health import router as health_router
from app.api.v1.insights import router as insights_router
from app.api.v1.jobs import router as jobs_router
from app.api.v1.knowledge import router as knowledge_router
from app.api.v1.projects import router as projects_router
from app.api.v1.search import router as search_router

api_router = APIRouter()
api_router.include_router(health_router)

v1_router = APIRouter(prefix="/api/v1")
v1_router.include_router(projects_router)
v1_router.include_router(knowledge_router)
v1_router.include_router(graph_router)
v1_router.include_router(search_router)
v1_router.include_router(chat_router)
v1_router.include_router(insights_router)
v1_router.include_router(jobs_router)

api_router.include_router(v1_router)
