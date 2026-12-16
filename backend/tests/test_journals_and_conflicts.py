from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient

from app.time_utils import hk_today
from tests.conftest import auth_headers, login_mp


def test_journals_multiple_per_day_idempotent_and_version_conflict(client: TestClient):
    user = login_mp(client, "journal_user")
    headers = auth_headers(user["session_token"])
    today_str = hk_today().isoformat()
    tomorrow_str = (hk_today() + timedelta(days=1)).isoformat()

    # Missing idempotency key rejected
    assert (
        client.post(
            "/api/v1/journals",
            json={"entry_date": today_str, "content": "没有幂等键"},
            headers=headers,
        ).status_code
        == 400
    )

    # Future date rejected
    assert (
        client.post(
            "/api/v1/journals",
            json={"entry_date": tomorrow_str, "content": "未来日记"},
            headers={**headers, "Idempotency-Key": "future-1"},
        ).status_code
        == 422
    )

    # Create first journal with idempotency key
    r1 = client.post(
        "/api/v1/journals",
        json={"entry_date": today_str, "title": "早间记录", "content": "睡得还不错"},
        headers={**headers, "Idempotency-Key": "idem-morning"},
    )
    assert r1.status_code == 201
    j1 = r1.json()

    # Retry with same idempotency key returns identical entry without duplicating
    r1_retry = client.post(
        "/api/v1/journals",
        json={"entry_date": today_str, "title": "早间记录", "content": "睡得还不错"},
        headers={**headers, "Idempotency-Key": "idem-morning"},
    )
    assert r1_retry.status_code == 200
    assert r1_retry.json()["id"] == j1["id"]

    # Second journal on the same day with different idempotency key succeeds
    r2 = client.post(
        "/api/v1/journals",
        json={"entry_date": today_str, "title": "晚间随笔", "content": "散步回来很放松"},
        headers={**headers, "Idempotency-Key": "idem-evening"},
    )
    assert r2.status_code == 201
    assert r2.json()["id"] != j1["id"]

    listed = client.get("/api/v1/journals", headers=headers).json()
    assert len(listed) == 2

    # Update & conflict
    updated = client.put(
        f"/api/v1/journals/{j1['id']}",
        json={
            "title": "早间记录（补充）",
            "content": "睡得还不错，喝了温水",
            "expected_version": 1,
        },
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["version"] == 2

    stale_put = client.put(
        f"/api/v1/journals/{j1['id']}",
        json={"content": "stale overwrite", "expected_version": 1},
        headers=headers,
    )
    assert stale_put.status_code == 409
    assert stale_put.json()["current"]["version"] == 2

    stale_del = client.delete(f"/api/v1/journals/{j1['id']}?expected_version=1", headers=headers)
    assert stale_del.status_code == 409

    ok_del = client.delete(f"/api/v1/journals/{j1['id']}?expected_version=2", headers=headers)
    assert ok_del.status_code == 200
    assert len(client.get("/api/v1/journals", headers=headers).json()) == 1
