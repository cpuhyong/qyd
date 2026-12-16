from __future__ import annotations

import csv
import io
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.database import build_engine, build_session_factory
from app.models import DailyEntry, JournalEntry, User
from app.security import sanitize_csv_cell
from app.services.deletion import apply_suppression_to_db
from app.services.export import write_export_temp_file
from app.time_utils import hk_today
from tests.conftest import auth_headers, login_mp


def test_csv_formula_injection_defense_and_temp_file_cleanup(
    app, client: TestClient, tmp_path: Path, monkeypatch
):
    assert sanitize_csv_cell(" +SUM(A1:A2)") == "' +SUM(A1:A2)"
    assert sanitize_csv_cell("\t=1+1") == "'\t=1+1"

    user = login_mp(client, "export_user")
    headers = auth_headers(user["session_token"])
    today_str = hk_today().isoformat()

    assert (
        client.put(
            f"/api/v1/entries/{today_str}",
            json={"weight_kg": "61.0", "note": '=HYPERLINK("http://evil","click")'},
            headers=headers,
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/journals",
            json={
                "entry_date": today_str,
                "title": "+SUM(A1:A2)",
                "content": '@IMPORT("bad")\n-1+1',
            },
            headers={**headers, "Idempotency-Key": "exp-j1"},
        ).status_code
        == 201
    )

    export_dir = tmp_path / "export_tmp"
    export_dir.mkdir()
    orig_write = write_export_temp_file

    def tracked_write(*, db, user, export_format):
        return orig_write(db=db, user=user, export_format=export_format, temp_dir=str(export_dir))

    monkeypatch.setattr("app.routers.me.write_export_temp_file", tracked_write)

    csv_resp = client.get("/api/v1/export?format=csv", headers=headers)
    assert csv_resp.status_code == 200
    assert "no-store" in csv_resp.headers.get("cache-control", "")

    # Temp file cleaned up immediately after streaming
    assert list(export_dir.iterdir()) == []

    rows = list(csv.reader(io.StringIO(csv_resp.content.decode("utf-8-sig"))))
    entry_row = next(r for r in rows if r and r[0] == "daily_entry")
    journal_row = next(r for r in rows if r and r[0] == "journal_entry")

    assert entry_row[5].startswith("'=")
    assert journal_row[4].startswith("'+")
    assert journal_row[5].startswith("'@")


def test_account_deletion_and_backup_restore_suppression(
    app, client: TestClient, test_settings: Settings, tmp_path: Path
):
    alice = login_mp(client, "delete_me_alice")
    bob = login_mp(client, "keep_me_bob")
    h_alice = auth_headers(alice["session_token"])
    h_bob = auth_headers(bob["session_token"])
    today_str = hk_today().isoformat()

    assert (
        client.put(
            f"/api/v1/entries/{today_str}",
            json={"weight_kg": "60.0", "note": "Alice data"},
            headers=h_alice,
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/journals",
            json={"entry_date": today_str, "content": "Alice journal"},
            headers={**h_alice, "Idempotency-Key": "del-j1"},
        ).status_code
        == 201
    )
    assert (
        client.put(
            f"/api/v1/entries/{today_str}",
            json={"weight_kg": "72.0", "note": "Bob data"},
            headers=h_bob,
        ).status_code
        == 200
    )

    # Simulate an older consistent backup via SQLite Online Backup API before deletion
    main_db_path = Path(test_settings.DATABASE_URL.replace("sqlite:///", ""))
    restored_backup_path = tmp_path / "restored_old_backup.db"
    src_conn = sqlite3.connect(str(main_db_path))
    dst_conn = sqlite3.connect(str(restored_backup_path))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    # Wrong confirmation phrase rejected
    assert (
        client.request(
            "DELETE",
            "/api/v1/account",
            json={"confirm_phrase": "nope"},
            headers=h_alice,
        ).status_code
        == 400
    )

    # Correct confirmation phrase deletes Alice online and writes suppression DB
    del_resp = client.request(
        "DELETE",
        "/api/v1/account",
        json={"confirm_phrase": "确认删除账户"},
        headers=h_alice,
    )
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True

    # Alice's session is immediately invalid
    assert client.get("/api/v1/me", headers=h_alice).status_code == 401
    # Bob's data is unaffected
    assert client.get(f"/api/v1/entries/{today_str}", headers=h_bob).status_code == 200

    # Now simulate restoring the older backup and applying deletion suppression before reopening
    restored_engine = build_engine(f"sqlite:///{restored_backup_path}")
    restored_sf = build_session_factory(restored_engine)
    try:
        with restored_sf() as db:
            # Before suppression, Alice was present in the old backup
            assert db.get(User, alice["user"]["id"]) is not None
            purged = apply_suppression_to_db(
                db=db,
                suppression_db_path=test_settings.SUPPRESSION_DB_PATH,
                suppression_key=test_settings.effective_suppression_key,
            )
            assert purged == 1
            # Alice & all her entries/journals are purged; Bob remains intact
            assert db.get(User, alice["user"]["id"]) is None
            assert db.query(DailyEntry).filter_by(user_id=alice["user"]["id"]).count() == 0
            assert db.query(JournalEntry).filter_by(user_id=alice["user"]["id"]).count() == 0
            assert db.get(User, bob["user"]["id"]) is not None
            assert db.query(DailyEntry).filter_by(user_id=bob["user"]["id"]).count() == 1
    finally:
        restored_engine.dispose()
