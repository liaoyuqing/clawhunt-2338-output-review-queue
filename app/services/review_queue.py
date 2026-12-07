from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import IPReviewQueueItem

LEVEL_L1 = "L1"
SOURCE_MODULE = "ip_content_assistant"
SOURCE_TYPE = "ip_artifact"


@dataclass(frozen=True)
class ReviewItemRequest:
    org_id: UUID
    site_id: UUID
    project_id: UUID
    artifact_id: UUID
    artifact_type: str
    artifact_version: int
    sensitive_flag_count: int
    prompt_version: str
    level: str = LEVEL_L1


def external_payload(request: ReviewItemRequest) -> dict[str, Any]:
    """Body a real review-queue service would receive (see README integration point)."""
    payload = {key: str(value) if isinstance(value, UUID) else value for key, value in asdict(request).items()}
    payload.update(
        {
            "source_module": SOURCE_MODULE,
            "source_type": SOURCE_TYPE,
        }
    )
    return payload


class ReviewQueueClient(Protocol):
    def create_item(self, session: Session, request: ReviewItemRequest) -> IPReviewQueueItem:
        ...


class StubReviewQueueClient:
    """Local stand-in for the platform review queue (interface stub, no network)."""

    def create_item(self, session: Session, request: ReviewItemRequest) -> IPReviewQueueItem:
        existing = session.execute(
            select(IPReviewQueueItem).where(
                IPReviewQueueItem.artifact_id == request.artifact_id,
                IPReviewQueueItem.artifact_version == request.artifact_version,
                IPReviewQueueItem.deleted_at.is_(None),
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing
        item = IPReviewQueueItem(
            org_id=request.org_id,
            site_id=request.site_id,
            project_id=request.project_id,
            artifact_id=request.artifact_id,
            artifact_type=request.artifact_type,
            artifact_version=request.artifact_version,
            level=request.level,
            sensitive_flag_count=request.sensitive_flag_count,
            prompt_version=request.prompt_version,
            status="pending",
        )
        session.add(item)
        session.flush()
        return item


def get_review_queue_client() -> ReviewQueueClient:
    return StubReviewQueueClient()
