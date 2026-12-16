#!/usr/bin/env python3
"""Apply deletion suppression records to a restored SQLite database before opening traffic."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import Settings  # noqa: E402
from app.database import build_engine, build_session_factory  # noqa: E402
from app.services.deletion import apply_suppression_to_db, purge_expired_suppressions  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Apply account deletion suppression to a restored Qingyidian SQLite database."
    )
    parser.add_argument(
        "--database-url",
        required=True,
        help="Target SQLAlchemy database URL (e.g., sqlite:////path/to/restored.db)",
    )
    parser.add_argument(
        "--suppression-db",
        required=True,
        help="Path to the independent deletion suppression SQLite file",
    )
    parser.add_argument(
        "--suppression-key",
        default=None,
        help="HMAC key for suppression identity hashes (defaults to SUPPRESSION_KEY env var)",
    )
    parser.add_argument(
        "--purge-expired",
        action="store_true",
        help="Also remove suppression records older than their retention window",
    )
    args = parser.parse_args()

    settings = Settings()
    key = args.suppression_key or settings.effective_suppression_key

    engine = build_engine(args.database_url)
    session_factory = build_session_factory(engine)
    try:
        with session_factory() as db:
            purged_users = apply_suppression_to_db(
                db=db,
                suppression_db_path=args.suppression_db,
                suppression_key=key,
            )
    finally:
        engine.dispose()

    expired_removed = 0
    if args.purge_expired:
        expired_removed = purge_expired_suppressions(args.suppression_db)

    print(
        f"Deletion suppression complete: purged_users={purged_users}, "
        f"expired_removed={expired_removed}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
