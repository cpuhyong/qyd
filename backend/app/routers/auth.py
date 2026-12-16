from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings
from app.deps import (
    AuthContext,
    clear_h5_session_cookies,
    create_user_session,
    enforce_rate_limit,
    get_app_settings,
    get_client_ip,
    get_current_auth,
    get_db,
    get_rate_limiter,
    seed_default_habits,
    serialize_user_profile,
    set_h5_session_cookies,
)
from app.models import AuthIdentity, PairingRequest, PrivacyConsent, User
from app.schemas import (
    AuthSessionResponse,
    DevLoginRequest,
    PairingClaimRequest,
    PairingClaimResponse,
    PairingCodeRequest,
    PairingConfirmResponse,
    PairingCreateRequest,
    PairingCreateResponse,
    PairingInspectResponse,
    WechatLoginRequest,
)
from app.security import (
    SlidingWindowRateLimiter,
    constant_time_equals,
    generate_claim_secret,
    generate_pairing_code,
    hmac_digest,
    normalize_pairing_code,
)
from app.services.wechat import WeChatAuthError, WeChatClient
from app.time_utils import ensure_utc, utc_now

router = APIRouter(prefix="/auth", tags=["auth"])


def _find_or_create_user(
    *,
    db: Session,
    provider: str,
    app_id: str,
    provider_user_id: str,
    privacy_consent_version: str | None,
    invite_source: str | None,
) -> User:
    identity = db.scalar(
        select(AuthIdentity).where(
            AuthIdentity.provider == provider,
            AuthIdentity.app_id == app_id,
            AuthIdentity.provider_user_id == provider_user_id,
        )
    )
    if identity is not None:
        user = db.get(User, identity.user_id)
        if user is not None:
            if privacy_consent_version:
                _record_privacy_consent_if_new(db, user.id, privacy_consent_version)
            return user

    user = User(age_mode="unconfirmed", invite_source=invite_source)
    db.add(user)
    db.flush()

    db.add(
        AuthIdentity(
            user_id=user.id,
            provider=provider,
            app_id=app_id,
            provider_user_id=provider_user_id,
        )
    )
    seed_default_habits(db, user.id)
    if privacy_consent_version:
        _record_privacy_consent_if_new(db, user.id, privacy_consent_version)
    db.flush()
    return user


def _record_privacy_consent_if_new(db: Session, user_id: str, version: str) -> None:
    existing = db.scalar(
        select(PrivacyConsent).where(
            PrivacyConsent.user_id == user_id,
            PrivacyConsent.consent_type == "privacy_policy",
            PrivacyConsent.consent_version == version,
        )
    )
    if existing is None:
        db.add(
            PrivacyConsent(
                user_id=user_id,
                consent_type="privacy_policy",
                consent_version=version,
            )
        )


@router.post("/wechat", response_model=AuthSessionResponse)
async def wechat_login(
    payload: WechatLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
) -> AuthSessionResponse:
    enforce_rate_limit(
        limiter, "auth_wechat", get_client_ip(request), settings.RATE_LIMIT_AUTH_PER_MIN
    )
    client = WeChatClient(settings)
    try:
        identity = await client.code_to_session(payload.code)
    except WeChatAuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    try:
        user = _find_or_create_user(
            db=db,
            provider=identity.provider,
            app_id=identity.app_id,
            provider_user_id=identity.provider_user_id,
            privacy_consent_version=payload.privacy_consent_version,
            invite_source=payload.invite_source,
        )
        session_record, raw_token, _ = create_user_session(
            db=db,
            settings=settings,
            user=user,
            client_type="mp_weixin",
            device_label=payload.device_label,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="登录初始化并发冲突，请重试"
        ) from exc

    return AuthSessionResponse(
        session_id=session_record.id,
        session_token=raw_token,
        csrf_token=None,
        client_type="mp_weixin",
        expires_at=session_record.expires_at,
        user=serialize_user_profile(db, user, settings),
    )


@router.post("/dev-login", response_model=AuthSessionResponse)
def dev_login(
    payload: DevLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
) -> AuthSessionResponse:
    if not settings.is_dev_auth_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="开发模拟登录未启用，生产环境仅允许微信登录与正式配对",
        )
    enforce_rate_limit(
        limiter, "auth_dev", get_client_ip(request), settings.RATE_LIMIT_AUTH_PER_MIN
    )

    user = _find_or_create_user(
        db=db,
        provider="dev_mock",
        app_id="dev_local",
        provider_user_id=payload.dev_user_key,
        privacy_consent_version=payload.privacy_consent_version,
        invite_source=payload.invite_source,
    )
    session_record, raw_token, csrf_token = create_user_session(
        db=db,
        settings=settings,
        user=user,
        client_type=payload.client_type,
        device_label=payload.device_label,
    )
    db.commit()

    if payload.client_type == "h5":
        assert csrf_token is not None
        set_h5_session_cookies(
            response=response,
            settings=settings,
            raw_token=raw_token,
            csrf_token=csrf_token,
        )
        return AuthSessionResponse(
            session_id=session_record.id,
            session_token=None,
            csrf_token=csrf_token,
            client_type="h5",
            expires_at=session_record.expires_at,
            user=serialize_user_profile(db, user, settings),
        )

    return AuthSessionResponse(
        session_id=session_record.id,
        session_token=raw_token,
        csrf_token=None,
        client_type="mp_weixin",
        expires_at=session_record.expires_at,
        user=serialize_user_profile(db, user, settings),
    )


@router.post("/logout")
def logout(
    response: Response,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, bool]:
    auth.session.revoked_at = utc_now()
    db.commit()
    if auth.auth_via == "cookie":
        clear_h5_session_cookies(response, settings)
    return {"logged_out": True}


@router.post("/pairings", response_model=PairingCreateResponse, status_code=status.HTTP_201_CREATED)
def create_pairing(
    payload: PairingCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
) -> PairingCreateResponse:
    enforce_rate_limit(
        limiter,
        "pairing_create",
        get_client_ip(request),
        settings.RATE_LIMIT_PAIRING_CREATE_PER_MIN,
    )
    now = utc_now()
    expires_at = now + timedelta(seconds=settings.PAIRING_TTL_SECONDS)

    for _ in range(5):
        code = generate_pairing_code(6)
        claim_secret = generate_claim_secret()
        code_hash = hmac_digest(settings.SESSION_SECRET, f"pair_code:{code}")
        claim_secret_hash = hmac_digest(settings.SESSION_SECRET, f"pair_claim:{claim_secret}")

        pairing = PairingRequest(
            code_hash=code_hash,
            claim_secret_hash=claim_secret_hash,
            device_label=payload.device_label.strip()[:120] or "手机浏览器",
            status="pending",
            attempt_count=0,
            max_attempts=settings.PAIRING_MAX_ATTEMPTS,
            expires_at=expires_at,
        )
        db.add(pairing)
        try:
            db.commit()
            return PairingCreateResponse(
                pairing_id=pairing.id,
                pairing_code=code,
                claim_secret=claim_secret,
                device_label=pairing.device_label,
                expires_at=pairing.expires_at,
            )
        except IntegrityError:
            db.rollback()

    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="配对码生成繁忙，请重试",
    )


def _lookup_valid_pairing_by_code(
    *,
    db: Session,
    settings: Settings,
    raw_code: str,
) -> PairingRequest:
    normalized = normalize_pairing_code(raw_code)
    if len(normalized) < 4:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="配对码无效或已过期",
        )
    code_hash = hmac_digest(settings.SESSION_SECRET, f"pair_code:{normalized}")
    pairing = db.scalar(select(PairingRequest).where(PairingRequest.code_hash == code_hash))
    if pairing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="配对码无效或已过期",
        )

    now = utc_now()
    if pairing.status == "pending" and ensure_utc(pairing.expires_at) <= now:
        pairing.status = "expired"
        db.commit()

    if pairing.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="配对码已使用、已取消或已过期",
        )
    if pairing.attempt_count >= pairing.max_attempts:
        pairing.status = "expired"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="配对码尝试次数过多，已失效",
        )
    return pairing


@router.post("/pairings/inspect", response_model=PairingInspectResponse)
def inspect_pairing(
    payload: PairingCodeRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
) -> PairingInspectResponse:
    if auth.session.client_type != "mp_weixin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="请在已登录的微信小程序中确认配对",
        )
    enforce_rate_limit(
        limiter,
        "pairing_confirm",
        f"{auth.user.id}:{get_client_ip(request)}",
        settings.RATE_LIMIT_PAIRING_CONFIRM_PER_MIN,
    )
    pairing = _lookup_valid_pairing_by_code(db=db, settings=settings, raw_code=payload.pairing_code)
    return PairingInspectResponse(
        pairing_id=pairing.id,
        device_label=pairing.device_label,
        status=pairing.status,
        expires_at=pairing.expires_at,
    )


@router.post("/pairings/confirm", response_model=PairingConfirmResponse)
def confirm_pairing(
    payload: PairingCodeRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
) -> PairingConfirmResponse:
    if auth.session.client_type != "mp_weixin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="仅已登录的微信小程序可确认网页配对",
        )
    enforce_rate_limit(
        limiter,
        "pairing_confirm",
        f"{auth.user.id}:{get_client_ip(request)}",
        settings.RATE_LIMIT_PAIRING_CONFIRM_PER_MIN,
    )

    pairing = _lookup_valid_pairing_by_code(db=db, settings=settings, raw_code=payload.pairing_code)
    now = utc_now()
    pairing.status = "confirmed"
    pairing.confirmed_by_user_id = auth.user.id
    pairing.confirmed_at = now
    db.commit()

    return PairingConfirmResponse(
        pairing_id=pairing.id,
        device_label=pairing.device_label,
        status=pairing.status,
        confirmed_at=now,
    )


@router.post("/pairings/{pairing_id}/claim", response_model=PairingClaimResponse)
def claim_pairing(
    pairing_id: str,
    payload: PairingClaimRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
) -> PairingClaimResponse:
    enforce_rate_limit(
        limiter,
        "pairing_claim",
        f"{pairing_id}:{get_client_ip(request)}",
        settings.RATE_LIMIT_PAIRING_CLAIM_PER_MIN,
    )

    pairing = db.get(PairingRequest, pairing_id)
    if pairing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="配对请求不存在或已失效",
        )

    now = utc_now()
    if pairing.status in ("pending", "confirmed") and ensure_utc(pairing.expires_at) <= now:
        pairing.status = "expired"
        db.commit()

    if pairing.status == "expired":
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="配对请求已过期")
    if pairing.status == "cancelled":
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="配对请求已取消")
    if pairing.status == "claimed":
        raise HTTPException(
            status_code=status.HTTP_410_GONE, detail="配对请求已被领取，不能重复使用"
        )

    provided_hash = hmac_digest(settings.SESSION_SECRET, f"pair_claim:{payload.claim_secret}")
    if not constant_time_equals(provided_hash, pairing.claim_secret_hash):
        pairing.attempt_count += 1
        if pairing.attempt_count >= pairing.max_attempts:
            pairing.status = "expired"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="领取凭证无效，仅发起本次配对的浏览器可完成领取",
        )

    if pairing.status == "pending":
        return PairingClaimResponse(status="pending")

    if pairing.status != "confirmed" or not pairing.confirmed_by_user_id:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="配对状态无效")

    user = db.get(User, pairing.confirmed_by_user_id)
    if user is None:
        pairing.status = "expired"
        db.commit()
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="确认账户已注销")

    # Single-use transition to claimed
    pairing.status = "claimed"
    pairing.claimed_at = now
    session_record, raw_token, csrf_token = create_user_session(
        db=db,
        settings=settings,
        user=user,
        client_type="h5",
        device_label=pairing.device_label,
    )
    db.commit()

    assert csrf_token is not None
    set_h5_session_cookies(
        response=response,
        settings=settings,
        raw_token=raw_token,
        csrf_token=csrf_token,
    )
    return PairingClaimResponse(
        status="claimed",
        session_id=session_record.id,
        csrf_token=csrf_token,
        expires_at=session_record.expires_at,
        user=serialize_user_profile(db, user, settings),
    )


@router.post("/pairings/{pairing_id}/cancel")
def cancel_pairing(
    pairing_id: str,
    payload: PairingClaimRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, str]:
    pairing = db.get(PairingRequest, pairing_id)
    if pairing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="配对请求不存在")

    provided_hash = hmac_digest(settings.SESSION_SECRET, f"pair_claim:{payload.claim_secret}")
    if not constant_time_equals(provided_hash, pairing.claim_secret_hash):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权取消该配对请求")

    if pairing.status in ("pending", "confirmed"):
        pairing.status = "cancelled"
        db.commit()
    return {"status": pairing.status}
