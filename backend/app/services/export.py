from __future__ import annotations

import contextlib
import csv
import json
import os
import tempfile
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import (
    DailyEntry,
    HabitDefinition,
    JournalEntry,
    PrivacyConsent,
    User,
    WeightGoal,
)
from app.schemas import grams_to_kg_str
from app.security import sanitize_csv_cell
from app.time_utils import utc_now


def build_user_export_payload(db: Session, user: User) -> dict[str, object]:
    habits = list(
        db.scalars(
            select(HabitDefinition)
            .where(HabitDefinition.user_id == user.id)
            .order_by(HabitDefinition.sort_order, HabitDefinition.created_at)
        )
    )
    entries = list(
        db.scalars(
            select(DailyEntry)
            .where(DailyEntry.user_id == user.id)
            .options(selectinload(DailyEntry.habits))
            .order_by(DailyEntry.entry_date)
        )
    )
    goals = list(
        db.scalars(
            select(WeightGoal)
            .where(WeightGoal.user_id == user.id)
            .order_by(WeightGoal.effective_from)
        )
    )
    journals = list(
        db.scalars(
            select(JournalEntry)
            .where(JournalEntry.user_id == user.id)
            .order_by(JournalEntry.entry_date, JournalEntry.created_at)
        )
    )
    consents = list(
        db.scalars(
            select(PrivacyConsent)
            .where(PrivacyConsent.user_id == user.id)
            .order_by(PrivacyConsent.accepted_at)
        )
    )

    return {
        "exported_at_utc": utc_now().isoformat(),
        "timezone": "Asia/Hong_Kong",
        "profile": {
            "user_id": user.id,
            "nickname": user.nickname,
            "age_mode": user.age_mode,
            "hide_weight_on_home": user.hide_weight_on_home,
            "hide_goal_line_on_trend": user.hide_goal_line_on_trend,
            "reminder_enabled": user.reminder_enabled,
            "created_at": user.created_at.isoformat(),
        },
        "habit_definitions": [
            {
                "id": h.id,
                "name": h.name,
                "is_preset": h.is_preset,
                "is_active": h.is_active,
                "sort_order": h.sort_order,
            }
            for h in habits
        ],
        "daily_entries": [
            {
                "id": e.id,
                "entry_date": e.entry_date,
                "weight_kg": grams_to_kg_str(e.weight_grams)
                if e.weight_grams is not None
                else None,
                "mood": e.mood,
                "note": e.note,
                "habits": [
                    {
                        "habit_name_snapshot": dh.habit_name_snapshot,
                        "completed": dh.completed,
                    }
                    for dh in e.habits
                ],
                "version": e.version,
                "created_at": e.created_at.isoformat(),
                "updated_at": e.updated_at.isoformat(),
            }
            for e in entries
        ],
        "weight_goals": [
            {
                "id": g.id,
                "target_weight_kg": grams_to_kg_str(g.target_weight_grams),
                "target_date": g.target_date,
                "status": g.status,
                "effective_from": g.effective_from.isoformat(),
                "effective_to": g.effective_to.isoformat() if g.effective_to else None,
                "note": g.note,
                "version": g.version,
            }
            for g in goals
        ],
        "journal_entries": [
            {
                "id": j.id,
                "entry_date": j.entry_date,
                "title": j.title,
                "content": j.content,
                "version": j.version,
                "created_at": j.created_at.isoformat(),
                "updated_at": j.updated_at.isoformat(),
            }
            for j in journals
        ],
        "privacy_consents": [
            {
                "consent_type": c.consent_type,
                "consent_version": c.consent_version,
                "accepted_at": c.accepted_at.isoformat(),
            }
            for c in consents
        ],
    }


def write_export_temp_file(
    db: Session,
    user: User,
    export_format: str,
    temp_dir: str | None = None,
) -> Path:
    payload = build_user_export_payload(db, user)
    suffix = ".json" if export_format == "json" else ".csv"
    fd, raw_path = tempfile.mkstemp(prefix="qyd-export-", suffix=suffix, dir=temp_dir)
    path = Path(raw_path)

    try:
        with os.fdopen(
            fd, "w", encoding="utf-8-sig" if export_format == "csv" else "utf-8", newline=""
        ) as f:
            if export_format == "json":
                json.dump(payload, f, ensure_ascii=False, indent=2)
            else:
                writer = csv.writer(f)
                writer.writerow(
                    [
                        "record_type",
                        "date",
                        "weight_kg",
                        "mood_or_status",
                        "title_or_habits",
                        "content_or_note",
                        "updated_at_utc",
                    ]
                )
                for entry in payload["daily_entries"]:  # type: ignore[index]
                    habits_str = "; ".join(
                        h["habit_name_snapshot"] for h in entry["habits"] if h["completed"]
                    )
                    writer.writerow(
                        [
                            sanitize_csv_cell("daily_entry"),
                            sanitize_csv_cell(entry["entry_date"]),
                            sanitize_csv_cell(entry["weight_kg"] or ""),
                            sanitize_csv_cell(entry["mood"] or ""),
                            sanitize_csv_cell(habits_str),
                            sanitize_csv_cell(entry["note"] or ""),
                            sanitize_csv_cell(entry["updated_at"]),
                        ]
                    )
                for goal in payload["weight_goals"]:  # type: ignore[index]
                    writer.writerow(
                        [
                            sanitize_csv_cell("weight_goal"),
                            sanitize_csv_cell(goal["target_date"] or ""),
                            sanitize_csv_cell(goal["target_weight_kg"]),
                            sanitize_csv_cell(goal["status"]),
                            sanitize_csv_cell(goal["effective_from"]),
                            sanitize_csv_cell(goal["note"] or ""),
                            sanitize_csv_cell(goal["effective_to"] or ""),
                        ]
                    )
                for journal in payload["journal_entries"]:  # type: ignore[index]
                    writer.writerow(
                        [
                            sanitize_csv_cell("journal_entry"),
                            sanitize_csv_cell(journal["entry_date"]),
                            "",
                            "",
                            sanitize_csv_cell(journal["title"] or ""),
                            sanitize_csv_cell(journal["content"]),
                            sanitize_csv_cell(journal["updated_at"]),
                        ]
                    )
    except Exception:
        cleanup_temp_file(path)
        raise

    return path


def cleanup_temp_file(path: Path) -> None:
    with contextlib.suppress(OSError):
        path.unlink(missing_ok=True)
