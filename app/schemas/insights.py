"""DTOs for the AI insight features (impact analysis, onboarding)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

RiskLevel = Literal["low", "medium", "high", "critical"]


class ImpactItem(BaseModel):
    target: str
    risk: RiskLevel
    reason: str


class ImpactReport(BaseModel):
    """Structured impact analysis (LLM output)."""

    summary: str
    affected: list[ImpactItem] = Field(default_factory=list)


class OnboardingStep(BaseModel):
    order: int
    slug: str
    title: str
    type: str


class OnboardingPlan(BaseModel):
    steps: list[OnboardingStep]
    learning_path: str


__all__ = [
    "RiskLevel",
    "ImpactItem",
    "ImpactReport",
    "OnboardingStep",
    "OnboardingPlan",
]
