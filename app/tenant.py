from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from fastapi import Header

from app.config import get_settings


@dataclass(frozen=True)
class TenantContext:
    org_id: UUID
    site_id: UUID
    actor_id: UUID


def get_tenant(
    x_org_id: UUID | None = Header(default=None, alias="X-Org-Id"),
    x_site_id: UUID | None = Header(default=None, alias="X-Site-Id"),
    x_actor_id: UUID | None = Header(default=None, alias="X-Actor-Id"),
) -> TenantContext:
    # In production the gateway injects these headers after authentication;
    # the demo fallbacks keep the module runnable without the platform shell.
    settings = get_settings()
    return TenantContext(
        org_id=x_org_id or settings.default_org_id,
        site_id=x_site_id or settings.default_site_id,
        actor_id=x_actor_id or settings.default_actor_id,
    )
