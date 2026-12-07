from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import ApiError
from app.models import IPArtifact, IPReviewCallback, IPReviewQueueItem
from app.services.pipeline import utcnow


@dataclass(frozen=True)
class CallbackOutcome:
    review_item_id: UUID
    event_id: str
    decision: str
    artifact_id: UUID
    artifact_review_status: str
    applied: bool
    idempotent: bool


def _record(
    session: Session,
    *,
    item: IPReviewQueueItem,
    event_id: str,
    decision: str,
    comment: str | None,
    payload_sha256: str,
    applied: bool,
    result_status: str,
) -> IPReviewCallback:
    record = IPReviewCallback(
        org_id=item.org_id,
        site_id=item.site_id,
        review_item_id=item.id,
        event_id=event_id,
        decision=decision,
        comment=comment,
        payload_sha256=payload_sha256,
        signature_verified=True,
        applied=applied,
        result_status=result_status,
        created_by=None,
    )
    session.add(record)
    session.flush()
    return record


def process_callback(
    session: Session,
    *,
    org_id: UUID,
    review_item_id: UUID,
    event_id: str,
    decision: str,
    comment: str | None,
    payload_sha256: str,
) -> CallbackOutcome:
    item = session.execute(
        select(IPReviewQueueItem)
        .where(
            IPReviewQueueItem.id == review_item_id,
            IPReviewQueueItem.org_id == org_id,
            IPReviewQueueItem.deleted_at.is_(None),
        )
        .with_for_update()
    ).scalar_one_or_none()
    if item is None:
        raise ApiError(404, "review_item_not_found", "review item not found")

    artifact = session.get(IPArtifact, item.artifact_id)
    if artifact is None:
        raise ApiError(404, "artifact_not_found", "artifact not found")

    def outcome(applied: bool, idempotent: bool) -> CallbackOutcome:
        return CallbackOutcome(
            review_item_id=item.id,
            event_id=event_id,
            decision=decision,
            artifact_id=artifact.id,
            artifact_review_status=artifact.review_status,
            applied=applied,
            idempotent=idempotent,
        )

    existing = session.execute(
        select(IPReviewCallback).where(IPReviewCallback.event_id == event_id)
    ).scalar_one_or_none()
    if existing is not None:
        return outcome(applied=False, idempotent=True)

    if item.status != "pending":
        if item.status == decision:
            _record(
                session,
                item=item,
                event_id=event_id,
                decision=decision,
                comment=comment,
                payload_sha256=payload_sha256,
                applied=False,
                result_status="duplicate_decision",
            )
            return outcome(applied=False, idempotent=True)
        raise ApiError(409, "review_item_already_decided", "review item already decided differently")

    try:
        with session.begin_nested():
            _record(
                session,
                item=item,
                event_id=event_id,
                decision=decision,
                comment=comment,
                payload_sha256=payload_sha256,
                applied=True,
                result_status="applied",
            )
    except IntegrityError:
        # A concurrent worker recorded the same event_id first.
        return outcome(applied=False, idempotent=True)

    now = utcnow()
    item.status = decision
    item.decision_comment = comment
    item.decided_at = now
    artifact.review_status = decision
    artifact.review_comment = comment
    artifact.reviewed_at = now
    session.flush()
    return outcome(applied=True, idempotent=False)
