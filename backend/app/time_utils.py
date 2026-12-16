from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

HK_TZ = ZoneInfo("Asia/Hong_Kong")


def utc_now() -> datetime:
    return datetime.now(UTC)


def ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def hk_today(now_utc: datetime | None = None) -> date:
    current = ensure_utc(now_utc) if now_utc is not None else utc_now()
    return current.astimezone(HK_TZ).date()


def parse_iso_date(value: str) -> date:
    if not isinstance(value, str) or len(value) != 10:
        raise ValueError("日期格式须为 YYYY-MM-DD")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("日期无效，请使用 YYYY-MM-DD 格式") from exc


def validate_not_future_hk(target: date, now_utc: datetime | None = None) -> None:
    today = hk_today(now_utc)
    if target > today:
        raise ValueError("不能将未来日期保存为已发生的记录")
