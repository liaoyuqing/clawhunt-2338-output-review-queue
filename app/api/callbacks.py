from __future__ import annotations

from fastapi import APIRouter, Header
from sqlalchemy.orm import Session

from app.api.deps import RawBodyDep, SessionDep, TenantDep
from app.config import get_settings
from app.errors import ApiError
from app.schemas import ReviewCallbackIn, ReviewCallbackOut
from app.security import SignatureError, sha256_hex, verify_callback_signature
from app.services.callbacks import process_callback
from app.tenant import TenantContext

router = APIRouter(prefix="/api/ip", tags=["ip-callbacks"])


@router.post("/review-callbacks", response_model=ReviewCallbackOut)
def review_callback(
    raw: bytes = RawBodyDep,
    signature: str | None = Header(default=None, alias="X-IP-Signature"),
    timestamp: str | None = Header(default=None, alias="X-IP-Timestamp"),
    session: Session = SessionDep,
    tenant: TenantContext = TenantDep,
) -> ReviewCallbackOut:
    settings = get_settings()
    try:
        verify_callback_signature(
            secret=settings.callback_secret,
            body=raw,
            timestamp_header=timestamp,
            signature_header=signature,
            tolerance_seconds=settings.callback_tolerance_seconds,
        )
    except SignatureError as exc:
        raise ApiError(401, exc.code, exc.message) from exc

    payload = ReviewCallbackIn.model_validate_json(raw)
    outcome = process_callback(
        session,
        org_id=tenant.org_id,
        review_item_id=payload.review_item_id,
        event_id=payload.event_id,
        decision=payload.decision,
        comment=payload.comment,
        payload_sha256=sha256_hex(raw),
    )
    session.commit()
    return ReviewCallbackOut(
        review_item_id=outcome.review_item_id,
        event_id=outcome.event_id,
        decision=outcome.decision,
        artifact_id=outcome.artifact_id,
        artifact_review_status=outcome.artifact_review_status,
        applied=outcome.applied,
        idempotent=outcome.idempotent,
    )
