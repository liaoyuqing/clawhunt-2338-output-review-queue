from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import IPArtifact
from app.services.generation import ARTIFACT_TYPES
from app.services.pipeline import artifact_type_label


def adoption_report(
    session: Session,
    *,
    org_id: UUID,
    project_id: UUID | None = None,
) -> dict:
    conditions = [IPArtifact.org_id == org_id, IPArtifact.deleted_at.is_(None)]
    if project_id is not None:
        conditions.append(IPArtifact.project_id == project_id)
    rows = session.execute(
        select(
            IPArtifact.artifact_type,
            func.count().label("total"),
            func.count()
            .filter(IPArtifact.review_status == "approved")
            .label("approved"),
            func.count()
            .filter(IPArtifact.review_status == "rejected")
            .label("rejected"),
        )
        .where(*conditions)
        .group_by(IPArtifact.artifact_type)
    ).all()
    seen = {row.artifact_type: row for row in rows}

    result_rows = []
    approved_total = 0
    rejected_total = 0
    for artifact_type in ARTIFACT_TYPES:
        row = seen.get(artifact_type)
        approved = int(row.approved) if row else 0
        rejected = int(row.rejected) if row else 0
        total_artifacts = int(row.total) if row else 0
        reviewed = approved + rejected
        approved_total += approved
        rejected_total += rejected
        result_rows.append(
            {
                "artifact_type": artifact_type,
                "label": artifact_type_label(artifact_type),
                "approved_count": approved,
                "rejected_count": rejected,
                "total_reviewed": reviewed,
                "total_artifacts": total_artifacts,
                # Order specification: adoption rate = approved / all artifacts of this type.
                "adoption_rate": round(approved / total_artifacts, 4) if total_artifacts else 0.0,
                # Auxiliary metric kept for review throughput: approved / decided artifacts.
                "adoption_rate_reviewed": round(approved / reviewed, 3) if reviewed else 0.0,
            }
        )

    return {
        "org_id": org_id,
        "project_id": project_id,
        "denominator": "total_artifacts",
        "denominator_reviewed": "reviewed_artifacts(approved+rejected)",
        "rows": result_rows,
        "approved_count": approved_total,
        "rejected_count": rejected_total,
        "total_reviewed": approved_total + rejected_total,
    }
