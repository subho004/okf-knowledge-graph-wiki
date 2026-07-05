"""OKF concept/page schemas.

``ConceptPage`` is the structured-output contract the LLM fills per source
document (plan §5, Stage 4). ``OKFPageResponse`` is the API DTO for reading
generated pages.
"""

from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ConceptType = Literal[
    "service",
    "api",
    "database",
    "queue",
    "worker",
    "playbook",
    "glossary",
    "architecture",
]


class ConceptPage(BaseModel):
    """A single high-level concept extracted from a source document."""

    type: ConceptType
    title: str
    description: str
    owner: str | None = None
    tags: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    related_concepts: list[str] = Field(default_factory=list)
    tech_stack: list[str] = Field(default_factory=list)
    code_references: list[str] = Field(default_factory=list)
    mermaid_diagram: str | None = None


class OKFPageResponse(BaseModel):
    """API representation of a generated OKF page."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    slug: str
    type: str
    title: str
    description: str
    tags: list[str]
    freshness_score: float
    content_md: str

    @field_validator("tags", mode="before")
    @classmethod
    def _parse_tags(cls, value: object) -> object:
        """Tags are stored as a JSON string in the DB; decode to a list."""

        if isinstance(value, str):
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return []
        return value


__all__ = ["ConceptType", "ConceptPage", "OKFPageResponse"]
