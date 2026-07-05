"""DTOs for search results and chat sources."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class SearchResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    slug: str
    type: str
    title: str
    description: str
    freshness_score: float


__all__ = ["SearchResult"]
