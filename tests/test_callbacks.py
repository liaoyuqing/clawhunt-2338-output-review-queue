from __future__ import annotations

import threading
from uuid import UUID

from sqlalchemy import text

from app.db import get_session_factory
from app.services.callbacks import process_callback
from tests.support import CALLBACK_SECRET, db_scalar, post_callback, signed_callback


def payload(item, *, decision="approved", comment="内容符合复核要求", event_id="evt-demo-0001"):
    return {
        "review_item_id": item["id"],
        "event_id": event_id,
        "decision": decision,
        "comment": comment,
    }


def test_bad_signature_returns_401_and_changes_nothing(client, artifact_and_item):
    artifact, item = artifact_and_item
    response = post_callback(client, payload(item), secret="not-the-shared-secret")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_signature"
    assert client.get(f"/api/ip/artifacts/{artifact['id']}").json()["review_status"] == "in_review"
    assert db_scalar("select count(*) from ip_review_callbacks") == 0


def test_missing_signature_returns_401(client, artifact_and_item):
    _, item = artifact_and_item
    response = client.post(
        "/api/ip/review-callbacks",
        json=payload(item),
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "missing_signature"


def test_stale_timestamp_returns_401(client, artifact_and_item):
    _, item = artifact_and_item
    response = post_callback(client, payload(item), timestamp=1_600_000_000)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "timestamp_out_of_tolerance"


def test_approved_callback_writes_status_and_comment(client, artifact_and_item):
    artifact, item = artifact_and_item
    response = post_callback(client, payload(item))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["applied"] is True
    assert body["idempotent"] is False
    assert body["artifact_review_status"] == "approved"

    updated = client.get(f"/api/ip/artifacts/{artifact['id']}").json()
    assert updated["review_status"] == "approved"
    assert updated["review_comment"] == "内容符合复核要求"
    assert updated["reviewed_at"] is not None


def test_rejected_callback_keeps_comment_for_regeneration(client, pipeline, project):
    artifact = next(item for item in pipeline["artifacts"] if item["artifact_type"] == "chapter")
    item = next(entry for entry in pipeline["review_items"] if entry["artifact_id"] == artifact["id"])
    comment = "第 2 段涉及未公开的合作细节，请改写后再送审"
    response = post_callback(client, payload(item, decision="rejected", comment=comment))
    assert response.status_code == 200, response.text

    updated = client.get(f"/api/ip/artifacts/{artifact['id']}").json()
    assert updated["review_status"] == "rejected"
    assert updated["review_comment"] == comment

    items = client.get(f"/api/ip/projects/{project['id']}/review-items").json()
    stored = next(entry for entry in items if entry["id"] == item["id"])
    assert stored["status"] == "rejected"
    assert stored["decision_comment"] == comment
    assert stored["decided_at"] is not None


def test_duplicate_event_id_is_idempotent(client, artifact_and_item):
    artifact, item = artifact_and_item
    first = post_callback(client, payload(item, event_id="evt-demo-dup-1"))
    assert first.status_code == 200 and first.json()["applied"] is True
    reviewed_at = client.get(f"/api/ip/artifacts/{artifact['id']}").json()["reviewed_at"]

    second = post_callback(client, payload(item, event_id="evt-demo-dup-1"))
    assert second.status_code == 200, second.text
    body = second.json()
    assert body["applied"] is False
    assert body["idempotent"] is True
    assert body["artifact_review_status"] == "approved"
    assert db_scalar("select count(*) from ip_review_callbacks") == 1
    again = client.get(f"/api/ip/artifacts/{artifact['id']}").json()
    assert again["reviewed_at"] == reviewed_at


def test_same_decision_with_new_event_id_is_noop(client, artifact_and_item):
    _, item = artifact_and_item
    assert post_callback(client, payload(item, event_id="evt-demo-a")).status_code == 200
    response = post_callback(client, payload(item, event_id="evt-demo-b"))
    assert response.status_code == 200, response.text
    assert response.json()["applied"] is False
    assert response.json()["idempotent"] is True
    assert db_scalar("select count(*) from ip_review_callbacks") == 2
    assert db_scalar("select count(*) from ip_review_callbacks where applied") == 1


def test_conflicting_decision_returns_409(client, artifact_and_item):
    artifact, item = artifact_and_item
    assert post_callback(client, payload(item, event_id="evt-demo-c")).status_code == 200
    response = post_callback(
        client,
        payload(item, decision="rejected", comment="改判", event_id="evt-demo-d"),
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "review_item_already_decided"
    assert client.get(f"/api/ip/artifacts/{artifact['id']}").json()["review_status"] == "approved"
    assert db_scalar("select count(*) from ip_review_callbacks") == 1


def test_concurrent_duplicate_callbacks_apply_once(pipeline):
    artifact = pipeline["artifacts"][0]
    item = next(entry for entry in pipeline["review_items"] if entry["artifact_id"] == artifact["id"])
    org_id = UUID(item["org_id"])
    review_item_id = UUID(item["id"])
    barrier = threading.Barrier(2)
    outcomes = []
    errors = []

    def worker() -> None:
        session = get_session_factory()()
        try:
            barrier.wait(timeout=10)
            outcome = process_callback(
                session,
                org_id=org_id,
                review_item_id=review_item_id,
                event_id="evt-demo-concurrent",
                decision="approved",
                comment="并发重复回调",
                payload_sha256="0" * 64,
            )
            session.commit()
            outcomes.append(outcome)
        except Exception as exc:  # pragma: no cover - surfaced through errors
            session.rollback()
            errors.append(exc)
        finally:
            session.close()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    assert not errors, errors
    assert len(outcomes) == 2
    assert sorted(outcome.applied for outcome in outcomes) == [False, True]
    assert db_scalar("select count(*) from ip_review_callbacks") == 1
    assert db_scalar("select count(*) from ip_review_callbacks where applied") == 1
    with get_session_factory()() as session:
        status = session.execute(
            text("select review_status from ip_artifacts where id = :id"),
            {"id": artifact["id"]},
        ).scalar_one()
        item_status = session.execute(
            text("select status from ip_review_queue_items where id = :id"),
            {"id": item["id"]},
        ).scalar_one()
    assert status == "approved"
    assert item_status == "approved"


def test_unknown_review_item_returns_404(client):
    body, headers = signed_callback(
        {
            "review_item_id": "00000000-0000-4000-8000-000000000000",
            "event_id": "evt-demo-missing",
            "decision": "approved",
            "comment": "ok",
        }
    )
    response = client.post("/api/ip/review-callbacks", content=body, headers=headers)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "review_item_not_found"
