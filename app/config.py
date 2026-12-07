from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from uuid import UUID


class ConfigurationError(RuntimeError):
    """Raised when a required environment variable is missing or invalid."""


# Fictional tenant identifiers used when no tenant headers are supplied.
DEMO_ORG_ID = UUID("11111111-1111-4111-8111-111111111111")
DEMO_SITE_ID = UUID("22222222-2222-4222-8222-222222222222")
DEMO_ACTOR_ID = UUID("33333333-3333-4333-8333-333333333333")


def _uuid_env(name: str, default: UUID) -> UUID:
    raw = os.environ.get(name)
    return UUID(raw) if raw else default


@dataclass(frozen=True)
class Settings:
    database_url: str
    callback_secret: str | None
    callback_tolerance_seconds: int
    review_queue_mode: str
    default_org_id: UUID
    default_site_id: UUID
    default_actor_id: UUID


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    database_url = os.environ.get("DATABASE_URL") or os.environ.get("TEST_DATABASE_URL")
    if not database_url:
        raise ConfigurationError("DATABASE_URL is not set")
    secret = os.environ.get("IP_REVIEW_CALLBACK_SECRET")
    tolerance_raw = os.environ.get("IP_REVIEW_CALLBACK_TOLERANCE_SECONDS", "300")
    try:
        tolerance = int(tolerance_raw)
    except ValueError as exc:
        raise ConfigurationError("IP_REVIEW_CALLBACK_TOLERANCE_SECONDS must be an integer") from exc
    if tolerance < 0:
        raise ConfigurationError("IP_REVIEW_CALLBACK_TOLERANCE_SECONDS must be >= 0")
    return Settings(
        database_url=database_url,
        callback_secret=secret,
        callback_tolerance_seconds=tolerance,
        review_queue_mode=os.environ.get("IP_REVIEW_QUEUE_MODE", "stub"),
        default_org_id=_uuid_env("IP_DEFAULT_ORG_ID", DEMO_ORG_ID),
        default_site_id=_uuid_env("IP_DEFAULT_SITE_ID", DEMO_SITE_ID),
        default_actor_id=_uuid_env("IP_DEFAULT_ACTOR_ID", DEMO_ACTOR_ID),
    )


def callback_secret_or_raise() -> str:
    secret = get_settings().callback_secret
    if not secret:
        raise ConfigurationError("IP_REVIEW_CALLBACK_SECRET is not set")
    return secret
