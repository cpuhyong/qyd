from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import AuthIdentity, PairingRequest, SessionRecord, User
from app.security import hmac_digest
from app.time_utils import ensure_utc, utc_now


def _init_suppression_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=15)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS deleted_suppressions (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            identity_hash TEXT,
            deleted_at TEXT NOT NULL,
            retain_until TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_deleted_suppressions_user_id "
        "ON deleted_suppressions (user_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_deleted_suppressions_identity_hash "
        "ON deleted_suppressions (identity_hash)"
    )
    conn.commit()
    return conn


def compute_identity_hash(
    suppression_key: str, provider: str, app_id: str, provider_user_id: str
) -> str:
    raw = f"{provider}:{app_id}:{provider_user_id}"
    return hmac_digest(suppression_key, raw)


def record_deletion_suppression(
    *,
    suppression_db_path: str,
    suppression_key: str,
    user_id: str,
    identities: list[tuple[str, str, str]],
    retention_days: int,
    deleted_at: datetime | None = None,
) -> datetime:
    now = ensure_utc(deleted_at) if deleted_at is not None else utc_now()
    retain_until = now + timedelta(days=retention_days)
    conn = _init_suppression_db(Path(suppression_db_path))
    try:
        if identities:
            for provider, app_id, provider_user_id in identities:
                ident_hash = compute_identity_hash(
                    suppression_key, provider, app_id, provider_user_id
                )
                conn.execute(
                    """
                    INSERT INTO deleted_suppressions
                        (id, user_id, identity_hash, deleted_at, retain_until)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        user_id,
                        ident_hash,
                        now.isoformat(),
                        retain_until.isoformat(),
                    ),
                )
        else:
            conn.execute(
                """
                INSERT INTO deleted_suppressions
                    (id, user_id, identity_hash, deleted_at, retain_until)
                VALUES (?, ?, NULL, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    user_id,
                    now.isoformat(),
                    retain_until.isoformat(),
                ),
            )
        conn.commit()
    finally:
        conn.close()
    return retain_until


def list_active_suppressions(
    suppression_db_path: str, now_utc: datetime | None = None
) -> list[dict[str, str | None]]:
    path = Path(suppression_db_path)
    if not path.exists():
        return []
    now = ensure_utc(now_utc) if now_utc is not None else utc_now()
    conn = _init_suppression_db(path)
    try:
        rows = conn.execute(
            """
            SELECT user_id, identity_hash, deleted_at, retain_until
            FROM deleted_suppressions
            WHERE retain_until >= ?
            """,
            (now.isoformat(),),
        ).fetchall()
        return [
            {
                "user_id": row[0],
                "identity_hash": row[1],
                "deleted_at": row[2],
                "retain_until": row[3],
            }
            for row in rows
        ]
    finally:
        conn.close()


def purge_expired_suppressions(suppression_db_path: str, now_utc: datetime | None = None) -> int:
    path = Path(suppression_db_path)
    if not path.exists():
        return 0
    now = ensure_utc(now_utc) if now_utc is not None else utc_now()
    conn = _init_suppression_db(path)
    try:
        cursor = conn.execute(
            "DELETE FROM deleted_suppressions WHERE retain_until < ?",
            (now.isoformat(),),
        )
        conn.commit()
        return cursor.rowcount
    finally:
        conn.close()


def delete_account_and_suppress(
    *,
    db: Session,
    user: User,
    suppression_db_path: str,
    suppression_key: str,
    retention_days: int,
) -> datetime:
    now = utc_now()
    identities = list(db.scalars(select(AuthIdentity).where(AuthIdentity.user_id == user.id)))
    identity_tuples = [
        (ident.provider, ident.app_id, ident.provider_user_id) for ident in identities
    ]

    # Record suppression BEFORE final commit so crashes never drop suppression intent.
    retain_until = record_deletion_suppression(
        suppression_db_path=suppression_db_path,
        suppression_key=suppression_key,
        user_id=user.id,
        identities=identity_tuples,
        retention_days=retention_days,
        deleted_at=now,
    )

    # Explicitly revoke sessions & pairings then delete user (FK CASCADE deletes child rows).
    db.execute(delete(PairingRequest).where(PairingRequest.confirmed_by_user_id == user.id))
    db.execute(delete(SessionRecord).where(SessionRecord.user_id == user.id))
    db.delete(user)
    db.commit()
    return retain_until


def apply_suppression_to_db(
    *,
    db: Session,
    suppression_db_path: str,
    suppression_key: str,
    now_utc: datetime | None = None,
) -> int:
    """Purge any restored accounts that match active deletion suppression records.

    Prevents deleted accounts from resurrecting when an older DB backup is restored.
    Only removes users matching the deleted user_id or identities created at/before deleted_at.
    """
    records = list_active_suppressions(suppression_db_path, now_utc=now_utc)
    if not records:
        return 0

    suppressed_user_ids = {r["user_id"] for r in records if r["user_id"]}
    identity_deleted_at: dict[str, datetime] = {}
    for rec in records:
        ident_hash = rec["identity_hash"]
        del_at_str = rec["deleted_at"]
        if ident_hash and del_at_str:
            del_at = ensure_utc(datetime.fromisoformat(del_at_str))
            prev = identity_deleted_at.get(ident_hash)
            if prev is None or del_at > prev:
                identity_deleted_at[ident_hash] = del_at

    user_ids_to_purge: set[str] = set()

    if suppressed_user_ids:
        existing = db.scalars(select(User.id).where(User.id.in_(suppressed_user_ids))).all()
        user_ids_to_purge.update(existing)

    if identity_deleted_at:
        all_identities = db.scalars(select(AuthIdentity)).all()
        for ident in all_identities:
            ihash = compute_identity_hash(
                suppression_key, ident.provider, ident.app_id, ident.provider_user_id
            )
            cutoff = identity_deleted_at.get(ihash)
            if cutoff is not None and ensure_utc(ident.created_at) <= cutoff:
                user_ids_to_purge.add(ident.user_id)

    if not user_ids_to_purge:
        return 0

    db.execute(
        delete(PairingRequest).where(PairingRequest.confirmed_by_user_id.in_(user_ids_to_purge))
    )
    db.execute(delete(SessionRecord).where(SessionRecord.user_id.in_(user_ids_to_purge)))
    users = db.scalars(select(User).where(User.id.in_(user_ids_to_purge))).all()
    for user in users:
        db.delete(user)
    db.commit()
    return len(users)
