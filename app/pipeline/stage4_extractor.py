"""Stage 4 — LLM Concept Extractor.

Use Gemini structured output to extract one ``ConceptPage`` per source
document, given the ProjectManifest as system context. Runs with bounded
concurrency and deduplicates overlapping concepts by (type, title).
"""

from __future__ import annotations

import asyncio
import json

from app.core.logging import get_logger
from app.pipeline.types import ProjectManifest, SourceDocument
from app.schemas.okf_page import ConceptPage
from app.services.llm import GeminiService

logger = get_logger(__name__)

# Bound token usage per document and parallelism to avoid rate limits.
_MAX_CONTENT_CHARS = 12_000
_MAX_CONCURRENCY = 5


def _system_instruction(manifest: ProjectManifest) -> str:
    context = json.dumps(
        {
            "name": manifest.name,
            "type": manifest.detected_type,
            "languages": manifest.languages,
            "frameworks": manifest.frameworks,
            "services": manifest.services,
            "databases": manifest.databases,
            "queues": manifest.queues,
        }
    )
    return (
        "You are a software architecture analyst building an Open Knowledge "
        "Format (OKF) knowledge base. Extract clear, specific, non-generic "
        "concepts. Reference dependencies by their real names so they can be "
        f"linked. Project context:\n{context}"
    )


def _prompt(doc: SourceDocument) -> str:
    content = doc.raw_content[:_MAX_CONTENT_CHARS]
    return (
        "Extract the single most important concept from the following "
        "document as a structured OKF concept page. Pick the most fitting "
        f"type and populate all relevant fields.\n\nDocument ({doc.filename}):"
        f"\n\n{content}"
    )


async def run(
    llm: GeminiService,
    manifest: ProjectManifest,
    docs: list[SourceDocument],
) -> list[ConceptPage]:
    """Extract and deduplicate ConceptPages from all source documents."""

    system = _system_instruction(manifest)
    semaphore = asyncio.Semaphore(_MAX_CONCURRENCY)

    async def _extract(doc: SourceDocument) -> ConceptPage | None:
        async with semaphore:
            try:
                return await llm.generate_structured(
                    _prompt(doc), ConceptPage, system_instruction=system
                )
            except Exception:
                logger.exception("Concept extraction failed for %s", doc.filename)
                return None

    results = await asyncio.gather(*(_extract(doc) for doc in docs))
    concepts = _deduplicate([c for c in results if c is not None])
    logger.info(
        "Stage 4 extracted %d concepts from %d documents",
        len(concepts),
        len(docs),
    )
    return concepts


def _deduplicate(concepts: list[ConceptPage]) -> list[ConceptPage]:
    seen: set[tuple[str, str]] = set()
    unique: list[ConceptPage] = []
    for concept in concepts:
        key = (concept.type, concept.title.strip().lower())
        if key in seen:
            continue
        seen.add(key)
        unique.append(concept)
    return unique


__all__ = ["run"]
