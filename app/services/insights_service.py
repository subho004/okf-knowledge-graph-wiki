"""AI insight features: impact analysis and onboarding learning paths.

Both combine deterministic graph analysis with a Gemini synthesis pass.
"""

from __future__ import annotations

import networkx as nx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.core.logging import get_logger
from app.db.models import OKFPage
from app.repositories.okf_page_repository import OKFPageRepository
from app.schemas.insights import ImpactReport, OnboardingPlan, OnboardingStep
from app.services import graph as graph_service
from app.services.llm import GeminiService

logger = get_logger(__name__)

# Foundational-first ordering for onboarding (plan §7.3).
_TYPE_PRIORITY = {
    "glossary": 0,
    "database": 1,
    "queue": 2,
    "worker": 3,
    "service": 4,
    "api": 5,
    "architecture": 6,
    "playbook": 7,
}

_IMPACT_SYSTEM = (
    "You are a software architect performing change-impact analysis. Given a "
    "component and the components that depend on it, produce a concise, ranked "
    "impact report with a risk level (low/medium/high/critical) per dependent."
)


class InsightsService:
    def __init__(self, session: AsyncSession, llm: GeminiService) -> None:
        self._llm = llm
        self._pages = OKFPageRepository(session)

    async def impact(self, project_id: str, slug: str) -> ImpactReport:
        graph = graph_service.load_graph(project_id)
        seed = _find_node(graph, slug)
        if seed is None:
            raise NotFoundError(f"No graph node for page '{slug}'")

        dependents = nx.ancestors(graph, seed)
        seed_label = _label(graph, seed)
        if not dependents:
            return ImpactReport(
                summary=f"Nothing in the graph depends on {seed_label}.",
                affected=[],
            )

        lines = [
            f"- {_label(graph, node)} ({graph.nodes[node].get('type', '?')})"
            for node in dependents
        ]
        prompt = (
            f"Component under change: {seed_label}\n\n"
            f"Components that depend on it:\n" + "\n".join(lines)
        )
        return await self._llm.generate_structured(
            prompt, ImpactReport, system_instruction=_IMPACT_SYSTEM
        )

    async def onboarding(self, project_id: str) -> OnboardingPlan:
        pages = await self._pages.get_all_content(project_id)
        if not pages:
            raise NotFoundError(f"Project '{project_id}' has no pages")

        ordered = sorted(
            pages, key=lambda p: (_TYPE_PRIORITY.get(p.type, 9), p.title.lower())
        )
        steps = [
            OnboardingStep(order=i + 1, slug=p.slug, title=p.title, type=p.type)
            for i, p in enumerate(ordered)
        ]
        learning_path = await self._llm.generate_text(
            _onboarding_prompt(ordered),
            system_instruction=(
                "You are a staff engineer designing a new-hire onboarding plan."
            ),
        )
        return OnboardingPlan(steps=steps, learning_path=learning_path)


def _onboarding_prompt(pages: list[OKFPage]) -> str:
    catalog = "\n".join(
        f"- {p.title} ({p.slug}) [{p.type}]: {p.description}" for p in pages
    )
    return (
        "Using the knowledge pages below (already ordered foundational-first), "
        "write a week-by-week learning path for a new backend engineer. Group "
        "pages into weeks and reference each by its slug.\n\n"
        f"Pages:\n{catalog}"
    )


def _find_node(graph: nx.DiGraph, slug: str) -> str | None:
    for node, attrs in graph.nodes(data=True):
        if attrs.get("okf_slug") == slug or node == slug:
            return str(node)
    return None


def _label(graph: nx.DiGraph, node: str) -> str:
    return str(graph.nodes[node].get("label", node))


__all__ = ["InsightsService"]
