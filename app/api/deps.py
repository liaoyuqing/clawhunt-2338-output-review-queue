from __future__ import annotations

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.db import get_session
from app.tenant import TenantContext, get_tenant


async def raw_body(request: Request) -> bytes:
    return await request.body()


SessionDep = Depends(get_session)
TenantDep = Depends(get_tenant)
RawBodyDep = Depends(raw_body)

__all__ = ["SessionDep", "TenantDep", "RawBodyDep", "Session", "TenantContext"]
