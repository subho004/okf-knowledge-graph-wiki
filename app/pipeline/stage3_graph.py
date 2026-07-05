"""Stage 3 — Dependency Graph Builder.

Build a ``networkx.DiGraph`` of the entities detected in Stage 2 and wire
edges by co-occurrence within each SourceDocument. The graph is serialised
to ``graph.json`` by the graph service; edges are also returned for the
caller to mirror into the ``graph_edges`` table.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import networkx as nx

from app.core.logging import get_logger
from app.pipeline.types import ProjectManifest, SourceDocument
from app.services import graph as graph_service

logger = get_logger(__name__)

_SLUG_RE = re.compile(r"[^a-z0-9]+")

# Relationship chosen per (type_a, type_b) co-occurrence; order-insensitive.
_RELATIONSHIPS: dict[frozenset[str], tuple[str, str]] = {
    frozenset({"service", "database"}): ("service", "READS_FROM"),
    frozenset({"service", "queue"}): ("service", "PUBLISHES_TO"),
    frozenset({"service", "api"}): ("service", "EXPOSES"),
    frozenset({"api", "database"}): ("api", "USES"),
}


@dataclass(frozen=True)
class _Entity:
    node_id: str
    node_type: str
    label: str


def _slug(value: str) -> str:
    return _SLUG_RE.sub("-", value.lower()).strip("-") or "item"


def _collect_entities(manifest: ProjectManifest) -> list[_Entity]:
    entities: list[_Entity] = []
    groups: list[tuple[str, str, list[str]]] = [
        ("service", "svc", manifest.services),
        ("database", "db", manifest.databases),
        ("api", "api", manifest.apis),
        ("queue", "queue", manifest.queues),
    ]
    for node_type, prefix, labels in groups:
        for label in labels:
            entities.append(
                _Entity(f"{prefix}-{_slug(label)}", node_type, label)
            )
    return entities


def _mentions(doc: SourceDocument, entities: list[_Entity]) -> list[_Entity]:
    content = doc.raw_content.lower()
    return [e for e in entities if e.label.lower() in content]


def _relationship(type_a: str, type_b: str) -> tuple[str, str] | None:
    return _RELATIONSHIPS.get(frozenset({type_a, type_b}))


async def run(
    project_id: str, manifest: ProjectManifest, docs: list[SourceDocument]
) -> nx.DiGraph:
    """Build and persist the dependency graph; return the DiGraph."""

    graph: nx.DiGraph = nx.DiGraph()
    entities = _collect_entities(manifest)
    for entity in entities:
        graph.add_node(
            entity.node_id,
            type=entity.node_type,
            label=entity.label,
            description="",
            tags=[],
            okf_slug="",
            criticality="medium",
        )

    for doc in docs:
        present = _mentions(doc, entities)
        for i, first in enumerate(present):
            for second in present[i + 1 :]:
                _add_edge(graph, first, second)

    graph.graph["manifest"] = _manifest_dict(manifest)
    graph_service.save_graph(project_id, graph)
    logger.info(
        "Stage 3 graph for project %s: %d nodes, %d edges",
        project_id,
        graph.number_of_nodes(),
        graph.number_of_edges(),
    )
    return graph


def _add_edge(graph: nx.DiGraph, a: _Entity, b: _Entity) -> None:
    rel = _relationship(a.node_type, b.node_type)
    if rel is None:
        if a.node_type == b.node_type == "service":
            graph.add_edge(a.node_id, b.node_id, relationship="CALLS")
        return
    source_type, relationship = rel
    source, target = (a, b) if a.node_type == source_type else (b, a)
    graph.add_edge(source.node_id, target.node_id, relationship=relationship)


def _manifest_dict(manifest: ProjectManifest) -> dict[str, object]:
    return {
        "name": manifest.name,
        "languages": manifest.languages,
        "frameworks": manifest.frameworks,
        "services": manifest.services,
        "apis": manifest.apis,
        "databases": manifest.databases,
        "queues": manifest.queues,
        "deployment_files": manifest.deployment_files,
        "detected_type": manifest.detected_type,
    }


__all__ = ["run"]
