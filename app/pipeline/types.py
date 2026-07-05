"""Internal data structures passed between pipeline stages.

These are plain dataclasses (not API DTOs) that flow through the 7-stage
ingestion pipeline in memory. API request/response models live in
``app/schemas`` instead.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.schemas.okf_page import ConceptPage


@dataclass
class SourceDocument:
    """A single normalised input artifact (plan §5, Stage 1)."""

    id: str
    source_type: str  # zip | pdf | docx | swagger | markdown | sql | ...
    filename: str
    raw_content: str  # normalised Markdown or plain text
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ProjectManifest:
    """Heuristically-detected project shape (plan §5, Stage 2)."""

    name: str
    languages: list[str] = field(default_factory=list)
    frameworks: list[str] = field(default_factory=list)
    services: list[str] = field(default_factory=list)
    apis: list[str] = field(default_factory=list)
    databases: list[str] = field(default_factory=list)
    queues: list[str] = field(default_factory=list)
    deployment_files: list[str] = field(default_factory=list)
    detected_type: str = "mixed"  # microservices | monolith | documentation | mixed


@dataclass
class ResolvedLink:
    """A concept reference resolved to a target page slug (plan §5, Stage 5)."""

    label: str
    target_slug: str  # e.g. "database/orders"
    exists: bool  # False = target is an auto-created stub page


@dataclass
class ResolvedConcept:
    """A ConceptPage with a computed slug and resolved wiki-links."""

    concept: ConceptPage
    slug: str  # e.g. "services/payment"
    dependencies: list[ResolvedLink] = field(default_factory=list)
    related: list[ResolvedLink] = field(default_factory=list)
    is_stub: bool = False


@dataclass
class GeneratedPage:
    """A rendered OKF page ready to write to disk and persist (Stage 6)."""

    slug: str
    type: str
    title: str
    description: str
    content_md: str
    frontmatter: dict[str, Any]
    tags: list[str]
    freshness_score: float
    file_path: str


__all__ = [
    "SourceDocument",
    "ProjectManifest",
    "ResolvedLink",
    "ResolvedConcept",
    "GeneratedPage",
]
