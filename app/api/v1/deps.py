"""FastAPI dependency providers for v1 routes.

Wires request-scoped sessions into services and repositories via
``Depends`` so routes never construct their dependencies inline.
"""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import get_session
from app.repositories.job_repository import JobRepository
from app.repositories.okf_page_repository import OKFPageRepository
from app.repositories.project_repository import ProjectRepository
from app.services.chat_service import ChatService
from app.services.health_service import HealthService
from app.services.ingest_service import IngestService
from app.services.insights_service import InsightsService
from app.services.llm import get_gemini_service
from app.services.search_service import SearchService


def get_ingest_service(
    session: AsyncSession = Depends(get_session),
) -> IngestService:
    return IngestService(session)


def get_okf_page_repository(
    session: AsyncSession = Depends(get_session),
) -> OKFPageRepository:
    return OKFPageRepository(session)


def get_search_service(
    session: AsyncSession = Depends(get_session),
) -> SearchService:
    return SearchService(session, get_gemini_service())


def get_chat_service(
    session: AsyncSession = Depends(get_session),
) -> ChatService:
    return ChatService(session, get_gemini_service())


def get_insights_service(
    session: AsyncSession = Depends(get_session),
) -> InsightsService:
    return InsightsService(session, get_gemini_service())


def get_health_service(
    session: AsyncSession = Depends(get_session),
) -> HealthService:
    return HealthService(session)


def get_project_repository(
    session: AsyncSession = Depends(get_session),
) -> ProjectRepository:
    return ProjectRepository(session)


def get_job_repository(
    session: AsyncSession = Depends(get_session),
) -> JobRepository:
    return JobRepository(session)


__all__ = [
    "get_ingest_service",
    "get_project_repository",
    "get_job_repository",
    "get_okf_page_repository",
    "get_search_service",
    "get_chat_service",
    "get_insights_service",
    "get_health_service",
]
