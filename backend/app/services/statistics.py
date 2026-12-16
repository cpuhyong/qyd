from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from app.models import DailyEntry, WeightGoal
from app.schemas import (
    PeriodChangeResponse,
    StatisticsPointResponse,
    StatisticsResponse,
    WeightGoalResponse,
    grams_to_kg_str,
)


def _mean_grams_to_kg_str(total_grams: int, count: int) -> str:
    kg = (Decimal(total_grams) / Decimal(count) / Decimal(1000)).quantize(
        Decimal("0.1"), rounding=ROUND_HALF_UP
    )
    return f"{kg:.1f}"


def _delta_grams_to_kg_str(delta_grams: int) -> str:
    kg = (Decimal(delta_grams) / Decimal(1000)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    if kg > 0:
        return f"+{kg:.1f}"
    return f"{kg:.1f}"


def serialize_goal(goal: WeightGoal) -> WeightGoalResponse:
    return WeightGoalResponse(
        id=goal.id,
        target_weight_kg=grams_to_kg_str(goal.target_weight_grams),
        target_weight_grams=goal.target_weight_grams,
        target_date=goal.target_date,
        status=goal.status,
        effective_from=goal.effective_from,
        effective_to=goal.effective_to,
        previous_goal_id=goal.previous_goal_id,
        note=goal.note,
        version=goal.version,
        created_at=goal.created_at,
        updated_at=goal.updated_at,
    )


def compute_statistics(
    *,
    from_date: date,
    to_date: date,
    entries: list[DailyEntry],
    goals_enabled: bool,
    active_goal: WeightGoal | None,
) -> StatisticsResponse:
    entry_by_date: dict[date, DailyEntry] = {
        date.fromisoformat(entry.entry_date): entry for entry in entries
    }

    points: list[StatisticsPointResponse] = []
    measured_in_range: list[tuple[date, int]] = []
    habit_counter: Counter[str] = Counter()
    mood_counter: Counter[str] = Counter()
    logged_entry_days = 0

    current = from_date
    while current <= to_date:
        entry = entry_by_date.get(current)
        weight_kg: str | None = None
        mood: str | None = None
        habits_logged: list[str] = []

        if entry is not None:
            logged_entry_days += 1
            if entry.weight_grams is not None:
                weight_kg = grams_to_kg_str(entry.weight_grams)
                measured_in_range.append((current, entry.weight_grams))
            if entry.mood:
                mood = entry.mood
                mood_counter[entry.mood] += 1
            for habit in entry.habits:
                if habit.completed:
                    habits_logged.append(habit.habit_name_snapshot)
                    habit_counter[habit.habit_name_snapshot] += 1

        # 7 calendar days rolling average: [current - 6 days, current], actual measurements only
        window_grams: list[int] = []
        for offset in range(7):
            day = current - timedelta(days=offset)
            day_entry = entry_by_date.get(day)
            if day_entry is not None and day_entry.weight_grams is not None:
                window_grams.append(day_entry.weight_grams)

        rolling_count = len(window_grams)
        rolling_avg = (
            _mean_grams_to_kg_str(sum(window_grams), rolling_count) if rolling_count else None
        )

        points.append(
            StatisticsPointResponse(
                date=current.isoformat(),
                weight_kg=weight_kg,
                rolling_7d_avg_kg=rolling_avg,
                rolling_7d_sample_count=rolling_count,
                mood=mood,
                habits_logged=habits_logged,
            )
        )
        current += timedelta(days=1)

    sample_count = len(measured_in_range)
    average_weight_kg = (
        _mean_grams_to_kg_str(sum(g for _, g in measured_in_range), sample_count)
        if sample_count > 0
        else None
    )

    period_change: PeriodChangeResponse | None = None
    if sample_count >= 2:
        start_d, start_g = measured_in_range[0]
        end_d, end_g = measured_in_range[-1]
        period_change = PeriodChangeResponse(
            start_date=start_d.isoformat(),
            start_weight_kg=grams_to_kg_str(start_g),
            end_date=end_d.isoformat(),
            end_weight_kg=grams_to_kg_str(end_g),
            delta_kg=_delta_grams_to_kg_str(end_g - start_g),
        )

    total_days = (to_date - from_date).days + 1
    goal_resp = serialize_goal(active_goal) if (goals_enabled and active_goal is not None) else None

    return StatisticsResponse(
        from_date=from_date.isoformat(),
        to_date=to_date.isoformat(),
        timezone="Asia/Hong_Kong",
        total_days=total_days,
        logged_entry_days=logged_entry_days,
        weight_sample_count=sample_count,
        average_weight_kg=average_weight_kg,
        period_change=period_change,
        goals_enabled=goals_enabled,
        active_goal=goal_resp,
        habit_counts=dict(habit_counter),
        mood_counts=dict(mood_counter),
        points=points,
    )
