from __future__ import annotations

from tests.support import db_scalar

EXPECTED_FLAGS = {
    "chapter": 1,
    "episode_intro": 0,
    "quote_candidates": 2,
    "clip_script": 1,
}


def test_pipeline_creates_one_l1_item_for_each_of_four_types(client, project):
    response = client.post(
        f"/api/ip/projects/{project['id']}/pipeline-runs",
        json={"prompt_version": "pv-demo-001"},
    )
    assert response.status_code == 201, response.text
    run = response.json()
    assert run["status"] == "succeeded"
    assert run["artifact_count"] == 4
    assert run["review_item_count"] == 4
    assert run["steps"][2] == {
        "step": "push_review",
        "status": "succeeded",
        "level": "L1",
        "review_item_count": 4,
    }

    artifacts = {item["artifact_type"]: item for item in run["artifacts"]}
    assert set(artifacts) == set(EXPECTED_FLAGS)

    items_response = client.get(f"/api/ip/projects/{project['id']}/review-items")
    assert items_response.status_code == 200, items_response.text
    items = items_response.json()
    assert len(items) == 4
    by_type = {item["artifact_type"]: item for item in items}
    assert set(by_type) == set(EXPECTED_FLAGS)

    for artifact_type, flags in EXPECTED_FLAGS.items():
        item = by_type[artifact_type]
        artifact = artifacts[artifact_type]
        assert item["level"] == "L1"
        assert item["status"] == "pending"
        assert item["artifact_version"] == 1
        assert item["prompt_version"] == "pv-demo-001"
        assert item["sensitive_flag_count"] == flags
        assert item["project_id"] == project["id"]
        assert artifact["review_status"] == "in_review"
        assert artifact["review_item_id"] == item["id"]
        assert artifact["sensitive_flag_count"] == flags

    assert db_scalar("select count(*) from ip_review_queue_items where level = 'L1'") == 4
    assert db_scalar("select count(*) from ip_artifacts where review_status = 'in_review'") == 4


def test_second_pipeline_run_bumps_versions(client, project, pipeline):
    response = client.post(
        f"/api/ip/projects/{project['id']}/pipeline-runs",
        json={"prompt_version": "pv-demo-002"},
    )
    assert response.status_code == 201, response.text
    run = response.json()
    assert {item["version"] for item in run["artifacts"]} == {2}
    assert {item["prompt_version"] for item in run["artifacts"]} == {"pv-demo-002"}

    items = client.get(f"/api/ip/projects/{project['id']}/review-items").json()
    assert len(items) == 8
    assert sorted({item["artifact_version"] for item in items}) == [1, 2]


def test_push_review_is_idempotent_for_existing_item(client, pipeline):
    artifact = pipeline["artifacts"][0]
    response = client.post(f"/api/ip/artifacts/{artifact['id']}/push-review")
    assert response.status_code == 200, response.text
    assert response.json()["review_item_id"] == artifact["review_item_id"]
    assert db_scalar("select count(*) from ip_review_queue_items") == 4


def test_pipeline_rejects_unknown_type(client, project):
    response = client.post(
        f"/api/ip/projects/{project['id']}/pipeline-runs",
        json={"prompt_version": "pv-demo-001", "artifact_types": ["chapter", "podcast"]},
    )
    assert response.status_code == 422
    assert db_scalar("select count(*) from ip_pipeline_runs") == 0
