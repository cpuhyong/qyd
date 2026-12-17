from __future__ import annotations

import base64

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.models import UserAvatar
from tests.conftest import auth_headers, login_mp

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"fake-png-body"
JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"fake-jpeg-body"


def _payload(raw: bytes, content_type: str) -> dict:
    return {"content_type": content_type, "data_base64": base64.b64encode(raw).decode("ascii")}


def test_avatar_defaults_to_empty_then_upload_replace_and_remove(client: TestClient):
    user = login_mp(client, "avatar_user")
    headers = auth_headers(user["session_token"])

    assert user["user"]["has_avatar"] is False
    assert client.get("/api/v1/me/avatar", headers=headers).status_code == 404

    put = client.put("/api/v1/me/avatar", json=_payload(PNG_BYTES, "image/png"), headers=headers)
    assert put.status_code == 200
    assert put.json()["has_avatar"] is True
    assert client.get("/api/v1/me", headers=headers).json()["has_avatar"] is True

    got = client.get("/api/v1/me/avatar", headers=headers).json()
    assert got["content_type"] == "image/png"
    assert base64.b64decode(got["data_base64"]) == PNG_BYTES

    replaced = client.put(
        "/api/v1/me/avatar", json=_payload(JPEG_BYTES, "image/jpeg"), headers=headers
    )
    assert replaced.status_code == 200
    got = client.get("/api/v1/me/avatar", headers=headers).json()
    assert got["content_type"] == "image/jpeg"
    assert base64.b64decode(got["data_base64"]) == JPEG_BYTES

    removed = client.delete("/api/v1/me/avatar", headers=headers)
    assert removed.status_code == 200
    assert removed.json()["has_avatar"] is False
    assert client.get("/api/v1/me/avatar", headers=headers).status_code == 404


def test_avatar_rejects_invalid_uploads(client: TestClient):
    user = login_mp(client, "avatar_bad_user")
    headers = auth_headers(user["session_token"])

    # Not valid base64
    bad_b64 = {"content_type": "image/png", "data_base64": "***not-base64***"}
    assert client.put("/api/v1/me/avatar", json=bad_b64, headers=headers).status_code == 400
    # Content type does not match file signature
    assert (
        client.put(
            "/api/v1/me/avatar", json=_payload(b"GIF89a-not-allowed", "image/png"), headers=headers
        ).status_code
        == 400
    )
    # Unsupported content type
    assert (
        client.put(
            "/api/v1/me/avatar", json=_payload(PNG_BYTES, "image/gif"), headers=headers
        ).status_code
        == 422
    )
    # Over 512KB
    too_big = PNG_BYTES + b"0" * (512 * 1024)
    assert (
        client.put(
            "/api/v1/me/avatar", json=_payload(too_big, "image/png"), headers=headers
        ).status_code
        == 400
    )
    assert client.get("/api/v1/me", headers=headers).json()["has_avatar"] is False


def test_avatar_is_isolated_and_deleted_with_account(app, client: TestClient):
    alice = login_mp(client, "avatar_alice")
    bob = login_mp(client, "avatar_bob")
    h_alice = auth_headers(alice["session_token"])
    h_bob = auth_headers(bob["session_token"])

    assert (
        client.put(
            "/api/v1/me/avatar", json=_payload(PNG_BYTES, "image/png"), headers=h_alice
        ).status_code
        == 200
    )
    # Bob never sees Alice's avatar
    assert client.get("/api/v1/me/avatar", headers=h_bob).status_code == 404
    assert client.get("/api/v1/me", headers=h_bob).json()["has_avatar"] is False

    resp = client.request(
        "DELETE", "/api/v1/account", json={"confirm_phrase": "确认删除账户"}, headers=h_alice
    )
    assert resp.status_code == 200

    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(UserAvatar)) == 0
