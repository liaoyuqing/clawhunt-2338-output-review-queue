from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import IPArtifact, IPPipelineRun, IPReviewQueueItem
from app.schemas import ArtifactOut, PipelineRunOut, ReviewItemOut
from app.services.generation import ARTIFACT_TYPES


def build_run_payload(session: Session, run: IPPipelineRun) -> PipelineRunOut:
    artifacts = list(
        session.execute(
            select(IPArtifact)
            .where(
                IPArtifact.pipeline_run_id == run.id,
                IPArtifact.deleted_at.is_(None),
            )
            .order_by(IPArtifact.created_at, IPArtifact.artifact_type)
        )
        .scalars()
        .all()
    )
    order = {name: index for index, name in enumerate(ARTIFACT_TYPES)}
    artifacts.sort(key=lambda item: order.get(item.artifact_type, 99))
    artifact_ids = [item.id for item in artifacts]
    items: list[IPReviewQueueItem] = []
    if artifact_ids:
        items = list(
            session.execute(
                select(IPReviewQueueItem)
                .where(
                    IPReviewQueueItem.artifact_id.in_(artifact_ids),
                    IPReviewQueueItem.deleted_at.is_(None),
                )
                .order_by(IPReviewQueueItem.created_at)
            )
            .scalars()
            .all()
        )
    return PipelineRunOut(
        id=run.id,
        org_id=run.org_id,
        site_id=run.site_id,
        project_id=run.project_id,
        prompt_version=run.prompt_version,
        status=run.status,
        artifact_count=run.artifact_count,
        review_item_count=run.review_item_count,
        steps=run.steps,
        created_at=run.created_at,
        finished_at=run.finished_at,
        artifacts=[ArtifactOut.model_validate(item) for item in artifacts],
        review_items=[ReviewItemOut.model_validate(item) for item in items],
    )
