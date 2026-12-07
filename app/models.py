from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class TimestampMixin:
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    site_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class IPProject(TimestampMixin, Base):
    __tablename__ = "ip_projects"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    guest_display_name: Mapped[str] = mapped_column(String(120), nullable=False)


class IPArtifact(TimestampMixin, Base):
    __tablename__ = "ip_artifacts"

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ip_projects.id"), nullable=False, index=True
    )
    pipeline_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ip_pipeline_runs.id"), nullable=True, index=True
    )
    artifact_type: Mapped[str] = mapped_column(String(32), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    content: Mapped[dict] = mapped_column(JSONB, nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(64), nullable=False)
    sensitive_flag_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    review_status: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'draft'"))
    review_item_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    review_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    guest_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    exported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index(
            "uq_ip_artifacts_active_version",
            "project_id",
            "artifact_type",
            "version",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("ix_ip_artifacts_project_type", "project_id", "artifact_type"),
    )


class IPReviewQueueItem(TimestampMixin, Base):
    """Stub storage of the platform-wide review queue (one row per review item)."""

    __tablename__ = "ip_review_queue_items"

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    artifact_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ip_artifacts.id"), nullable=False, index=True
    )
    artifact_type: Mapped[str] = mapped_column(String(32), nullable=False)
    artifact_version: Mapped[int] = mapped_column(Integer, nullable=False)
    level: Mapped[str] = mapped_column(String(8), nullable=False)
    sensitive_flag_count: Mapped[int] = mapped_column(Integer, nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'pending'"))
    decision_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index(
            "uq_ip_review_items_artifact_version",
            "artifact_id",
            "artifact_version",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )


class IPReviewCallback(TimestampMixin, Base):
    """Idempotency ledger for review-result callbacks (event_id is unique)."""

    __tablename__ = "ip_review_callbacks"

    review_item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    event_id: Mapped[str] = mapped_column(String(128), nullable=False)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    signature_verified: Mapped[bool] = mapped_column(nullable=False, server_default=text("true"))
    applied: Mapped[bool] = mapped_column(nullable=False, server_default=text("false"))
    result_status: Mapped[str] = mapped_column(String(32), nullable=False)

    __table_args__ = (UniqueConstraint("event_id", name="uq_ip_review_callbacks_event_id"),)


class IPPublishDraft(TimestampMixin, Base):
    """Local publish draft produced only by the guarded export endpoint."""

    __tablename__ = "ip_publish_drafts"

    artifact_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ip_artifacts.id"), nullable=False, index=True
    )
    artifact_version: Mapped[int] = mapped_column(Integer, nullable=False)
    body_markdown: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "artifact_id", "artifact_version", name="uq_ip_publish_drafts_artifact_version"
        ),
    )


class IPPipelineRun(TimestampMixin, Base):
    """One execution of the content pipeline (generate -> scan -> push_review)."""

    __tablename__ = "ip_pipeline_runs"

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ip_projects.id"), nullable=False, index=True
    )
    prompt_version: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    artifact_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    review_item_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    steps: Mapped[list] = mapped_column(JSONB, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

