"""Stage 5 — Knowledge Linker.

Compute a stable slug for every concept, resolve each concept's
``dependencies`` / ``related_concepts`` string references to real page
slugs, and create stub pages for any dangling reference so no link is dead.
"""

from __future__ import annotations

import re

from app.core.logging import get_logger
from app.schemas.okf_page import ConceptPage, ConceptType
from app.pipeline.types import ResolvedConcept, ResolvedLink

logger = get_logger(__name__)

_SLUG_RE = re.compile(r"[^a-z0-9]+")

_TYPE_DIR: dict[str, str] = {
    "service": "services",
    "api": "api",
    "database": "database",
    "queue": "queues",
    "worker": "workers",
    "playbook": "playbooks",
    "glossary": "glossary",
    "architecture": "architecture",
}


def _slugify(value: str) -> str:
    return _SLUG_RE.sub("-", value.lower()).strip("-") or "item"


def _page_slug(concept_type: str, title: str) -> str:
    directory = _TYPE_DIR.get(concept_type, "glossary")
    return f"{directory}/{_slugify(title)}"


async def run(concepts: list[ConceptPage]) -> list[ResolvedConcept]:
    """Resolve all concept links, appending stub pages for dangling refs."""

    resolved: list[ResolvedConcept] = [
        ResolvedConcept(concept=c, slug=_page_slug(c.type, c.title)) for c in concepts
    ]

    # Index by the slug's final segment for reference matching.
    index: dict[str, ResolvedConcept] = {
        rc.slug.split("/")[-1]: rc for rc in resolved
    }
    stubs: dict[str, ResolvedConcept] = {}

    for rc in resolved:
        rc.dependencies = [
            _resolve(ref, index, stubs) for ref in rc.concept.dependencies
        ]
        rc.related = [
            _resolve(ref, index, stubs) for ref in rc.concept.related_concepts
        ]

    all_concepts = resolved + list(stubs.values())
    logger.info(
        "Stage 5 resolved %d concepts (+%d stub pages)",
        len(resolved),
        len(stubs),
    )
    return all_concepts


def _resolve(
    reference: str,
    index: dict[str, ResolvedConcept],
    stubs: dict[str, ResolvedConcept],
) -> ResolvedLink:
    key = _slugify(reference)
    # Try exact slug-segment match, then a suffix match for multi-word refs.
    match = index.get(key)
    if match is None:
        match = next(
            (rc for seg, rc in index.items() if seg == key or key.endswith(seg)),
            None,
        )
    if match is not None:
        return ResolvedLink(
            label=match.concept.title, target_slug=match.slug, exists=True
        )

    # Dangling reference -> create (or reuse) a glossary stub page.
    if key not in stubs:
        stubs[key] = _make_stub(reference, key)
    stub = stubs[key]
    return ResolvedLink(label=stub.concept.title, target_slug=stub.slug, exists=False)


def _make_stub(reference: str, key: str) -> ResolvedConcept:
    title = reference.strip().title()
    stub_type: ConceptType = "glossary"
    concept = ConceptPage(
        type=stub_type,
        title=title,
        description=f"Auto-generated stub for '{reference}'. Not yet documented.",
    )
    return ResolvedConcept(
        concept=concept, slug=_page_slug(stub_type, title), is_stub=True
    )


__all__ = ["run"]
