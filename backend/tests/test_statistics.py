from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient

from app.time_utils import hk_today
from tests.conftest import auth_headers, login_mp


def test_statistics_missing_days_rolling_7d_and_period_change(client: TestClient):
    user = login_mp(client, "stats_user")
    headers = auth_headers(user["session_token"])
    today = hk_today()

    # Create sparse measurements:
    # day-10: 70.0 (outside 7d window of day-2, inside lookback of day-4)
    # day-4:  69.0
    # day-3:  missing (no entry)
    # day-2:  no weight (habit & mood only)
    # day-1:  68.1
    # today:  68.4
    def put(offset: int, weight: str | None, mood: str | None = None):
        d = (today - timedelta(days=offset)).isoformat()
        resp = client.put(
            f"/api/v1/entries/{d}",
            json={"weight_kg": weight, "mood": mood},
            headers=headers,
        )
        assert resp.status_code == 200

    put(10, "70.0")
    put(4, "69.0", mood="calm")
    put(2, None, mood="happy")
    put(1, "68.1", mood="calm")
    put(0, "68.4")

    start = (today - timedelta(days=4)).isoformat()
    end = today.isoformat()
    resp = client.get(f"/api/v1/statistics?from={start}&to={end}", headers=headers)
    assert resp.status_code == 200
    data = resp.json()

    assert data["total_days"] == 5
    assert data["logged_entry_days"] == 4
    assert data["weight_sample_count"] == 3
    # Mean of 69.0, 68.1, 68.4 = 205.5 / 3 = 68.5 (exact integer grams)
    assert data["average_weight_kg"] == "68.5"

    # Period change from first actual (day-4: 69.0) to last actual (today: 68.4) = -0.6
    assert data["period_change"] == {
        "start_date": (today - timedelta(days=4)).isoformat(),
        "start_weight_kg": "69.0",
        "end_date": today.isoformat(),
        "end_weight_kg": "68.4",
        "delta_kg": "-0.6",
    }

    points = {p["date"]: p for p in data["points"]}
    # day-4 rolling 7d includes day-10 (70.0) and day-4 (69.0) => 2 samples, avg 69.5
    p_d4 = points[(today - timedelta(days=4)).isoformat()]
    assert p_d4["weight_kg"] == "69.0"
    assert p_d4["rolling_7d_sample_count"] == 2
    assert p_d4["rolling_7d_avg_kg"] == "69.5"

    # day-3 has no entry -> weight_kg is None (NOT 0!)
    p_d3 = points[(today - timedelta(days=3)).isoformat()]
    assert p_d3["weight_kg"] is None
    assert p_d3["rolling_7d_sample_count"] == 1
    assert p_d3["rolling_7d_avg_kg"] == "69.0"

    # day-2 has entry without weight -> weight_kg is None
    p_d2 = points[(today - timedelta(days=2)).isoformat()]
    assert p_d2["weight_kg"] is None
    assert p_d2["mood"] == "happy"

    # today rolling 7d includes day-4 (69.0), day-1 (68.1), today (68.4) => 3 samples, avg 68.5
    p_today = points[today.isoformat()]
    assert p_today["rolling_7d_sample_count"] == 3
    assert p_today["rolling_7d_avg_kg"] == "68.5"


def test_statistics_insufficient_samples_do_not_fabricate_change_or_mean(client: TestClient):
    user = login_mp(client, "sparse_stats_user")
    headers = auth_headers(user["session_token"])
    today = hk_today()

    # Zero data range
    empty_stats = client.get(
        f"/api/v1/statistics?from={(today - timedelta(days=6)).isoformat()}&to={today.isoformat()}",
        headers=headers,
    ).json()
    assert empty_stats["weight_sample_count"] == 0
    assert empty_stats["average_weight_kg"] is None
    assert empty_stats["period_change"] is None
    assert all(
        p["rolling_7d_avg_kg"] is None and p["rolling_7d_sample_count"] == 0
        for p in empty_stats["points"]
    )

    # Single sample -> average exists, but period_change MUST be None
    client.put(
        f"/api/v1/entries/{today.isoformat()}",
        json={"weight_kg": "61.2"},
        headers=headers,
    )
    one_sample = client.get(
        f"/api/v1/statistics?from={(today - timedelta(days=6)).isoformat()}&to={today.isoformat()}",
        headers=headers,
    ).json()
    assert one_sample["weight_sample_count"] == 1
    assert one_sample["average_weight_kg"] == "61.2"
    assert one_sample["period_change"] is None
