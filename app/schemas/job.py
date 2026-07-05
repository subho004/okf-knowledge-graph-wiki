"""Pydantic DTOs for ingestion-job status responses."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    status: str
    stage: int
    stage_name: str
    progress: float
    current_item: str
    items_done: int
    items_total: int
    error_msg: str | None
    started_at: str | None
    completed_at: str | None
    created_at: str


__all__ = ["JobResponse"]
