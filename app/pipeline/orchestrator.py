"""Pipeline orchestrator.

Runs the ingestion pipeline inside a FastAPI ``BackgroundTasks`` coroutine.
Because it executes after the response is sent, it owns its own DB session
(via ``AsyncSessionLocal``) rather than a request-scoped one, and writes the
``ingest_jobs`` row after each stage so the frontend can poll/stream progress.

All 7 stages are wired: ingest -> analyze -> graph -> extract -> link ->
generate -> embed/index.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import networkx as nx

import re

from app.core.logging import get_logger
from app.db.base import AsyncSessionLocal
from app.pipeline import (
    stage1_adapter,
    stage2_analyzer,
    stage3_graph,
    stage4_extractor,
    stage5_linker,
    stage6_generator,
    stage7_indexer,
)
from app.pipeline.types import GeneratedPage
from app.repositories.graph_edge_repository import GraphEdgeRepository
from app.repositories.job_repository import JobRepository
from app.repositories.okf_page_repository import OKFPageRepository
from app.repositories.project_repository import ProjectRepository
from app.repositories.source_document_repository import SourceDocumentRepository
from app.services import graph as graph_service
from app.services.llm import get_gemini_service

logger = get_logger(__name__)

# Human-readable names indexed by stage number (1-7); index 0 unused.
STAGE_NAMES: tuple[str, ...] = (
    "",
    "Source Adapter",
    "Structure Analyzer",
    "Dependency Graph",
    "LLM Concept Extractor",
    "Knowledge Linker",
    "OKF Page Generator",
    "Embedder & Indexer",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _edge_rows(graph: nx.DiGraph) -> list[tuple[str, str, str]]:
    """Flatten graph edges into (source, target, relationship) tuples."""

    return [
        (source, target, data.get("relationship", "RELATED"))
        for source, target, data in graph.edges(data=True)
    ]


def _slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def _link_graph_to_pages(
    project_id: str, graph: nx.DiGraph, pages: list[GeneratedPage]
) -> None:
    """Set each graph node's ``okf_slug`` to a same-type page whose slug
    segment matches the node label. Type-aware to avoid cross-type
    collisions (e.g. an ``/orders`` API node vs an ``orders`` table)."""

    by_type_segment = {(p.type, p.slug.split("/")[-1]): p.slug for p in pages}
    for _, attrs in graph.nodes(data=True):
        node_type = str(attrs.get("type", ""))
        label_slug = _slugify(str(attrs.get("label", "")))
        slug = by_type_segment.get((node_type, label_slug))
        if slug:
            attrs["okf_slug"] = slug
    graph_service.save_graph(project_id, graph)


def _health_score(pages: list[GeneratedPage]) -> float:
    if not pages:
        return 0.0
    return round(sum(p.freshness_score for p in pages) / len(pages), 3)


async def run_pipeline(project_id: str, job_id: str, upload_paths: list[Path]) -> None:
    """Execute the ingestion pipeline for a project."""

    async with AsyncSessionLocal() as session:
        projects = ProjectRepository(session)
        jobs = JobRepository(session)
        source_docs = SourceDocumentRepository(session)
        graph_edges = GraphEdgeRepository(session)
        okf_pages = OKFPageRepository(session)
        llm = get_gemini_service()
        try:
            project = await projects.get(project_id)
            project_name = project.name if project else project_id
            await projects.set_status(project_id, "processing")
            await jobs.mark(job_id, status="processing", started_at=_now())
            await session.commit()

            # --- Stage 1: Source Adapter ---
            await jobs.update_progress(job_id, 1, STAGE_NAMES[1], progress=0.0)
            await session.commit()

            documents = await stage1_adapter.run(project_id, upload_paths)
            await source_docs.bulk_create(project_id, documents)
            await jobs.update_progress(
                job_id,
                1,
                STAGE_NAMES[1],
                progress=1.0,
                items_done=len(documents),
                items_total=len(documents),
            )
            await session.commit()
            logger.info(
                "Stage 1 complete for project %s (%d documents)",
                project_id,
                len(documents),
            )

            # --- Stage 2: Structure Analyzer ---
            await jobs.update_progress(job_id, 2, STAGE_NAMES[2], progress=0.0)
            await session.commit()
            manifest = await stage2_analyzer.run(project_name, documents)
            await jobs.update_progress(job_id, 2, STAGE_NAMES[2], progress=1.0)
            await session.commit()

            # --- Stage 3: Dependency Graph ---
            await jobs.update_progress(job_id, 3, STAGE_NAMES[3], progress=0.0)
            await session.commit()
            graph = await stage3_graph.run(project_id, manifest, documents)
            await graph_edges.replace_for_project(project_id, _edge_rows(graph))
            await jobs.update_progress(
                job_id,
                3,
                STAGE_NAMES[3],
                progress=1.0,
                items_done=graph.number_of_edges(),
                items_total=graph.number_of_edges(),
            )
            await session.commit()
            logger.info(
                "Stage 3 complete for project %s (%d nodes, %d edges)",
                project_id,
                graph.number_of_nodes(),
                graph.number_of_edges(),
            )

            # --- Stage 4: LLM Concept Extractor ---
            await jobs.update_progress(
                job_id, 4, STAGE_NAMES[4], progress=0.0, items_total=len(documents)
            )
            await session.commit()
            concepts = await stage4_extractor.run(llm, manifest, documents)
            await jobs.update_progress(
                job_id,
                4,
                STAGE_NAMES[4],
                progress=1.0,
                items_done=len(concepts),
                items_total=len(concepts),
            )
            await session.commit()

            # --- Stage 5: Knowledge Linker ---
            await jobs.update_progress(job_id, 5, STAGE_NAMES[5], progress=0.0)
            await session.commit()
            resolved = await stage5_linker.run(concepts)
            await jobs.update_progress(job_id, 5, STAGE_NAMES[5], progress=1.0)
            await session.commit()

            # --- Stage 6: OKF Page Generator ---
            await jobs.update_progress(job_id, 6, STAGE_NAMES[6], progress=0.0)
            await session.commit()
            pages = await stage6_generator.run(project_id, resolved)
            await okf_pages.replace_for_project(project_id, pages)
            _link_graph_to_pages(project_id, graph, pages)
            await jobs.update_progress(
                job_id,
                6,
                STAGE_NAMES[6],
                progress=1.0,
                items_done=len(pages),
                items_total=len(pages),
            )
            await session.commit()
            logger.info(
                "Stage 6 complete for project %s (%d OKF pages)",
                project_id,
                len(pages),
            )

            # --- Stage 7: Embedder & Indexer ---
            await jobs.update_progress(
                job_id, 7, STAGE_NAMES[7], progress=0.0, items_total=len(pages)
            )
            await session.commit()
            embedded = await stage7_indexer.run(llm, session, project_id)
            await jobs.update_progress(
                job_id,
                7,
                STAGE_NAMES[7],
                progress=1.0,
                items_done=embedded,
                items_total=embedded,
            )
            await session.commit()

            await projects.set_status(
                project_id, "complete", health_score=_health_score(pages)
            )
            await jobs.mark(job_id, status="complete", completed_at=_now())
            await session.commit()
            logger.info("Pipeline complete for project %s", project_id)
        except Exception as exc:
            await session.rollback()
            await jobs.mark(
                job_id, status="error", completed_at=_now(), error_msg=str(exc)
            )
            await projects.set_status(project_id, "error")
            await session.commit()
            logger.exception("Pipeline failed for project %s", project_id)
            raise


__all__ = ["run_pipeline", "STAGE_NAMES"]
