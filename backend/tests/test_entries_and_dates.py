from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.time_utils import hk_today, validate_not_future_hk
from tests.conftest import auth_headers, login_mp


def test_hk_timezone_day_boundary():
    # 2026-12-16 16:30 UTC is 2026-12-17 00:30 Asia/Hong_Kong
    utc_instant = datetime(2026, 12, 16, 16, 30, tzinfo=UTC)
    assert hk_today(utc_instant).isoformat() == "2026-12-17"
    validate_not_future_hk(hk_today(utc_instant), now_utc=utc_instant)
    with pytest.raises(ValueError, match="未来日期"):
        validate_not_future_hk(hk_today(utc_instant) + timedelta(days=1), now_utc=utc_instant)


def test_entry_without_weight_and_habit_snapshot_preservation(client: TestClient):
    user = login_mp(client, "habit_user")
    headers = auth_headers(user["session_token"])

    habits = client.get("/api/v1/habits", headers=headers).json()
    assert len(habits) >= 5  # preset habits seeded

    custom = client.post("/api/v1/habits", json={"name": "散步20分钟"}, headers=headers).json()
    day = (hk_today() - timedelta(days=1)).isoformat()

    # Save without weight; unchecked habit should not be stored as zero/missed
    resp = client.put(
        f"/api/v1/entries/{day}",
        json={
            "weight_kg": None,
            "mood": "calm",
            "note": "今天没有称重，散步很舒服",
            "habits": [
                {"habit_definition_id": custom["id"], "completed": True},
                {"habit_definition_id": habits[0]["id"], "completed": False},
            ],
        },
        headers=headers,
    )
    assert resp.status_code == 200
    entry = resp.json()
    assert entry["weight_kg"] is None
    assert entry["weight_grams"] is None
    assert entry["version"] == 1
    assert len(entry["habits"]) == 1
    assert entry["habits"][0]["habit_name_snapshot"] == "散步20分钟"

    # Rename the custom habit; historical snapshot must preserve old name
    renamed = client.patch(
        f"/api/v1/habits/{custom['id']}",
        json={"name": "晚间慢走", "expected_version": 1},
        headers=headers,
    )
    assert renamed.status_code == 200
    fetched = client.get(f"/api/v1/entries/{day}", headers=headers).json()
    assert fetched["habits"][0]["habit_name_snapshot"] == "散步20分钟"


def test_weight_precision_validation_and_future_date_rejected(client: TestClient):
    user = login_mp(client, "weight_user")
    headers = auth_headers(user["session_token"])
    today_str = hk_today().isoformat()
    tomorrow_str = (hk_today() + timedelta(days=1)).isoformat()

    # Future date rejected
    assert (
        client.put(
            f"/api/v1/entries/{tomorrow_str}",
            json={"weight_kg": "60.0"},
            headers=headers,
        ).status_code
        == 422
    )

    # Invalid weights rejected
    bad_weights: list[object] = [
        "-55.0",
        "0",
        "19.9",
        "300.1",
        "62.55",
        "NaN",
        "Infinity",
        "abc",
        62.5,  # non-string float rejected
        True,
    ]
    for bad in bad_weights:
        r = client.put(
            f"/api/v1/entries/{today_str}",
            json={"weight_kg": bad},
            headers=headers,
        )
        assert r.status_code == 422, f"Expected 422 for weight={bad!r}, got {r.status_code}"

    # Valid fixed-point decimal string stored as integer grams
    ok = client.put(
        f"/api/v1/entries/{today_str}",
        json={"weight_kg": "62.3"},
        headers=headers,
    )
    assert ok.status_code == 200
    data = ok.json()
    assert data["weight_kg"] == "62.3"
    assert data["weight_grams"] == 62300


def test_entry_version_conflict_on_update_and_delete(client: TestClient):
    user = login_mp(client, "conflict_user")
    headers = auth_headers(user["session_token"])
    today_str = hk_today().isoformat()

    created = client.put(
        f"/api/v1/entries/{today_str}",
        json={"weight_kg": "65.0", "note": "v1"},
        headers=headers,
    ).json()
    assert created["version"] == 1

    # Submitting again without expected_version (or stale version) -> 409 with current record
    conflict_no_ver = client.put(
        f"/api/v1/entries/{today_str}",
        json={"weight_kg": "64.8"},
        headers=headers,
    )
    assert conflict_no_ver.status_code == 409
    body = conflict_no_ver.json()
    assert body["code"] == "VERSION_CONFLICT"
    assert body["current"]["version"] == 1
    assert body["current"]["weight_kg"] == "65.0"

    # Update with matching version -> v2
    updated = client.put(
        f"/api/v1/entries/{today_str}",
        json={"weight_kg": "64.8", "expected_version": 1},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["version"] == 2

    # Delete with stale version -> 409
    del_conflict = client.delete(f"/api/v1/entries/{today_str}?expected_version=1", headers=headers)
    assert del_conflict.status_code == 409
    assert del_conflict.json()["current"]["version"] == 2

    # Delete with current version -> 200
    del_ok = client.delete(f"/api/v1/entries/{today_str}?expected_version=2", headers=headers)
    assert del_ok.status_code == 200
    assert client.get(f"/api/v1/entries/{today_str}", headers=headers).status_code == 404
