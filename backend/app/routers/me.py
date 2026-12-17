from __future__ import annotations

import base64
import binascii
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.deps import (
    AuthContext,
    clear_h5_session_cookies,
    enforce_rate_limit,
    get_app_settings,
    get_current_auth,
    get_db,
    get_rate_limiter,
    serialize_user_profile,
)
from app.models import PrivacyConsent, SessionRecord, UserAvatar
from app.schemas import (
    AccountDeleteRequest,
    AccountDeleteResponse,
    AvatarResponse,
    AvatarUploadRequest,
    PrivacyConsentRequest,
    PrivacyConsentResponse,
    SessionItemResponse,
    UpdateProfileRequest,
    UserProfileResponse,
)
from app.security import SlidingWindowRateLimiter
from app.services.deletion import delete_account_and_suppress
from app.services.export import cleanup_temp_file, write_export_temp_file
from app.time_utils import ensure_utc, utc_now

router = APIRouter(tags=["account"])

ACCOUNT_DELETE_PHRASES = {"确认删除账户", "DELETE MY ACCOUNT"}

AVATAR_MAX_BYTES = 512 * 1024
_AVATAR_MAGIC = {
    "image/jpeg": b"\xff\xd8\xff",
    "image/png": b"\x89PNG\r\n\x1a\n",
}


@router.get("/me", response_model=UserProfileResponse)
def get_me(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> UserProfileResponse:
    return serialize_user_profile(db, auth.user, settings)


@router.patch("/me", response_model=UserProfileResponse)
def update_me(
    payload: UpdateProfileRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> UserProfileResponse:
    user = auth.user
    data = payload.model_dump(exclude_unset=True)

    if "nickname" in data:
        user.nickname = data["nickname"]
    if "age_mode" in data and data["age_mode"] is not None and data["age_mode"] != user.age_mode:
        user.age_mode = data["age_mode"]
        db.add(
            PrivacyConsent(
                user_id=user.id,
                consent_type="age_declaration",
                consent_version=data["age_mode"],
            )
        )
    if "hide_weight_on_home" in data and data["hide_weight_on_home"] is not None:
        user.hide_weight_on_home = data["hide_weight_on_home"]
    if "hide_goal_line_on_trend" in data and data["hide_goal_line_on_trend"] is not None:
        user.hide_goal_line_on_trend = data["hide_goal_line_on_trend"]
    if "reminder_enabled" in data and data["reminder_enabled"] is not None:
        user.reminder_enabled = data["reminder_enabled"]

    user.updated_at = utc_now()
    db.commit()
    return serialize_user_profile(db, user, settings)


@router.get("/me/avatar", response_model=AvatarResponse)
def get_avatar(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> AvatarResponse:
    avatar = db.get(UserAvatar, auth.user.id)
    if avatar is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="尚未设置头像")
    return AvatarResponse(
        content_type=avatar.content_type,  # type: ignore[arg-type]
        data_base64=base64.b64encode(avatar.data).decode("ascii"),
        updated_at=avatar.updated_at,
    )


@router.put("/me/avatar", response_model=UserProfileResponse)
def put_avatar(
    payload: AvatarUploadRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> UserProfileResponse:
    try:
        raw = base64.b64decode(payload.data_base64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="头像图片数据无效"
        ) from None
    if not raw or len(raw) > AVATAR_MAX_BYTES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="头像图片需小于 512KB")
    if not raw.startswith(_AVATAR_MAGIC[payload.content_type]):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="仅支持 JPEG 或 PNG 格式头像"
        )

    avatar = db.get(UserAvatar, auth.user.id)
    if avatar is None:
        db.add(UserAvatar(user_id=auth.user.id, content_type=payload.content_type, data=raw))
    else:
        avatar.content_type = payload.content_type
        avatar.data = raw
        avatar.updated_at = utc_now()
    db.commit()
    return serialize_user_profile(db, auth.user, settings)


@router.delete("/me/avatar", response_model=UserProfileResponse)
def delete_avatar(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> UserProfileResponse:
    avatar = db.get(UserAvatar, auth.user.id)
    if avatar is not None:
        db.delete(avatar)
        db.commit()
    return serialize_user_profile(db, auth.user, settings)


@router.get("/privacy-consents", response_model=list[PrivacyConsentResponse])
def list_privacy_consents(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[PrivacyConsentResponse]:
    rows = db.scalars(
        select(PrivacyConsent)
        .where(PrivacyConsent.user_id == auth.user.id)
        .order_by(PrivacyConsent.accepted_at.desc())
    ).all()
    return [
        PrivacyConsentResponse(
            id=r.id,
            consent_type=r.consent_type,
            consent_version=r.consent_version,
            accepted_at=r.accepted_at,
        )
        for r in rows
    ]


@router.post(
    "/privacy-consents",
    response_model=PrivacyConsentResponse,
    status_code=status.HTTP_201_CREATED,
)
def record_privacy_consent(
    payload: PrivacyConsentRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> PrivacyConsentResponse:
    consent = PrivacyConsent(
        user_id=auth.user.id,
        consent_type=payload.consent_type,
        consent_version=payload.consent_version,
    )
    db.add(consent)
    db.commit()
    return PrivacyConsentResponse(
        id=consent.id,
        consent_type=consent.consent_type,
        consent_version=consent.consent_version,
        accepted_at=consent.accepted_at,
    )


@router.get("/sessions", response_model=list[SessionItemResponse])
def list_sessions(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[SessionItemResponse]:
    now = utc_now()
    sessions = db.scalars(
        select(SessionRecord)
        .where(
            SessionRecord.user_id == auth.user.id,
            SessionRecord.revoked_at.is_(None),
        )
        .order_by(SessionRecord.last_seen_at.desc())
    ).all()

    return [
        SessionItemResponse(
            id=s.id,
            client_type=s.client_type,
            device_label=s.device_label,
            is_current=(s.id == auth.session.id),
            expires_at=s.expires_at,
            last_seen_at=s.last_seen_at,
            created_at=s.created_at,
        )
        for s in sessions
        if ensure_utc(s.expires_at) > now
    ]


@router.delete("/sessions/{session_id}")
def revoke_session(
    session_id: str,
    response: Response,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, bool]:
    target = db.scalar(
        select(SessionRecord).where(
            SessionRecord.id == session_id,
            SessionRecord.user_id == auth.user.id,
        )
    )
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="会话不存在")
    if target.revoked_at is None:
        target.revoked_at = utc_now()
        db.commit()
    if target.id == auth.session.id and auth.auth_via == "cookie":
        clear_h5_session_cookies(response, settings)
    return {"revoked": True}


@router.get("/export")
def export_user_data(
    background_tasks: BackgroundTasks,
    format: Literal["json", "csv"] = Query(default="json"),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    limiter: SlidingWindowRateLimiter = Depends(get_rate_limiter),
) -> FileResponse:
    enforce_rate_limit(limiter, "export", auth.user.id, settings.RATE_LIMIT_EXPORT_PER_MIN)
    temp_path = write_export_temp_file(db=db, user=auth.user, export_format=format)
    background_tasks.add_task(cleanup_temp_file, temp_path)

    media_type = (
        "application/json; charset=utf-8" if format == "json" else "text/csv; charset=utf-8"
    )
    filename = f"qingyidian-export.{format}"
    return FileResponse(
        path=temp_path,
        media_type=media_type,
        filename=filename,
        headers={
            "Cache-Control": "no-store, private",
            "Pragma": "no-cache",
        },
    )


@router.delete("/account", response_model=AccountDeleteResponse)
def delete_account(
    payload: AccountDeleteRequest,
    response: Response,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AccountDeleteResponse:
    if payload.confirm_phrase.strip() not in ACCOUNT_DELETE_PHRASES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="请输入“确认删除账户”以完成最终确认",
        )

    retain_until = delete_account_and_suppress(
        db=db,
        user=auth.user,
        suppression_db_path=settings.SUPPRESSION_DB_PATH,
        suppression_key=settings.effective_suppression_key,
        retention_days=settings.DELETION_SUPPRESSION_RETENTION_DAYS,
    )
    if auth.auth_via == "cookie":
        clear_h5_session_cookies(response, settings)

    return AccountDeleteResponse(deleted=True, suppression_retain_until=retain_until)
