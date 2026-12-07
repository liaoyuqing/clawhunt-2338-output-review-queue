from __future__ import annotations

from tests.support import post_callback


def _decide(client, item, decision, event_id):
    response = post_callback(
        client,
        {
            "review_item_id": item["id"],
            "event_id": event_id,
            "decision": decision,
            "comment": "采纳率统计用例",
        },
    )
    assert response.status_code == 200, response.text


def test_adoption_rate_per_artifact_type(client, pipeline, project):
    items = {item["artifact_type"]: item for item in pipeline["review_items"]}
    _decide(client, items["chapter"], "approved", "evt-adopt-1")
    _decide(client, items["quote_candidates"], "approved", "evt-adopt-2")
    _decide(client, items["clip_script"], "rejected", "evt-adopt-3")

    response = client.get(f"/api/ip/adoption-rates?project_id={project['id']}")
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["denominator"] == "reviewed_artifacts(approved+rejected)"
    rows = {row["artifact_type"]: row for row in report["rows"]}
    assert set(rows) == {"chapter", "episode_intro", "quote_candidates", "clip_script"}

    assert rows["chapter"]["approved_count"] == 1
    assert rows["chapter"]["total_reviewed"] == 1
    assert rows["chapter"]["adoption_rate"] == 1.0

    assert rows["episode_intro"]["approved_count"] == 0
    assert rows["episode_intro"]["total_reviewed"] == 0
    assert rows["episode_intro"]["total_artifacts"] == 1
    assert rows["episode_intro"]["adoption_rate"] == 0.0

    assert rows["clip_script"]["rejected_count"] == 1
    assert rows["clip_script"]["adoption_rate"] == 0.0

    assert report["approved_count"] == 2
    assert report["rejected_count"] == 1
    assert report["total_reviewed"] == 3


def test_adoption_scope_is_tenant_scoped(client, pipeline):
    other_org = "99999999-9999-4999-8999-999999999999"
    response = client.get("/api/ip/adoption-rates", headers={"X-Org-Id": other_org})
    assert response.status_code == 200
    report = response.json()
    assert report["total_reviewed"] == 0
    assert all(row["total_artifacts"] == 0 for row in report["rows"])
