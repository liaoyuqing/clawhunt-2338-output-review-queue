from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import ApiError
from app.models import IPArtifact, IPPublishDraft
from app.services.generation import render_publish_markdown
from app.services.pipeline import utcnow


def confirm_guest(session: Session, artifact: IPArtifact) -> IPArtifact:
    if artifact.review_status != "approved":
        raise ApiError(
            409,
            "artifact_not_approved",
            "guest confirmation is only possible after the review item is approved",
        )
    if artifact.guest_confirmed_at is None:
        artifact.guest_confirmed_at = utcnow()
        session.flush()
    return artifact


def export_publish_draft(
    session: Session,
    artifact: IPArtifact,
    *,
    actor_id: UUID | None,
) -> IPPublishDraft:
    # The only export path in this module: approved AND guest-confirmed, and the
    # result stays a local draft that is returned to the caller, never sent out.
    if artifact.review_status != "approved":
        raise ApiError(409, "artifact_not_approved", "only approved artifacts can be exported")
    if artifact.guest_confirmed_at is None:
        raise ApiError(
            409,
            "guest_not_confirmed",
            "the guest must confirm the approved artifact before export",
        )

    existing = session.execute(
        select(IPPublishDraft).where(
            IPPublishDraft.artifact_id == artifact.id,
            IPPublishDraft.artifact_version == artifact.version,
            IPPublishDraft.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    body = render_publish_markdown(artifact.artifact_type, artifact.content, artifact.title)
    draft = IPPublishDraft(
        org_id=artifact.org_id,
        site_id=artifact.site_id,
        artifact_id=artifact.id,
        artifact_version=artifact.version,
        body_markdown=body,
        created_by=actor_id,
    )
    try:
        with session.begin_nested():
            session.add(draft)
            session.flush()
    except IntegrityError:
        draft = session.execute(
            select(IPPublishDraft).where(
                IPPublishDraft.artifact_id == artifact.id,
                IPPublishDraft.artifact_version == artifact.version,
            )
        ).scalar_one()
        return draft
    artifact.exported_at = utcnow()
    session.flush()
    return draft
