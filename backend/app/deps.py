from __future__ import annotations

from collections.abc import Generator
from dataclasses import dataclass
from datetime import timedelta

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import (
    HabitDefinition,
    PrivacyConsent,
    SessionRecord,
    User,
    UserAvatar,
)
from app.schemas import UserProfileResponse
from app.security import (
    SlidingWindowRateLimiter,
    constant_time_equals,
    generate_csrf_token,
    generate_session_token,
    hmac_digest,
    validate_same_origin,
)
from app.time_utils import ensure_utc, utc_now

PRESET_HABITS = (
    ("睡好觉", 10),
    ("喝够水", 20),
    ("有运动", 30),
    ("吃好饭", 40),
    ("放轻松", 50),
)


@dataclass
class AuthContext:
    user: User
    session: SessionRecord
    auth_via: str  # "bearer" | "cookie"


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_rate_limiter(request: Request) -> SlidingWindowRateLimiter:
    return request.app.state.rate_limiter


def get_db(request: Request) -> Generator[Session, None, None]:
    session_factory = request.app.state.session_factory
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def enforce_rate_limit(
    limiter: SlidingWindowRateLimiter,
    bucket: str,
    subject: str,
    limit: int,
    window_seconds: int = 60,
) -> None:
    if not limiter.check_and_record(
        f"{bucket}:{subject}", limit=limit, window_seconds=window_seconds
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="操作过于频繁，请稍后再试",
        )


def seed_default_habits(db: Session, user_id: str) -> None:
    existing = db.scalar(
        select(HabitDefinition.id).where(HabitDefinition.user_id == user_id).limit(1)
    )
    if existing is not None:
        return
    for name, order in PRESET_HABITS:
        db.add(
            HabitDefinition(
                user_id=user_id,
                name=name,
                is_preset=True,
                is_active=True,
                sort_order=order,
            )
        )


def serialize_user_profile(db: Session, user: User, settings: Settings) -> UserProfileResponse:
    latest_consent = db.scalar(
        select(PrivacyConsent)
        .where(
            PrivacyConsent.user_id == user.id,
            PrivacyConsent.consent_type == "privacy_policy",
        )
        .order_by(PrivacyConsent.accepted_at.desc())
        .limit(1)
    )
    return UserProfileResponse(
        id=user.id,
        nickname=user.nickname,
        has_avatar=db.scalar(select(UserAvatar.user_id).where(UserAvatar.user_id == user.id))
        is not None,
        age_mode=user.age_mode,  # type: ignore[arg-type]
        goals_enabled=(user.age_mode == "adult"),
        hide_weight_on_home=user.hide_weight_on_home,
        hide_goal_line_on_trend=user.hide_goal_line_on_trend,
        reminder_enabled=user.reminder_enabled,
        privacy_policy_version=settings.PRIVACY_POLICY_VERSION,
        privacy_consented_version=latest_consent.consent_version if latest_consent else None,
        privacy_consented_at=latest_consent.accepted_at if latest_consent else None,
        created_at=user.created_at,
    )


def create_user_session(
    *,
    db: Session,
    settings: Settings,
    user: User,
    client_type: str,
    device_label: str,
) -> tuple[SessionRecord, str, str | None]:
    now = utc_now()
    raw_token = generate_session_token()
    token_hash = hmac_digest(settings.SESSION_SECRET, raw_token)
    csrf_token = generate_csrf_token() if client_type == "h5" else None
    csrf_hash = hmac_digest(settings.SESSION_SECRET, csrf_token) if csrf_token else None

    session_record = SessionRecord(
        user_id=user.id,
        token_hash=token_hash,
        csrf_token_hash=csrf_hash,
        client_type=client_type,
        device_label=device_label[:120]
        or ("微信小程序" if client_type == "mp_weixin" else "手机浏览器"),
        expires_at=now + timedelta(days=settings.SESSION_TTL_DAYS),
        last_seen_at=now,
    )
    db.add(session_record)
    db.flush()
    return session_record, raw_token, csrf_token


def set_h5_session_cookies(
    *,
    response: Response,
    settings: Settings,
    raw_token: str,
    csrf_token: str,
) -> None:
    max_age = settings.SESSION_TTL_DAYS * 86400
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=raw_token,
        max_age=max_age,
        httponly=True,
        secure=settings.effective_cookie_secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=max_age,
        httponly=False,
        secure=settings.effective_cookie_secure,
        samesite="lax",
        path="/",
    )


def clear_h5_session_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(key=settings.SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(key=settings.CSRF_COOKIE_NAME, path="/")


def get_current_auth(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AuthContext:
    auth_header = request.headers.get("authorization", "")
    raw_token: str | None = None
    auth_via: str | None = None

    if auth_header.lower().startswith("bearer "):
        candidate = auth_header[7:].strip()
        if candidate:
            raw_token = candidate
            auth_via = "bearer"
    else:
        cookie_token = request.cookies.get(settings.SESSION_COOKIE_NAME)
        if cookie_token:
            raw_token = cookie_token
            auth_via = "cookie"

    if not raw_token or not auth_via:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="尚未登录或会话已失效，请重新登录",
        )

    token_hash = hmac_digest(settings.SESSION_SECRET, raw_token)
    session_record = db.scalar(select(SessionRecord).where(SessionRecord.token_hash == token_hash))
    now = utc_now()
    if (
        session_record is None
        or session_record.revoked_at is not None
        or ensure_utc(session_record.expires_at) <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="登录会话已过期或已撤销，请重新登录",
        )

    # H5 cookie sessions must verify Origin and CSRF token on state-changing requests
    if auth_via == "cookie" and request.method.upper() not in ("GET", "HEAD", "OPTIONS"):
        request_origin = f"{request.url.scheme}://{request.url.netloc}"
        if not validate_same_origin(
            origin_header=request.headers.get("origin"),
            referer_header=request.headers.get("referer"),
            allowed_origins=settings.allowed_origins_list,
            request_origin=request_origin,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="请求来源校验未通过",
            )
        csrf_header = request.headers.get("x-csrf-token", "")
        if not csrf_header or not session_record.csrf_token_hash:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="缺少有效的 CSRF 防护凭证",
            )
        header_hash = hmac_digest(settings.SESSION_SECRET, csrf_header)
        if not constant_time_equals(header_hash, session_record.csrf_token_hash):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF 防护凭证校验失败",
            )

    user = db.get(User, session_record.user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="账户不存在或已注销",
        )

    session_record.last_seen_at = now
    db.commit()
    return AuthContext(user=user, session=session_record, auth_via=auth_via)
