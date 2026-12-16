from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.config import Settings
from app.deps import get_app_settings
from app.schemas import InviteCodeResponse
from app.services.wechat import WeChatClient, encode_image_base64

router = APIRouter(prefix="/invites", tags=["invites"])

SAFE_SOURCE_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")


@router.get("/code", response_model=InviteCodeResponse)
async def get_invite_code(
    source: str = Query(default="poster_v1", max_length=32),
    settings: Settings = Depends(get_app_settings),
) -> InviteCodeResponse:
    """Return a generic invite landing entry or mini-program code.

    Invite codes carry only a non-sensitive source tag and never link to any private user data
    or pairing credentials.
    """
    cleaned = source.strip()
    if not SAFE_SOURCE_RE.match(cleaned):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="来源标识仅允许字母、数字、下划线或短横线",
        )

    landing_path = f"pages/invite/index?src={cleaned}"
    h5_fallback_url = f"{settings.PUBLIC_H5_ORIGIN.rstrip('/')}/#/pages/invite/index?src={cleaned}"

    if not settings.is_wechat_configured:
        return InviteCodeResponse(
            available=False,
            reason="WECHAT_NOT_CONFIGURED",
            source=cleaned,
            landing_path=landing_path,
            h5_fallback_url=h5_fallback_url,
            image_base64=None,
            content_type=None,
        )

    client = WeChatClient(settings)
    generated = await client.generate_invite_wxacode(cleaned)
    if generated is None:
        return InviteCodeResponse(
            available=False,
            reason="WXACODE_UNAVAILABLE",
            source=cleaned,
            landing_path=landing_path,
            h5_fallback_url=h5_fallback_url,
            image_base64=None,
            content_type=None,
        )

    raw_bytes, content_type = generated
    return InviteCodeResponse(
        available=True,
        reason=None,
        source=cleaned,
        landing_path=landing_path,
        h5_fallback_url=h5_fallback_url,
        image_base64=encode_image_base64(raw_bytes),
        content_type=content_type,
    )
