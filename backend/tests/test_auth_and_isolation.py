from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.database import Base
from app.main import create_app
from app.services.wechat import WeChatIdentityResult
from app.time_utils import hk_today
from tests.conftest import auth_headers, login_mp


def test_production_guardrails_reject_dev_auth_and_weak_secret(tmp_path: Path):
    with pytest.raises(ValueError, match="ALLOW_DEV_AUTH"):
        Settings(
            APP_ENV="production",
            ALLOW_DEV_AUTH=True,
            SESSION_SECRET="x" * 40,
            SUPPRESSION_KEY="y" * 40,
            DATABASE_URL=f"sqlite:///{tmp_path / 'p.db'}",
        )

    with pytest.raises(ValueError, match="SESSION_SECRET"):
        Settings(
            APP_ENV="production",
            ALLOW_DEV_AUTH=False,
            SESSION_SECRET="short",
            SUPPRESSION_KEY="y" * 40,
            DATABASE_URL=f"sqlite:///{tmp_path / 'p.db'}",
        )

    with pytest.raises(ValueError, match="wildcard"):
        Settings(
            APP_ENV="development",
            ALLOWED_ORIGINS="*",
        )


def test_dev_login_disabled_when_flag_false(tmp_path: Path):
    settings = Settings(
        APP_ENV="test",
        ALLOW_DEV_AUTH=False,
        DATABASE_URL=f"sqlite:///{tmp_path / 'no_dev.db'}",
        SUPPRESSION_DB_PATH=str(tmp_path / "sup.db"),
        SESSION_SECRET="s" * 40,
    )
    app = create_app(settings)
    Base.metadata.create_all(bind=app.state.engine)
    with TestClient(app) as c:
        resp = c.post(
            "/api/v1/auth/dev-login",
            json={"dev_user_key": "alice", "client_type": "mp_weixin"},
        )
        assert resp.status_code == 403
    app.state.engine.dispose()


def test_real_wechat_login_hides_openid_and_session_key(client: TestClient):
    # Without WeChat credentials configured, returns 503 honestly
    resp = client.post("/api/v1/auth/wechat", json={"code": "wx-code-123"})
    assert resp.status_code == 503

    # With mocked WeChat code2session response, maps to internal user without exposing openid
    fake_identity = WeChatIdentityResult(
        provider="wechat_mp",
        app_id="wx_test_app",
        provider_user_id="secret_openid_never_leak",
    )
    with patch(
        "app.services.wechat.WeChatClient.code_to_session",
        new=AsyncMock(return_value=fake_identity),
    ):
        resp = client.post(
            "/api/v1/auth/wechat",
            json={
                "code": "wx-valid-code",
                "privacy_consent_version": "2026-12-v1",
                "invite_source": "friend_poster",
            },
        )
    assert resp.status_code == 200
    body = resp.text
    assert "secret_openid_never_leak" not in body
    assert "session_key" not in body
    data = resp.json()
    assert data["session_token"]
    assert data["user"]["age_mode"] == "unconfirmed"
    assert data["user"]["privacy_consented_version"] == "2026-12-v1"

    # Consents persisted
    consents = client.get(
        "/api/v1/privacy-consents", headers=auth_headers(data["session_token"])
    ).json()
    assert len(consents) == 1
    assert consents[0]["consent_type"] == "privacy_policy"
    assert consents[0]["consent_version"] == "2026-12-v1"


def test_strict_cross_account_isolation(client: TestClient):
    alice = login_mp(client, "alice_user")
    bob = login_mp(client, "bob_user")
    h_alice = auth_headers(alice["session_token"])
    h_bob = auth_headers(bob["session_token"])

    # Alice confirms adult and creates habit, entry, goal, journal
    assert (
        client.patch("/api/v1/me", json={"age_mode": "adult"}, headers=h_alice).status_code == 200
    )
    assert client.patch("/api/v1/me", json={"age_mode": "adult"}, headers=h_bob).status_code == 200

    alice_habit = client.post("/api/v1/habits", json={"name": "Alice晨跑"}, headers=h_alice).json()
    today_str = hk_today().isoformat()
    alice_entry = client.put(
        f"/api/v1/entries/{today_str}",
        json={
            "weight_kg": "60.5",
            "mood": "calm",
            "note": "Alice private note",
            "habits": [{"habit_definition_id": alice_habit["id"], "completed": True}],
        },
        headers=h_alice,
    )
    assert alice_entry.status_code == 200

    alice_goal = client.post(
        "/api/v1/goals", json={"target_weight_kg": "58.0"}, headers=h_alice
    ).json()

    alice_journal = client.post(
        "/api/v1/journals",
        json={"entry_date": today_str, "title": "私密日记", "content": "只有Alice能看"},
        headers={**h_alice, "Idempotency-Key": "alice-j-1"},
    ).json()

    # Bob cannot read Alice's entry, journal, goal, habit, or sessions
    assert client.get(f"/api/v1/entries/{today_str}", headers=h_bob).status_code == 404
    assert client.get("/api/v1/entries", headers=h_bob).json() == []
    assert client.get(f"/api/v1/journals/{alice_journal['id']}", headers=h_bob).status_code == 404
    assert (
        client.put(
            f"/api/v1/journals/{alice_journal['id']}",
            json={"content": "tamper", "expected_version": 1},
            headers=h_bob,
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/v1/journals/{alice_journal['id']}?expected_version=1", headers=h_bob
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/goals/{alice_goal['id']}/pause",
            json={"expected_version": 1},
            headers=h_bob,
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/habits/{alice_habit['id']}",
            json={"name": "hijack", "expected_version": 1},
            headers=h_bob,
        ).status_code
        == 404
    )
    # Bob cannot reference Alice's habit_definition_id in his own entry
    assert (
        client.put(
            f"/api/v1/entries/{today_str}",
            json={"habits": [{"habit_definition_id": alice_habit["id"], "completed": True}]},
            headers=h_bob,
        ).status_code
        == 400
    )
    # Bob cannot revoke Alice's session
    assert (
        client.delete(f"/api/v1/sessions/{alice['session_id']}", headers=h_bob).status_code == 404
    )
    # Bob's export contains zero Alice data
    bob_export = client.get("/api/v1/export?format=json", headers=h_bob).json()
    assert bob_export["daily_entries"] == []
    assert bob_export["journal_entries"] == []
    assert bob_export["weight_goals"] == []
