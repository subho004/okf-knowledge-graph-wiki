"""NetworkX graph persistence + traversal helpers.

The dependency graph lives in memory during a pipeline run and is
serialised to ``data/projects/{project_id}/graph.json`` (node-link format)
between runs. This module is the single place that reads/writes that file.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import networkx as nx
from networkx.readwrite import json_graph

from app.core.config import settings
from app.core.exceptions import NotFoundError
from app.core.logging import get_logger

logger = get_logger(__name__)

# Emit the classic node-link shape (a top-level "links" array) for the SPA.
_EDGES_KEY = "links"


def graph_path(project_id: str) -> Path:
    return settings.projects_dir / project_id / "graph.json"


def save_graph(project_id: str, graph: nx.DiGraph) -> Path:
    """Serialise ``graph`` to the project's graph.json (node-link format)."""

    path = graph_path(project_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json_graph.node_link_data(graph, edges=_EDGES_KEY)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    logger.info(
        "Saved graph for project %s (%d nodes, %d edges)",
        project_id,
        graph.number_of_nodes(),
        graph.number_of_edges(),
    )
    return path


def load_graph_data(project_id: str) -> dict[str, Any]:
    """Return the raw node-link JSON for a project, or 404 if not built."""

    path = graph_path(project_id)
    if not path.exists():
        raise NotFoundError(f"Graph for project '{project_id}' not found")
    return json.loads(path.read_text(encoding="utf-8"))


def load_graph(project_id: str) -> nx.DiGraph:
    """Load the project's graph back into a NetworkX DiGraph."""

    data = load_graph_data(project_id)
    graph = json_graph.node_link_graph(
        data, directed=True, multigraph=False, edges=_EDGES_KEY
    )
    return nx.DiGraph(graph)


__all__ = ["graph_path", "save_graph", "load_graph", "load_graph_data"]
