from __future__ import annotations

import logging
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.database import Base
from app.main import create_app
from app.time_utils import hk_today
from tests.conftest import auth_headers, login_mp


def test_healthz_readyz_meta_and_unknown_api_404(client: TestClient):
    h = client.get("/healthz")
    assert h.status_code == 200
    assert h.json() == {"status": "ok"}

    r = client.get("/readyz")
    assert r.status_code == 200
    assert r.json() == {"status": "ready"}

    m = client.get("/api/v1/meta")
    assert m.status_code == 200
    assert m.json()["timezone"] == "Asia/Hong_Kong"

    nf = client.get("/api/v1/does-not-exist")
    assert nf.status_code == 404
    assert nf.json() == {"detail": "接口不存在"}


def test_invite_code_fallback_and_validation(client: TestClient):
    ok = client.get("/api/v1/invites/code?source=poster_home")
    assert ok.status_code == 200
    data = ok.json()
    assert data["available"] is False
    assert data["reason"] == "WECHAT_NOT_CONFIGURED"
    assert data["source"] == "poster_home"
    assert "pages/invite/index?src=poster_home" in data["landing_path"]

    bad = client.get("/api/v1/invites/code?source=bad/../../source")
    assert bad.status_code == 422


def test_rate_limiting_enforced(tmp_path: Path):
    settings = Settings(
        APP_ENV="test",
        DATABASE_URL=f"sqlite:///{tmp_path / 'rl.db'}",
        SUPPRESSION_DB_PATH=str(tmp_path / "sup.db"),
        SESSION_SECRET="s" * 40,
        RATE_LIMIT_PAIRING_CREATE_PER_MIN=2,
    )
    app = create_app(settings)
    Base.metadata.create_all(bind=app.state.engine)
    with TestClient(app) as c:
        assert c.post("/api/v1/auth/pairings", json={}).status_code == 201
        assert c.post("/api/v1/auth/pairings", json={}).status_code == 201
        assert c.post("/api/v1/auth/pairings", json={}).status_code == 429
    app.state.engine.dispose()


def test_access_logs_do_not_leak_tokens_or_private_content(client: TestClient, caplog):
    user = login_mp(client, "log_user")
    token = user["session_token"]
    secret_journal = "SUPER_PRIVATE_DIARY_TEXT_998877"

    with caplog.at_level(logging.INFO, logger="qingyidian.access"):
        resp = client.post(
            "/api/v1/journals",
            json={"entry_date": hk_today().isoformat(), "content": secret_journal},
            headers={**auth_headers(token), "Idempotency-Key": "log-test-1"},
        )
        assert resp.status_code == 201

    combined = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "request_id=" in combined
    assert token not in combined
    assert secret_journal not in combined
