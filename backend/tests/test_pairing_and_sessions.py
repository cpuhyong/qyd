from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient

from app.models import PairingRequest
from app.time_utils import hk_today, utc_now
from tests.conftest import auth_headers, login_mp


def test_h5_pairing_full_sync_csrf_and_revocation(app, client: TestClient):
    # Mini program user logs in and creates an entry
    mp = login_mp(client, "sync_user")
    mp_headers = auth_headers(mp["session_token"])
    today_str = hk_today().isoformat()
    assert (
        client.put(
            f"/api/v1/entries/{today_str}",
            json={"weight_kg": "63.4", "note": "来自小程序"},
            headers=mp_headers,
        ).status_code
        == 200
    )

    # Separate H5 browser client initiates pairing
    with TestClient(app) as h5:
        created = h5.post(
            "/api/v1/auth/pairings",
            json={"device_label": "iPhone Safari"},
        )
        assert created.status_code == 201
        pair = created.json()

        # Before MP confirmation, claim returns pending
        pending = h5.post(
            f"/api/v1/auth/pairings/{pair['pairing_id']}/claim",
            json={"claim_secret": pair["claim_secret"]},
        )
        assert pending.status_code == 200
        assert pending.json()["status"] == "pending"

        # MP inspects pairing device label and confirms
        inspect = client.post(
            "/api/v1/auth/pairings/inspect",
            json={"pairing_code": pair["pairing_code"]},
            headers=mp_headers,
        )
        assert inspect.status_code == 200
        assert inspect.json()["device_label"] == "iPhone Safari"

        confirm = client.post(
            "/api/v1/auth/pairings/confirm",
            json={"pairing_code": pair["pairing_code"]},
            headers=mp_headers,
        )
        assert confirm.status_code == 200

        # Non-initiator with wrong claim_secret (even knowing pairing_id & code) CANNOT claim
        attacker_claim = h5.post(
            f"/api/v1/auth/pairings/{pair['pairing_id']}/claim",
            json={"claim_secret": "wrong-secret-0000000000000000"},
        )
        assert attacker_claim.status_code == 403

        # Initiating H5 claims with its private claim_secret -> gets HttpOnly cookie + CSRF token
        claimed = h5.post(
            f"/api/v1/auth/pairings/{pair['pairing_id']}/claim",
            json={"claim_secret": pair["claim_secret"]},
        )
        assert claimed.status_code == 200
        claim_data = claimed.json()
        assert claim_data["status"] == "claimed"
        assert claim_data["user"]["id"] == mp["user"]["id"]
        csrf_token = claim_data["csrf_token"]
        assert csrf_token
        set_cookie = claimed.headers.get("set-cookie", "")
        assert "httponly" in set_cookie.lower()
        assert "samesite=lax" in set_cookie.lower()

        # Reusing already claimed pairing fails with 410
        reuse = h5.post(
            f"/api/v1/auth/pairings/{pair['pairing_id']}/claim",
            json={"claim_secret": pair["claim_secret"]},
        )
        assert reuse.status_code == 410

        # H5 reads the SAME server entry created by MP
        h5_entry = h5.get(f"/api/v1/entries/{today_str}")
        assert h5_entry.status_code == 200
        assert h5_entry.json()["note"] == "来自小程序"

        # H5 write without Origin/CSRF is blocked (403)
        no_csrf = h5.put(
            f"/api/v1/entries/{today_str}",
            json={"weight_kg": "63.2", "note": "无CSRF", "expected_version": 1},
            headers={"Origin": "http://testserver"},
        )
        assert no_csrf.status_code == 403

        bad_origin = h5.put(
            f"/api/v1/entries/{today_str}",
            json={"weight_kg": "63.2", "note": "跨站Origin", "expected_version": 1},
            headers={"Origin": "https://evil.example", "X-CSRF-Token": csrf_token},
        )
        assert bad_origin.status_code == 403

        # H5 write WITH valid same-origin + CSRF succeeds and syncs back to MP
        h5_update = h5.put(
            f"/api/v1/entries/{today_str}",
            json={"weight_kg": "63.2", "note": "来自H5更新", "expected_version": 1},
            headers={"Origin": "http://testserver", "X-CSRF-Token": csrf_token},
        )
        assert h5_update.status_code == 200
        assert h5_update.json()["version"] == 2

        mp_refreshed = client.get(f"/api/v1/entries/{today_str}", headers=mp_headers).json()
        assert mp_refreshed["weight_kg"] == "63.2"
        assert mp_refreshed["note"] == "来自H5更新"

        # MP lists active sessions and revokes the H5 session -> immediately invalidated
        sessions = client.get("/api/v1/sessions", headers=mp_headers).json()
        h5_sessions = [s for s in sessions if s["client_type"] == "h5"]
        assert len(h5_sessions) == 1

        revoke = client.delete(f"/api/v1/sessions/{h5_sessions[0]['id']}", headers=mp_headers)
        assert revoke.status_code == 200

        assert h5.get("/api/v1/me").status_code == 401


def test_pairing_expiry_cancellation_and_bruteforce_lockout(app, client: TestClient):
    mp = login_mp(client, "pair_edge_user")
    mp_headers = auth_headers(mp["session_token"])

    # 1. Expired pairing cannot be confirmed or claimed
    p1 = client.post("/api/v1/auth/pairings", json={"device_label": "Old Browser"}).json()
    with app.state.session_factory() as db:
        row = db.get(PairingRequest, p1["pairing_id"])
        assert row is not None
        row.expires_at = utc_now() - timedelta(seconds=10)
        db.commit()

    assert (
        client.post(
            "/api/v1/auth/pairings/confirm",
            json={"pairing_code": p1["pairing_code"]},
            headers=mp_headers,
        ).status_code
        == 410
    )
    assert (
        client.post(
            f"/api/v1/auth/pairings/{p1['pairing_id']}/claim",
            json={"claim_secret": p1["claim_secret"]},
        ).status_code
        == 410
    )

    # 2. Cancelled pairing cannot be confirmed
    p2 = client.post("/api/v1/auth/pairings", json={"device_label": "Cancel Browser"}).json()
    assert (
        client.post(
            f"/api/v1/auth/pairings/{p2['pairing_id']}/cancel",
            json={"claim_secret": p2["claim_secret"]},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/auth/pairings/confirm",
            json={"pairing_code": p2["pairing_code"]},
            headers=mp_headers,
        ).status_code
        == 410
    )

    # 3. Brute-force wrong claim_secret locks out pairing after max_attempts
    p3 = client.post("/api/v1/auth/pairings", json={"device_label": "Brute Browser"}).json()
    for _ in range(5):
        r = client.post(
            f"/api/v1/auth/pairings/{p3['pairing_id']}/claim",
            json={"claim_secret": "invalid-attempt-secret-12345"},
        )
        assert r.status_code == 403
    # Even the legitimate secret is now blocked (410)
    locked = client.post(
        f"/api/v1/auth/pairings/{p3['pairing_id']}/claim",
        json={"claim_secret": p3["claim_secret"]},
    )
    assert locked.status_code == 410
