from __future__ import annotations

from tests.support import post_callback


def approve(client, item, *, event_id="evt-export-1", comment="复核通过"):
    response = post_callback(
        client,
        {
            "review_item_id": item["id"],
            "event_id": event_id,
            "decision": "approved",
            "comment": comment,
        },
    )
    assert response.status_code == 200, response.text
    return response


def test_export_before_approval_is_blocked(client, artifact_and_item):
    artifact, _ = artifact_and_item
    response = client.post(f"/api/ip/artifacts/{artifact['id']}/export")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "artifact_not_approved"


def test_guest_confirm_before_approval_is_blocked(client, artifact_and_item):
    artifact, _ = artifact_and_item
    response = client.post(f"/api/ip/artifacts/{artifact['id']}/guest-confirm")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "artifact_not_approved"


def test_approved_but_not_confirmed_cannot_be_exported(client, artifact_and_item):
    artifact, item = artifact_and_item
    approve(client, item)
    response = client.post(f"/api/ip/artifacts/{artifact['id']}/export")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "guest_not_confirmed"


def test_approved_and_confirmed_exports_local_publish_draft(client, artifact_and_item):
    artifact, item = artifact_and_item
    approve(client, item)

    confirmed = client.post(f"/api/ip/artifacts/{artifact['id']}/guest-confirm")
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["guest_confirmed_at"] is not None

    exported = client.post(f"/api/ip/artifacts/{artifact['id']}/export")
    assert exported.status_code == 200, exported.text
    draft = exported.json()
    assert draft["artifact_id"] == artifact["id"]
    assert draft["artifact_version"] == artifact["version"]
    assert artifact["title"] in draft["body_markdown"]

    second = client.post(f"/api/ip/artifacts/{artifact['id']}/export")
    assert second.status_code == 200
    assert second.json()["id"] == draft["id"]

    stored = client.get(f"/api/ip/artifacts/{artifact['id']}").json()
    assert stored["exported_at"] is not None


def test_rejected_artifact_can_be_regenerated_as_new_draft(client, pipeline, project):
    artifact = next(item for item in pipeline["artifacts"] if item["artifact_type"] == "clip_script")
    item = next(entry for entry in pipeline["review_items"] if entry["artifact_id"] == artifact["id"])
    comment = "第 2 个镜头涉及嘉宾联系方式，请替换后再送审"
    rejected = post_callback(
        client,
        {
            "review_item_id": item["id"],
            "event_id": "evt-regen-1",
            "decision": "rejected",
            "comment": comment,
        },
    )
    assert rejected.status_code == 200, rejected.text

    regenerated = client.post(
        f"/api/ip/artifacts/{artifact['id']}/regenerate",
        json={"prompt_version": "pv-demo-002"},
    )
    assert regenerated.status_code == 200, regenerated.text
    new_artifact = regenerated.json()
    assert new_artifact["version"] == artifact["version"] + 1
    assert new_artifact["review_status"] == "draft"
    assert new_artifact["review_item_id"] is None
    assert new_artifact["prompt_version"] == "pv-demo-002"

    old = client.get(f"/api/ip/artifacts/{artifact['id']}").json()
    assert old["review_status"] == "rejected"
    assert old["review_comment"] == comment

    pushed = client.post(f"/api/ip/artifacts/{new_artifact['id']}/push-review")
    assert pushed.status_code == 200, pushed.text
    assert pushed.json()["review_status"] == "in_review"

    items = client.get(f"/api/ip/projects/{project['id']}/review-items").json()
    versions = sorted(
        entry["artifact_version"] for entry in items if entry["artifact_type"] == "clip_script"
    )
    assert versions == [1, 2]


def test_regenerate_requires_rejected_status(client, pipeline):
    artifact = pipeline["artifacts"][0]
    response = client.post(f"/api/ip/artifacts/{artifact['id']}/regenerate", json={})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "artifact_not_rejected"


def test_regenerate_after_approval_is_blocked(client, artifact_and_item):
    artifact, item = artifact_and_item
    approve(client, item, event_id="evt-export-2")
    response = client.post(f"/api/ip/artifacts/{artifact['id']}/regenerate", json={})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "artifact_not_rejected"
