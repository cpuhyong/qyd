from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.config import get_settings
from app.time_utils import parse_iso_date

WEIGHT_PATTERN = re.compile(r"^\d{1,3}(\.\d)?$")
INVITE_SOURCE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,48}$")
ALLOWED_MOODS = ("calm", "happy", "neutral", "tired", "stressed")
ALLOWED_AGE_MODES = ("unconfirmed", "minor", "adult")
ALLOWED_GOAL_STATUSES = ("active", "paused", "cancelled", "superseded")


def parse_weight_kg_to_grams(
    raw: object,
    min_grams: int | None = None,
    max_grams: int | None = None,
) -> int:
    settings = get_settings()
    low = settings.MIN_WEIGHT_GRAMS if min_grams is None else min_grams
    high = settings.MAX_WEIGHT_GRAMS if max_grams is None else max_grams

    if not isinstance(raw, str):
        raise ValueError("体重须为定点十进制字符串（单位 kg，最多一位小数，例如 '62.5'）")
    cleaned = raw.strip()
    if not WEIGHT_PATTERN.match(cleaned):
        raise ValueError("体重格式无效，须为正数且最多一位小数（例如 '62.5'）")
    try:
        dec = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError("体重格式无效") from exc
    if not dec.is_finite():
        raise ValueError("体重须为有限数值")
    grams = int(dec * Decimal(1000))
    if grams < low or grams > high:
        raise ValueError(f"体重须在 {grams_to_kg_str(low)} kg 至 {grams_to_kg_str(high)} kg 之间")
    return grams


def grams_to_kg_str(grams: int) -> str:
    kg = (Decimal(grams) / Decimal(1000)).quantize(Decimal("0.1"))
    return f"{kg:.1f}"


class UserProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    nickname: str | None
    has_avatar: bool = False
    age_mode: Literal["unconfirmed", "minor", "adult"]
    goals_enabled: bool
    hide_weight_on_home: bool
    hide_goal_line_on_trend: bool
    reminder_enabled: bool
    privacy_policy_version: str
    privacy_consented_version: str | None
    privacy_consented_at: datetime | None
    created_at: datetime


class AvatarUploadRequest(BaseModel):
    content_type: Literal["image/jpeg", "image/png"]
    data_base64: str = Field(min_length=1, max_length=900_000)


class AvatarResponse(BaseModel):
    content_type: Literal["image/jpeg", "image/png"]
    data_base64: str
    updated_at: datetime


class UpdateProfileRequest(BaseModel):
    nickname: str | None = Field(default=None, max_length=40)
    age_mode: Literal["unconfirmed", "minor", "adult"] | None = None
    hide_weight_on_home: bool | None = None
    hide_goal_line_on_trend: bool | None = None
    reminder_enabled: bool | None = None

    @field_validator("nickname")
    @classmethod
    def clean_nickname(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        return trimmed if trimmed else None


class PrivacyConsentRequest(BaseModel):
    consent_type: Literal["privacy_policy", "age_declaration"] = "privacy_policy"
    consent_version: str = Field(min_length=1, max_length=32)


class PrivacyConsentResponse(BaseModel):
    id: str
    consent_type: str
    consent_version: str
    accepted_at: datetime


class WechatLoginRequest(BaseModel):
    code: str = Field(min_length=1, max_length=256)
    device_label: str = Field(default="微信小程序", max_length=120)
    privacy_consent_version: str | None = Field(default=None, max_length=32)
    invite_source: str | None = Field(default=None, max_length=48)

    @field_validator("invite_source")
    @classmethod
    def validate_invite_source(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        cleaned = value.strip()
        if not INVITE_SOURCE_PATTERN.match(cleaned):
            raise ValueError("来源标识格式无效")
        return cleaned


class DevLoginRequest(BaseModel):
    dev_user_key: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    client_type: Literal["mp_weixin", "h5"] = "mp_weixin"
    device_label: str = Field(default="本地开发调试", max_length=120)
    privacy_consent_version: str | None = Field(default=None, max_length=32)
    invite_source: str | None = Field(default=None, max_length=48)


class AuthSessionResponse(BaseModel):
    session_id: str
    session_token: str | None = None
    csrf_token: str | None = None
    client_type: Literal["mp_weixin", "h5"]
    expires_at: datetime
    user: UserProfileResponse


class PairingCreateRequest(BaseModel):
    device_label: str = Field(default="手机浏览器", max_length=120)


class PairingCreateResponse(BaseModel):
    pairing_id: str
    pairing_code: str
    claim_secret: str
    device_label: str
    expires_at: datetime


class PairingCodeRequest(BaseModel):
    pairing_code: str = Field(min_length=4, max_length=16)


class PairingInspectResponse(BaseModel):
    pairing_id: str
    device_label: str
    status: str
    expires_at: datetime


class PairingConfirmResponse(BaseModel):
    pairing_id: str
    device_label: str
    status: str
    confirmed_at: datetime


class PairingClaimRequest(BaseModel):
    claim_secret: str = Field(min_length=16, max_length=128)


class PairingClaimResponse(BaseModel):
    status: Literal["pending", "claimed", "expired", "cancelled"]
    session_id: str | None = None
    csrf_token: str | None = None
    expires_at: datetime | None = None
    user: UserProfileResponse | None = None


class SessionItemResponse(BaseModel):
    id: str
    client_type: str
    device_label: str
    is_current: bool
    expires_at: datetime
    last_seen_at: datetime
    created_at: datetime


class HabitDefinitionCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    sort_order: int = Field(default=100, ge=0, le=9999)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("习惯名称不能为空")
        return trimmed


class HabitDefinitionUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=40)
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=9999)
    expected_version: int = Field(ge=1)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("习惯名称不能为空")
        return trimmed


class HabitDefinitionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    is_preset: bool
    is_active: bool
    sort_order: int
    version: int
    created_at: datetime
    updated_at: datetime


class DailyHabitInput(BaseModel):
    habit_definition_id: str | None = Field(default=None, max_length=36)
    habit_name: str | None = Field(default=None, max_length=40)
    completed: bool = True


class DailyHabitSnapshotResponse(BaseModel):
    id: str
    habit_definition_id: str | None
    habit_name_snapshot: str
    completed: bool


class DailyEntryUpsertRequest(BaseModel):
    weight_kg: str | None = None
    mood: Literal["calm", "happy", "neutral", "tired", "stressed"] | None = None
    note: str | None = Field(default=None, max_length=500)
    habits: list[DailyHabitInput] = Field(default_factory=list, max_length=50)
    expected_version: int | None = Field(default=None, ge=0)

    @field_validator("weight_kg", mode="before")
    @classmethod
    def validate_weight_kg(cls, value: object) -> str | None:
        if value is None:
            return None
        if isinstance(value, str) and not value.strip():
            return None
        grams = parse_weight_kg_to_grams(value)
        return grams_to_kg_str(grams)

    @field_validator("note")
    @classmethod
    def strip_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        return trimmed if trimmed else None


class DailyEntryResponse(BaseModel):
    id: str
    entry_date: str
    weight_kg: str | None
    weight_grams: int | None
    mood: str | None
    note: str | None
    habits: list[DailyHabitSnapshotResponse]
    version: int
    created_at: datetime
    updated_at: datetime


class WeightGoalCreateRequest(BaseModel):
    target_weight_kg: str
    target_date: str | None = None
    note: str | None = Field(default=None, max_length=200)

    @field_validator("target_weight_kg", mode="before")
    @classmethod
    def validate_target_weight(cls, value: object) -> str:
        grams = parse_weight_kg_to_grams(value)
        return grams_to_kg_str(grams)

    @field_validator("target_date")
    @classmethod
    def validate_target_date(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        parsed = parse_iso_date(value.strip())
        return parsed.isoformat()

    @field_validator("note")
    @classmethod
    def clean_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        return trimmed if trimmed else None


class WeightGoalActionRequest(BaseModel):
    expected_version: int = Field(ge=1)
    target_weight_kg: str | None = None
    target_date: str | None = None
    clear_target_date: bool = False
    note: str | None = Field(default=None, max_length=200)

    @field_validator("target_weight_kg", mode="before")
    @classmethod
    def validate_target_weight(cls, value: object) -> str | None:
        if value is None:
            return None
        grams = parse_weight_kg_to_grams(value)
        return grams_to_kg_str(grams)

    @field_validator("target_date")
    @classmethod
    def validate_target_date(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        parsed = parse_iso_date(value.strip())
        return parsed.isoformat()


class WeightGoalResponse(BaseModel):
    id: str
    target_weight_kg: str
    target_weight_grams: int
    target_date: str | None
    status: str
    effective_from: datetime
    effective_to: datetime | None
    previous_goal_id: str | None
    note: str | None
    version: int
    created_at: datetime
    updated_at: datetime


class WeightGoalsBundleResponse(BaseModel):
    goals_enabled: bool
    age_mode: str
    active_goal: WeightGoalResponse | None
    history: list[WeightGoalResponse]


class JournalCreateRequest(BaseModel):
    entry_date: str
    title: str | None = Field(default=None, max_length=120)
    content: str = Field(min_length=1, max_length=10000)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)

    @field_validator("entry_date")
    @classmethod
    def validate_date(cls, value: str) -> str:
        return parse_iso_date(value.strip()).isoformat()

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        return trimmed if trimmed else None

    @field_validator("content")
    @classmethod
    def clean_content(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("日记正文不能为空")
        return trimmed


class JournalUpdateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    content: str = Field(min_length=1, max_length=10000)
    expected_version: int = Field(ge=1)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        return trimmed if trimmed else None

    @field_validator("content")
    @classmethod
    def clean_content(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("日记正文不能为空")
        return trimmed


class JournalResponse(BaseModel):
    id: str
    entry_date: str
    title: str | None
    content: str
    version: int
    created_at: datetime
    updated_at: datetime


class StatisticsPointResponse(BaseModel):
    date: str
    weight_kg: str | None
    rolling_7d_avg_kg: str | None
    rolling_7d_sample_count: int
    mood: str | None
    habits_logged: list[str]


class PeriodChangeResponse(BaseModel):
    start_date: str
    start_weight_kg: str
    end_date: str
    end_weight_kg: str
    delta_kg: str


class StatisticsResponse(BaseModel):
    from_date: str
    to_date: str
    timezone: str
    total_days: int
    logged_entry_days: int
    weight_sample_count: int
    average_weight_kg: str | None
    period_change: PeriodChangeResponse | None
    goals_enabled: bool
    active_goal: WeightGoalResponse | None
    habit_counts: dict[str, int]
    mood_counts: dict[str, int]
    points: list[StatisticsPointResponse]


class AccountDeleteRequest(BaseModel):
    confirm_phrase: str = Field(min_length=1, max_length=64)


class AccountDeleteResponse(BaseModel):
    deleted: bool
    suppression_retain_until: datetime


class InviteCodeResponse(BaseModel):
    available: bool
    reason: str | None = None
    source: str
    landing_path: str
    h5_fallback_url: str
    image_base64: str | None = None
    content_type: str | None = None
