from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.config import Settings
from app.deps import AuthContext, get_app_settings, get_current_auth, get_db
from app.models import DailyEntry, DailyHabit, HabitDefinition
from app.schemas import (
    DailyEntryResponse,
    DailyEntryUpsertRequest,
    DailyHabitSnapshotResponse,
    grams_to_kg_str,
    parse_weight_kg_to_grams,
)
from app.time_utils import hk_today, parse_iso_date, utc_now, validate_not_future_hk

router = APIRouter(prefix="/entries", tags=["entries"])


def serialize_daily_entry(entry: DailyEntry) -> DailyEntryResponse:
    return DailyEntryResponse(
        id=entry.id,
        entry_date=entry.entry_date,
        weight_kg=grams_to_kg_str(entry.weight_grams) if entry.weight_grams is not None else None,
        weight_grams=entry.weight_grams,
        mood=entry.mood,
        note=entry.note,
        habits=[
            DailyHabitSnapshotResponse(
                id=h.id,
                habit_definition_id=h.habit_definition_id,
                habit_name_snapshot=h.habit_name_snapshot,
                completed=h.completed,
            )
            for h in entry.habits
        ],
        version=entry.version,
        created_at=entry.created_at,
        updated_at=entry.updated_at,
    )


@router.get("", response_model=list[DailyEntryResponse])
def list_entries(
    from_date: str | None = Query(default=None, alias="from"),
    to_date: str | None = Query(default=None, alias="to"),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[DailyEntryResponse]:
    today = hk_today()
    try:
        end = parse_iso_date(to_date) if to_date else today
        start = parse_iso_date(from_date) if from_date else (end - timedelta(days=29))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    if start > end:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="起始日期不能晚于结束日期",
        )
    if (end - start).days + 1 > settings.MAX_QUERY_RANGE_DAYS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"单次查询范围不能超过 {settings.MAX_QUERY_RANGE_DAYS} 天",
        )

    rows = db.scalars(
        select(DailyEntry)
        .where(
            DailyEntry.user_id == auth.user.id,
            DailyEntry.entry_date >= start.isoformat(),
            DailyEntry.entry_date <= end.isoformat(),
        )
        .options(selectinload(DailyEntry.habits))
        .order_by(DailyEntry.entry_date.desc())
    ).all()
    return [serialize_daily_entry(r) for r in rows]


@router.get("/{entry_date}", response_model=DailyEntryResponse)
def get_entry(
    entry_date: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> DailyEntryResponse:
    try:
        parsed = parse_iso_date(entry_date)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    entry = db.scalar(
        select(DailyEntry)
        .where(
            DailyEntry.user_id == auth.user.id,
            DailyEntry.entry_date == parsed.isoformat(),
        )
        .options(selectinload(DailyEntry.habits))
    )
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="该日期暂无记录")
    return serialize_daily_entry(entry)


@router.put("/{entry_date}", response_model=DailyEntryResponse)
def upsert_entry(
    entry_date: str,
    payload: DailyEntryUpsertRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
):
    try:
        parsed = parse_iso_date(entry_date)
        validate_not_future_hk(parsed)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    weight_grams: int | None = None
    if payload.weight_kg is not None:
        try:
            weight_grams = parse_weight_kg_to_grams(
                payload.weight_kg,
                min_grams=settings.MIN_WEIGHT_GRAMS,
                max_grams=settings.MAX_WEIGHT_GRAMS,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from exc

    # Resolve habit snapshots strictly scoped to current user
    habit_snapshots: list[tuple[str | None, str, bool]] = []
    if payload.habits:
        def_ids = [h.habit_definition_id for h in payload.habits if h.habit_definition_id]
        defs_by_id: dict[str, HabitDefinition] = {}
        if def_ids:
            defs = db.scalars(
                select(HabitDefinition).where(
                    HabitDefinition.user_id == auth.user.id,
                    HabitDefinition.id.in_(def_ids),
                )
            ).all()
            defs_by_id = {d.id: d for d in defs}

        for item in payload.habits:
            if not item.completed:
                # Unchecked/unfilled items are not recorded as zero or "missed".
                continue
            if item.habit_definition_id:
                habit_def = defs_by_id.get(item.habit_definition_id)
                if habit_def is None:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="包含不属于当前账户的习惯项",
                    )
                habit_snapshots.append((habit_def.id, habit_def.name, True))
            elif item.habit_name and item.habit_name.strip():
                habit_snapshots.append((None, item.habit_name.strip()[:40], True))

    date_iso = parsed.isoformat()
    existing = db.scalar(
        select(DailyEntry)
        .where(
            DailyEntry.user_id == auth.user.id,
            DailyEntry.entry_date == date_iso,
        )
        .options(selectinload(DailyEntry.habits))
    )

    now = utc_now()
    if existing is None:
        if payload.expected_version is not None and payload.expected_version > 0:
            return JSONResponse(
                status_code=status.HTTP_409_CONFLICT,
                content={
                    "code": "VERSION_CONFLICT",
                    "detail": "该日期记录已被其他设备删除，请确认后重新保存",
                    "current": None,
                },
            )
        entry = DailyEntry(
            user_id=auth.user.id,
            entry_date=date_iso,
            weight_grams=weight_grams,
            mood=payload.mood,
            note=payload.note,
            version=1,
            created_at=now,
            updated_at=now,
        )
        for def_id, snap_name, completed in habit_snapshots:
            entry.habits.append(
                DailyHabit(
                    habit_definition_id=def_id,
                    habit_name_snapshot=snap_name,
                    completed=completed,
                    created_at=now,
                )
            )
        db.add(entry)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            latest = db.scalar(
                select(DailyEntry)
                .where(DailyEntry.user_id == auth.user.id, DailyEntry.entry_date == date_iso)
                .options(selectinload(DailyEntry.habits))
            )
            return JSONResponse(
                status_code=status.HTTP_409_CONFLICT,
                content={
                    "code": "VERSION_CONFLICT",
                    "detail": "该日期已存在记录，请刷新后确认更新",
                    "current": serialize_daily_entry(latest).model_dump(mode="json")
                    if latest
                    else None,
                },
            )
        db.refresh(entry)
        return serialize_daily_entry(entry)

    # Existing record: enforce version match (no silent overwrite)
    if payload.expected_version != existing.version:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "code": "VERSION_CONFLICT",
                "detail": "该日期记录已在其他设备更新或已存在旧记录，请确认最新版本后再保存",
                "current": serialize_daily_entry(existing).model_dump(mode="json"),
            },
        )

    existing.weight_grams = weight_grams
    existing.mood = payload.mood
    existing.note = payload.note
    existing.version += 1
    existing.updated_at = now
    existing.habits.clear()
    db.flush()
    for def_id, snap_name, completed in habit_snapshots:
        existing.habits.append(
            DailyHabit(
                habit_definition_id=def_id,
                habit_name_snapshot=snap_name,
                completed=completed,
                created_at=now,
            )
        )
    db.commit()
    db.refresh(existing)
    return serialize_daily_entry(existing)


@router.delete("/{entry_date}")
def delete_entry(
    entry_date: str,
    expected_version: int = Query(..., ge=1),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    try:
        parsed = parse_iso_date(entry_date)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    existing = db.scalar(
        select(DailyEntry)
        .where(
            DailyEntry.user_id == auth.user.id,
            DailyEntry.entry_date == parsed.isoformat(),
        )
        .options(selectinload(DailyEntry.habits))
    )
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="该日期暂无记录")

    if existing.version != expected_version:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "code": "VERSION_CONFLICT",
                "detail": "该记录已被其他设备更新，请刷新后再确认删除",
                "current": serialize_daily_entry(existing).model_dump(mode="json"),
            },
        )

    db.delete(existing)
    db.commit()
    return {"deleted": True, "entry_date": parsed.isoformat()}
