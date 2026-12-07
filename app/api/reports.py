from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter
from sqlalchemy.orm import Session

from app.api.deps import SessionDep, TenantDep
from app.schemas import AdoptionReport
from app.services.adoption import adoption_report
from app.services.pipeline import get_project
from app.tenant import TenantContext

router = APIRouter(prefix="/api/ip", tags=["ip-reports"])


@router.get("/adoption-rates", response_model=AdoptionReport)
def adoption_rates(
    project_id: UUID | None = None,
    session: Session = SessionDep,
    tenant: TenantContext = TenantDep,
) -> AdoptionReport:
    if project_id is not None:
        get_project(session, project_id, tenant.org_id)
    report = adoption_report(session, org_id=tenant.org_id, project_id=project_id)
    return AdoptionReport(**report)
