from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    guest_display_name: str = Field(min_length=1, max_length=120)


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    org_id: UUID
    site_id: UUID
    name: str
    guest_display_name: str
    created_at: datetime


class ArtifactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    org_id: UUID
    site_id: UUID
    project_id: UUID
    artifact_type: str
    version: int
    title: str
    prompt_version: str
    sensitive_flag_count: int
    review_status: str
    review_item_id: UUID | None
    review_comment: str | None
    reviewed_at: datetime | None
    guest_confirmed_at: datetime | None
    exported_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ReviewItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    org_id: UUID
    site_id: UUID
    project_id: UUID
    artifact_id: UUID
    artifact_type: str
    artifact_version: int
    level: str
    sensitive_flag_count: int
    prompt_version: str
    status: str
    decision_comment: str | None
    decided_at: datetime | None
    created_at: datetime


class PipelineRunRequest(BaseModel):
    prompt_version: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    artifact_types: list[
        Literal["chapter", "episode_intro", "quote_candidates", "clip_script"]
    ] | None = None


class PipelineRunOut(BaseModel):
    id: UUID
    org_id: UUID
    site_id: UUID
    project_id: UUID
    prompt_version: str
    status: str
    artifact_count: int
    review_item_count: int
    steps: list[dict]
    created_at: datetime
    finished_at: datetime | None
    artifacts: list[ArtifactOut]
    review_items: list[ReviewItemOut]


class ReviewCallbackIn(BaseModel):
    review_item_id: UUID
    event_id: str = Field(min_length=8, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")
    decision: Literal["approved", "rejected"]
    comment: str | None = Field(default=None, max_length=2000)


class ReviewCallbackOut(BaseModel):
    review_item_id: UUID
    event_id: str
    decision: str
    artifact_id: UUID
    artifact_review_status: str
    applied: bool
    idempotent: bool


class RegenerateRequest(BaseModel):
    prompt_version: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")


class PublishDraftOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    artifact_id: UUID
    artifact_version: int
    body_markdown: str
    created_at: datetime


class AdoptionRow(BaseModel):
    artifact_type: str
    label: str
    approved_count: int
    rejected_count: int
    total_reviewed: int
    total_artifacts: int
    adoption_rate: float
    adoption_rate_reviewed: float


class AdoptionReport(BaseModel):
    org_id: UUID
    project_id: UUID | None
    denominator: str
    denominator_reviewed: str
    rows: list[AdoptionRow]
    approved_count: int
    rejected_count: int
    total_reviewed: int

