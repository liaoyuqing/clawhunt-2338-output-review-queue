from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import ApiError
from app.models import IPArtifact, IPPipelineRun, IPProject, IPReviewQueueItem
from app.services.generation import (
    ARTIFACT_TYPES,
    ARTIFACT_TYPE_LABELS,
    generate_content,
    scan_sensitive_flags,
)
from app.services.review_queue import (
    ReviewItemRequest,
    ReviewQueueClient,
    get_review_queue_client,
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def get_project(session: Session, project_id: UUID, org_id: UUID) -> IPProject:
    project = session.execute(
        select(IPProject).where(
            IPProject.id == project_id,
            IPProject.org_id == org_id,
            IPProject.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if project is None:
        raise ApiError(404, "project_not_found", "project not found")
    return project


def get_artifact(session: Session, artifact_id: UUID, org_id: UUID) -> IPArtifact:
    artifact = session.execute(
        select(IPArtifact).where(
            IPArtifact.id == artifact_id,
            IPArtifact.org_id == org_id,
            IPArtifact.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if artifact is None:
        raise ApiError(404, "artifact_not_found", "artifact not found")
    return artifact


def _next_version(session: Session, project_id: UUID, artifact_type: str) -> int:
    current = session.execute(
        select(func.max(IPArtifact.version)).where(
            IPArtifact.project_id == project_id,
            IPArtifact.artifact_type == artifact_type,
            IPArtifact.deleted_at.is_(None),
        )
    ).scalar()
    return int(current or 0) + 1


def push_artifact_to_review(
    session: Session,
    artifact: IPArtifact,
    *,
    queue_client: ReviewQueueClient | None = None,
) -> IPReviewQueueItem:
    if artifact.review_status == "in_review" and artifact.review_item_id is not None:
        existing = session.get(IPReviewQueueItem, artifact.review_item_id)
        if existing is not None:
            return existing
    if artifact.review_status != "draft":
        raise ApiError(409, "artifact_not_draft", "only draft artifacts can be pushed to review")
    client = queue_client or get_review_queue_client()
    item = client.create_item(
        session,
        ReviewItemRequest(
            org_id=artifact.org_id,
            site_id=artifact.site_id,
            project_id=artifact.project_id,
            artifact_id=artifact.id,
            artifact_type=artifact.artifact_type,
            artifact_version=artifact.version,
            sensitive_flag_count=artifact.sensitive_flag_count,
            prompt_version=artifact.prompt_version,
        ),
    )
    artifact.review_item_id = item.id
    artifact.review_status = "in_review"
    session.flush()
    return item


def run_pipeline(
    session: Session,
    *,
    project: IPProject,
    prompt_version: str,
    artifact_types: list[str] | None,
    actor_id: UUID | None,
    queue_client: ReviewQueueClient | None = None,
) -> tuple[IPPipelineRun, list[IPArtifact], list[IPReviewQueueItem]]:
    types = list(artifact_types or ARTIFACT_TYPES)
    unknown = [item for item in types if item not in ARTIFACT_TYPES]
    if unknown:
        raise ApiError(422, "unsupported_artifact_type", f"unsupported artifact types: {unknown}")
    if len(set(types)) != len(types):
        raise ApiError(422, "duplicate_artifact_type", "artifact types must be unique")

    # Serialise concurrent pipeline runs for one project: version numbers and
    # review-item creation must never race inside a single transaction.
    session.execute(select(IPProject).where(IPProject.id == project.id).with_for_update())

    run = IPPipelineRun(
        org_id=project.org_id,
        site_id=project.site_id,
        project_id=project.id,
        prompt_version=prompt_version,
        status="running",
        steps=[],
        created_by=actor_id,
    )
    session.add(run)
    session.flush()

    artifacts: list[IPArtifact] = []
    total_flags = 0
    for artifact_type in types:
        version = _next_version(session, project.id, artifact_type)
        title, content = generate_content(
            artifact_type,
            project.name,
            project.guest_display_name,
            version,
        )
        flags = scan_sensitive_flags(content)
        total_flags += flags
        artifact = IPArtifact(
            org_id=project.org_id,
            site_id=project.site_id,
            project_id=project.id,
            pipeline_run_id=run.id,
            artifact_type=artifact_type,
            version=version,
            title=title,
            content=content,
            prompt_version=prompt_version,
            sensitive_flag_count=flags,
            review_status="draft",
            created_by=actor_id,
        )
        session.add(artifact)
        session.flush()
        artifacts.append(artifact)

    steps = [
        {
            "step": "generate",
            "status": "succeeded",
            "artifact_count": len(artifacts),
        },
        {
            "step": "sensitive_scan",
            "status": "succeeded",
            "total_flags": total_flags,
            "flagged_artifacts": sum(1 for item in artifacts if item.sensitive_flag_count),
        },
    ]

    items: list[IPReviewQueueItem] = []
    for artifact in artifacts:
        items.append(push_artifact_to_review(session, artifact, queue_client=queue_client))
    steps.append(
        {
            "step": "push_review",
            "status": "succeeded",
            "level": "L1",
            "review_item_count": len(items),
        }
    )

    run.steps = steps
    run.artifact_count = len(artifacts)
    run.review_item_count = len(items)
    run.status = "succeeded"
    run.finished_at = utcnow()
    session.flush()
    return run, artifacts, items


def regenerate_artifact(
    session: Session,
    artifact: IPArtifact,
    *,
    prompt_version: str | None,
    actor_id: UUID | None,
) -> IPArtifact:
    if artifact.review_status != "rejected":
        raise ApiError(409, "artifact_not_rejected", "only rejected artifacts can be regenerated")
    project = session.get(IPProject, artifact.project_id)
    if project is None:
        raise ApiError(404, "project_not_found", "project not found")
    session.execute(select(IPProject).where(IPProject.id == project.id).with_for_update())
    version = _next_version(session, project.id, artifact.artifact_type)
    title, content = generate_content(
        artifact.artifact_type,
        project.name,
        project.guest_display_name,
        version,
    )
    new_artifact = IPArtifact(
        org_id=artifact.org_id,
        site_id=artifact.site_id,
        project_id=artifact.project_id,
        artifact_type=artifact.artifact_type,
        version=version,
        title=title,
        content=content,
        prompt_version=prompt_version or artifact.prompt_version,
        sensitive_flag_count=scan_sensitive_flags(content),
        review_status="draft",
        created_by=actor_id,
    )
    session.add(new_artifact)
    session.flush()
    return new_artifact


def artifact_type_label(artifact_type: str) -> str:
    return ARTIFACT_TYPE_LABELS.get(artifact_type, artifact_type)
