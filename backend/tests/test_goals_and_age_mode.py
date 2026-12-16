from __future__ import annotations

from fastapi.testclient import TestClient

from app.time_utils import hk_today
from tests.conftest import auth_headers, login_mp


def test_age_mode_blocks_goals_for_unconfirmed_and_minor(client: TestClient):
    user = login_mp(client, "age_user")
    headers = auth_headers(user["session_token"])

    # Default unconfirmed -> goals disabled & blocked
    goals_bundle = client.get("/api/v1/goals", headers=headers).json()
    assert goals_bundle["goals_enabled"] is False
    assert goals_bundle["active_goal"] is None

    assert (
        client.post("/api/v1/goals", json={"target_weight_kg": "58.0"}, headers=headers).status_code
        == 403
    )

    # Declare minor -> still blocked
    assert (
        client.patch("/api/v1/me", json={"age_mode": "minor"}, headers=headers).status_code == 200
    )
    assert (
        client.post("/api/v1/goals", json={"target_weight_kg": "58.0"}, headers=headers).status_code
        == 403
    )
    stats = client.get("/api/v1/statistics", headers=headers).json()
    assert stats["goals_enabled"] is False
    assert stats["active_goal"] is None


def test_adult_goal_lifecycle_preserves_history_and_entries(client: TestClient):
    user = login_mp(client, "adult_goal_user")
    headers = auth_headers(user["session_token"])
    today_str = hk_today().isoformat()

    assert (
        client.patch("/api/v1/me", json={"age_mode": "adult"}, headers=headers).status_code == 200
    )

    # Save a daily entry first to verify goal cancel never deletes entries
    assert (
        client.put(
            f"/api/v1/entries/{today_str}",
            json={"weight_kg": "68.0"},
            headers=headers,
        ).status_code
        == 200
    )

    # Create goal (no target_date required)
    g1 = client.post(
        "/api/v1/goals",
        json={"target_weight_kg": "64.0", "note": "慢慢调整作息"},
        headers=headers,
    )
    assert g1.status_code == 201
    goal1 = g1.json()
    assert goal1["status"] == "active"
    assert goal1["target_date"] is None

    # Adjust goal -> creates new record superseding old one
    g2 = client.post(
        f"/api/v1/goals/{goal1['id']}/adjust",
        json={"expected_version": 1, "target_weight_kg": "63.5", "note": "微调参考"},
        headers=headers,
    )
    assert g2.status_code == 200
    goal2 = g2.json()
    assert goal2["previous_goal_id"] == goal1["id"]
    assert goal2["target_weight_kg"] == "63.5"

    # Pause -> Resume -> Cancel
    paused = client.post(
        f"/api/v1/goals/{goal2['id']}/pause",
        json={"expected_version": 1},
        headers=headers,
    )
    assert paused.status_code == 200
    assert paused.json()["status"] == "paused"
    assert paused.json()["version"] == 2

    # Stale version conflict on resume
    assert (
        client.post(
            f"/api/v1/goals/{goal2['id']}/resume",
            json={"expected_version": 1},
            headers=headers,
        ).status_code
        == 409
    )

    resumed = client.post(
        f"/api/v1/goals/{goal2['id']}/resume",
        json={"expected_version": 2},
        headers=headers,
    )
    assert resumed.status_code == 200
    assert resumed.json()["status"] == "active"
    assert resumed.json()["version"] == 3

    cancelled = client.post(
        f"/api/v1/goals/{goal2['id']}/cancel",
        json={"expected_version": 3},
        headers=headers,
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    # Full history retained and daily entry untouched
    bundle = client.get("/api/v1/goals", headers=headers).json()
    assert bundle["active_goal"] is None
    assert len(bundle["history"]) == 2
    assert {h["status"] for h in bundle["history"]} == {"superseded", "cancelled"}
    assert client.get(f"/api/v1/entries/{today_str}", headers=headers).status_code == 200
