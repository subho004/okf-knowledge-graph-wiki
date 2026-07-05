"""Pydantic DTOs for project API request/response."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str
    status: str
    health_score: float
    created_at: str
    updated_at: str


class ProjectCreatedResponse(BaseModel):
    project_id: str
    job_id: str
    status: str


__all__ = ["ProjectResponse", "ProjectCreatedResponse"]
