from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.database import Base
from app.main import create_app


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    db_file = tmp_path / "test_qyd.db"
    suppression_file = tmp_path / "test_suppression.db"
    return Settings(
        APP_ENV="test",
        DATABASE_URL=f"sqlite:///{db_file}",
        SUPPRESSION_DB_PATH=str(suppression_file),
        SESSION_SECRET="test-session-secret-at-least-32-characters-long-1234",
        SUPPRESSION_KEY="test-suppression-key-at-least-32-characters-long-5678",
        ALLOW_DEV_AUTH=True,
        COOKIE_SECURE=False,
        ALLOWED_ORIGINS="http://testserver,http://localhost:5173",
        RATE_LIMIT_AUTH_PER_MIN=100,
        RATE_LIMIT_PAIRING_CREATE_PER_MIN=100,
        RATE_LIMIT_PAIRING_CONFIRM_PER_MIN=100,
        RATE_LIMIT_PAIRING_CLAIM_PER_MIN=100,
        RATE_LIMIT_EXPORT_PER_MIN=100,
    )


@pytest.fixture()
def app(test_settings: Settings):
    application = create_app(test_settings)
    Base.metadata.create_all(bind=application.state.engine)
    yield application
    application.state.engine.dispose()


@pytest.fixture()
def client(app) -> TestClient:
    with TestClient(app) as c:
        yield c


def login_mp(
    client: TestClient,
    dev_user_key: str,
    privacy_consent_version: str = "2026-12-v1",
) -> dict:
    resp = client.post(
        "/api/v1/auth/dev-login",
        json={
            "dev_user_key": dev_user_key,
            "client_type": "mp_weixin",
            "device_label": f"MP-{dev_user_key}",
            "privacy_consent_version": privacy_consent_version,
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def auth_headers(session_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {session_token}"}
