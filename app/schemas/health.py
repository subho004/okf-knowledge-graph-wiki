"""DTO for the documentation health report (plan §7.4)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class HealthReport(BaseModel):
    score: float
    total_pages: int
    coverage: float  # share of non-stub pages
    link_health: float  # share of pages with at least one dependency link
    avg_freshness: float
    issues: list[str] = Field(default_factory=list)


__all__ = ["HealthReport"]
