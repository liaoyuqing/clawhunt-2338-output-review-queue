from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import SessionDep, TenantDep
from app.api.pipeline_helpers import build_run_payload
from app.errors import ApiError
from app.models import IPProject, IPReviewQueueItem
from app.schemas import (
    ArtifactOut,
    PipelineRunOut,
    PipelineRunRequest,
    ProjectCreate,
    ProjectOut,
    ReviewItemOut,
)
from app.services.pipeline import get_project, run_pipeline
from app.tenant import TenantContext

router = APIRouter(prefix="/api/ip", tags=["ip-projects"])


@router.post("/projects", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    session: Session = SessionDep,
    tenant: TenantContext = TenantDep,
) -> IPProject:
    project = IPProject(
        org_id=tenant.org_id,
        site_id=tenant.site_id,
        name=payload.name,
        guest_display_name=payload.guest_display_name,
        created_by=tenant.actor_id,
    )
    session.add(project)
    session.commit()
    return project


@router.get("/projects/{project_id}", response_model=ProjectOut)
def read_project(
    project_id: UUID,
    session: Session = SessionDep,
    tenant: TenantContext = TenantDep,
) -> IPProject:
    return get_project(session, project_id, tenant.org_id)


@router.get("/projects/{project_id}/review-items", response_model=list[ReviewItemOut])
def list_review_items(
    project_id: UUID,
    session: Session = SessionDep,
    tenant: TenantContext = TenantDep,
) -> list[IPReviewQueueItem]:
    get_project(session, project_id, tenant.org_id)
    return list(
        session.execute(
            select(IPReviewQueueItem)
            .where(
                IPReviewQueueItem.project_id == project_id,
                IPReviewQueueItem.org_id == tenant.org_id,
                IPReviewQueueItem.deleted_at.is_(None),
            )
            .order_by(IPReviewQueueItem.created_at)
        )
        .scalars()
        .all()
    )


@router.post(
    "/projects/{project_id}/pipeline-runs",
    response_model=PipelineRunOut,
    status_code=status.HTTP_201_CREATED,
)
def create_pipeline_run(
    project_id: UUID,
    payload: PipelineRunRequest,
    session: Session = SessionDep,
    tenant: TenantContext = TenantDep,
) -> PipelineRunOut:
    project = get_project(session, project_id, tenant.org_id)
    run, _artifacts, _items = run_pipeline(
        session,
        project=project,
        prompt_version=payload.prompt_version,
        artifact_types=payload.artifact_types,
        actor_id=tenant.actor_id,
    )
    session.commit()
    return build_run_payload(session, run)


@router.get("/pipeline-runs/{run_id}", response_model=PipelineRunOut)
def read_pipeline_run(
    run_id: UUID,
    session: Session = SessionDep,
    tenant: TenantContext = TenantDep,
) -> PipelineRunOut:
    from app.models import IPPipelineRun

    run = session.execute(
        select(IPPipelineRun).where(
            IPPipelineRun.id == run_id,
            IPPipelineRun.org_id == tenant.org_id,
            IPPipelineRun.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if run is None:
        raise ApiError(404, "pipeline_run_not_found", "pipeline run not found")
    return build_run_payload(session, run)
