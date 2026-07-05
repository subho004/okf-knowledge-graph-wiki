"""Freshness score calculation (plan §6).

freshness = 0.5·link_completeness + 0.3·description_quality + 0.2·has_code_refs

``description_quality`` uses a length/stub heuristic here rather than an LLM
judge (a cheap, deterministic POC approximation).
"""

from __future__ import annotations

from app.pipeline.types import ResolvedConcept

_QUALITY_WORD_TARGET = 30


def compute_freshness(resolved: ResolvedConcept) -> float:
    deps = resolved.dependencies
    if deps:
        link_completeness = sum(1 for d in deps if d.exists) / len(deps)
    else:
        link_completeness = 1.0

    if resolved.is_stub:
        description_quality = 0.0
    else:
        words = len(resolved.concept.description.split())
        description_quality = min(words / _QUALITY_WORD_TARGET, 1.0)

    has_code_refs = 1.0 if resolved.concept.code_references else 0.0

    score = (
        0.5 * link_completeness
        + 0.3 * description_quality
        + 0.2 * has_code_refs
    )
    return round(score, 3)


__all__ = ["compute_freshness"]
