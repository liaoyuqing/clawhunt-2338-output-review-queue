from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class RoutePolicy:
    purpose: str
    external_send: bool = False
    guards: tuple[str, ...] = field(default_factory=tuple)


# Every route of this module must be listed here. The inventory script fails
# when a route is missing, when a policy entry claims an external send, or
# when a path hits one of the outbound deny tokens below.
ROUTE_POLICY: dict[str, RoutePolicy] = {
    "GET /healthz": RoutePolicy("liveness probe"),
    "GET /api/ip/openapi.json": RoutePolicy("OpenAPI schema for the module"),
    "POST /api/ip/projects": RoutePolicy("create a fictional IP project"),
    "GET /api/ip/projects/{project_id}": RoutePolicy("read a project"),
    "GET /api/ip/projects/{project_id}/review-items": RoutePolicy(
        "list stub review-queue items of a project"
    ),
    "POST /api/ip/projects/{project_id}/pipeline-runs": RoutePolicy(
        "run generate -> sensitive scan -> push_review"
    ),
    "GET /api/ip/pipeline-runs/{run_id}": RoutePolicy("read one pipeline run"),
    "GET /api/ip/artifacts/{artifact_id}": RoutePolicy("read one artifact"),
    "POST /api/ip/artifacts/{artifact_id}/push-review": RoutePolicy(
        "push a draft artifact into the L1 review queue"
    ),
    "POST /api/ip/artifacts/{artifact_id}/regenerate": RoutePolicy(
        "regenerate a rejected artifact as a new draft version"
    ),
    "POST /api/ip/artifacts/{artifact_id}/guest-confirm": RoutePolicy(
        "record guest confirmation for an approved artifact"
    ),
    "POST /api/ip/artifacts/{artifact_id}/export": RoutePolicy(
        "build a local publish draft for approved and guest-confirmed artifacts",
        external_send=False,
        guards=("approved", "guest_confirmed"),
    ),
    "POST /api/ip/review-callbacks": RoutePolicy(
        "receive signed approved/rejected callbacks from the review queue"
    ),
    "GET /api/ip/adoption-rates": RoutePolicy("adoption rate per artifact type"),
}

DENY_PATH_TOKENS = ("publish", "send", "notify", "dispatch", "share", "upload", "deliver", "webhook")

# Modules that would let this service push content to the outside world.
OUTBOUND_CODE_PATTERNS = (
    r"\bhttpx\b",
    r"\brequests\.(get|post|put|patch|delete)\b",
    r"\baiohttp\b",
    r"\burllib\.request\b",
    r"\bsmtplib\b",
    r"\bboto3\b",
    r"\bparamiko\b",
)
