from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import artifacts, callbacks, projects, reports
from app.errors import ApiError


def api_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message}},
    )


def create_app() -> FastAPI:
    app = FastAPI(
        title="IP content assistant - review queue integration",
        version="1.0.0",
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/ip/openapi.json",
    )
    app.add_exception_handler(ApiError, api_error_handler)
    app.include_router(projects.router)
    app.include_router(artifacts.router)
    app.include_router(callbacks.router)
    app.include_router(reports.router)

    @app.get("/healthz", tags=["ops"])
    def healthz() -> dict[str, str]:
        return {"status": "ok", "module": "ip_content_assistant"}

    return app


app = create_app()
