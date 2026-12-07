from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Body, Depends
from sqlalchemy.orm import Session

from app.api.deps import SessionDep, TenantDep
from app.models import IPArtifact
from app.schemas import ArtifactOut, PublishDraftOut, RegenerateRequest
from app.services.export import confirm_guest, export_publish_draft
from app.services.pipeline import get_artifact, push_artifact_to_review, regenerate_artifact
from app.tenant import TenantContext

router = APIRouter(prefix="/api/ip/artifacts", tags=["ip-artifacts"])


@router.get("/{artifact_id}", response_model=ArtifactOut)
def read_artifact(
    artifact_id: UUID,
    session: Session = SessionDep,
    tenant: TenantContext = TenantDep,
) -> IPArtifact:
    return get_artifact(session, artifact_id, tenant.org_id)


@router.post("/{artifact_id}/push-review", response_model=ArtifactOut)
def push_review(
    artifact_id: UUID,
    session: Session = SessionDep,
    tenant: TenantContext = TenantDep,
) -> IPArtifact:
    artifact = get_artifact(session, artifact_id, tenant.org_id)
    push_artifact_to_review(session, artifact)
    session.commit()
    return artifact


@router.post("/{artifact_id}/regenerate", response_model=ArtifactOut)
def regenerate(
    artifact_id: UUID,
    payload: RegenerateRequest | None = Body(default=None),
    session: Session = SessionDep,
    tenant: TenantContext = TenantDep,
) -> IPArtifact:
    artifact = get_artifact(session, artifact_id, tenant.org_id)
    new_artifact = regenerate_artifact(
        session,
        artifact,
        prompt_version=payload.prompt_version if payload else None,
        actor_id=tenant.actor_id,
    )
    session.commit()
    return new_artifact


@router.post("/{artifact_id}/guest-confirm", response_model=ArtifactOut)
def guest_confirm(
    artifact_id: UUID,
    session: Session = SessionDep,
    tenant: TenantContext = TenantDep,
) -> IPArtifact:
    artifact = get_artifact(session, artifact_id, tenant.org_id)
    confirm_guest(session, artifact)
    session.commit()
    return artifact


@router.post("/{artifact_id}/export", response_model=PublishDraftOut)
def export_artifact(
    artifact_id: UUID,
    session: Session = SessionDep,
    tenant: TenantContext = TenantDep,
):
    artifact = get_artifact(session, artifact_id, tenant.org_id)
    draft = export_publish_draft(session, artifact, actor_id=tenant.actor_id)
    session.commit()
    return draft
