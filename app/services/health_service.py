"""Documentation health report (plan §7.4).

Deterministic metrics over a project's OKF pages: coverage (non-stub),
link health, freshness, plus a list of actionable issues. No LLM.
"""

from __future__ import annotations

from app.db.models import OKFPage
from app.repositories.okf_page_repository import OKFPageRepository
from app.schemas.health import HealthReport
from sqlalchemy.ext.asyncio import AsyncSession

_STUB_MARKER = "Auto-generated stub"
_WIKILINK = "](../"
_SHORT_DESC_WORDS = 30


class HealthService:
    def __init__(self, session: AsyncSession) -> None:
        self._pages = OKFPageRepository(session)

    async def report(self, project_id: str) -> HealthReport:
        pages = await self._pages.get_all_content(project_id)
        if not pages:
            return HealthReport(
                score=0.0,
                total_pages=0,
                coverage=0.0,
                link_health=0.0,
                avg_freshness=0.0,
                issues=["No pages generated yet"],
            )

        total = len(pages)
        stubs = [p for p in pages if _STUB_MARKER in p.description]
        linked = [p for p in pages if _WIKILINK in p.content_md]
        short = [p for p in pages if len(p.description.split()) < _SHORT_DESC_WORDS]

        coverage = (total - len(stubs)) / total
        link_health = len(linked) / total
        avg_freshness = sum(p.freshness_score for p in pages) / total
        score = round(0.4 * coverage + 0.3 * link_health + 0.3 * avg_freshness, 3)

        return HealthReport(
            score=score,
            total_pages=total,
            coverage=round(coverage, 3),
            link_health=round(link_health, 3),
            avg_freshness=round(avg_freshness, 3),
            issues=_issues(pages, stubs, short, linked),
        )


def _issues(
    pages: list[OKFPage],
    stubs: list[OKFPage],
    short: list[OKFPage],
    linked: list[OKFPage],
) -> list[str]:
    issues: list[str] = []
    if stubs:
        issues.append(f"{len(stubs)} stub page(s) need documentation")
    if short:
        issues.append(f"{len(short)} page(s) have a description under 30 words")
    isolated = len(pages) - len(linked)
    if isolated:
        issues.append(f"{isolated} page(s) have no outgoing links")
    has_service = any(p.type == "service" for p in pages)
    has_api = any(p.type == "api" for p in pages)
    if has_service and not has_api:
        issues.append("Services exist but no API pages are documented")
    return issues


__all__ = ["HealthService"]
