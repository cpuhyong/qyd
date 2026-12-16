from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import Settings
from app.deps import AuthContext, get_app_settings, get_current_auth, get_db
from app.models import DailyEntry, WeightGoal
from app.schemas import StatisticsResponse
from app.services.statistics import compute_statistics
from app.time_utils import hk_today, parse_iso_date

router = APIRouter(prefix="/statistics", tags=["statistics"])


@router.get("", response_model=StatisticsResponse)
def get_statistics(
    from_date: str | None = Query(default=None, alias="from"),
    to_date: str | None = Query(default=None, alias="to"),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> StatisticsResponse:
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
            detail=f"单次统计范围不能超过 {settings.MAX_QUERY_RANGE_DAYS} 天",
        )

    # Fetch 6 extra days before start for accurate 7-calendar-day rolling average
    fetch_start = start - timedelta(days=6)
    entries = list(
        db.scalars(
            select(DailyEntry)
            .where(
                DailyEntry.user_id == auth.user.id,
                DailyEntry.entry_date >= fetch_start.isoformat(),
                DailyEntry.entry_date <= end.isoformat(),
            )
            .options(selectinload(DailyEntry.habits))
            .order_by(DailyEntry.entry_date.asc())
        )
    )

    goals_enabled = auth.user.age_mode == "adult"
    active_goal: WeightGoal | None = None
    if goals_enabled:
        active_goal = db.scalar(
            select(WeightGoal)
            .where(
                WeightGoal.user_id == auth.user.id,
                WeightGoal.status == "active",
            )
            .order_by(WeightGoal.effective_from.desc())
            .limit(1)
        )

    return compute_statistics(
        from_date=start,
        to_date=end,
        entries=entries,
        goals_enabled=goals_enabled,
        active_goal=active_goal,
    )
