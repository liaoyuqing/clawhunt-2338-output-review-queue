from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("IP_REVIEW_CALLBACK_SECRET", "demo-hmac-secret-for-tests")
os.environ.setdefault("IP_REVIEW_CALLBACK_TOLERANCE_SECONDS", "300")

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
if not TEST_DATABASE_URL:
    raise RuntimeError("TEST_DATABASE_URL must point at a disposable PostgreSQL 16 database")
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import get_engine  # noqa: E402
from app.main import app  # noqa: E402

PROJECT_PAYLOAD = {
    "name": "会员空间内容实验项目（虚构）",
    "guest_display_name": "林示例",
}


@pytest.fixture(scope="session", autouse=True)
def migrated_schema():
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    command.upgrade(config, "head")
    yield


@pytest.fixture(autouse=True)
def clean_database(migrated_schema):
    with get_engine().begin() as connection:
        connection.execute(
            text(
                "TRUNCATE TABLE ip_review_callbacks, ip_publish_drafts, "
                "ip_review_queue_items, ip_artifacts, ip_pipeline_runs, ip_projects CASCADE"
            )
        )
    yield


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def project(client):
    response = client.post("/api/ip/projects", json=PROJECT_PAYLOAD)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture()
def pipeline(client, project):
    response = client.post(
        f"/api/ip/projects/{project['id']}/pipeline-runs",
        json={"prompt_version": "pv-demo-001"},
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture()
def artifact_and_item(pipeline):
    items_by_artifact = {item["artifact_id"]: item for item in pipeline["review_items"]}
    artifact = pipeline["artifacts"][0]
    return artifact, items_by_artifact[artifact["id"]]
