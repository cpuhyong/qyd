from __future__ import annotations

import base64
from dataclasses import dataclass

import httpx

from app.config import Settings


class WeChatAuthError(Exception):
    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class WeChatIdentityResult:
    provider: str
    app_id: str
    provider_user_id: str


class WeChatClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def code_to_session(self, code: str) -> WeChatIdentityResult:
        if not self.settings.is_wechat_configured:
            raise WeChatAuthError(
                "微信登录尚未配置服务端 AppID/AppSecret，请联系管理员完成平台配置",
                status_code=503,
            )

        url = f"{self.settings.WECHAT_API_BASE.rstrip('/')}/sns/jscode2session"
        params = {
            "appid": self.settings.WECHAT_APP_ID,
            "secret": self.settings.WECHAT_APP_SECRET,
            "js_code": code,
            "grant_type": "authorization_code",
        }

        try:
            async with httpx.AsyncClient(
                timeout=self.settings.WECHAT_HTTP_TIMEOUT_SECONDS
            ) as client:
                response = await client.get(url, params=params)
        except httpx.TimeoutException as exc:
            raise WeChatAuthError("微信身份验证超时，请稍后重试", status_code=504) from exc
        except httpx.HTTPError as exc:
            raise WeChatAuthError("微信身份验证服务暂不可用，请稍后重试", status_code=502) from exc

        if response.status_code != 200:
            raise WeChatAuthError("微信身份验证返回异常状态", status_code=502)

        try:
            payload = response.json()
        except ValueError as exc:
            raise WeChatAuthError("微信身份验证响应解析失败", status_code=502) from exc

        errcode = payload.get("errcode", 0)
        if errcode:
            if errcode in (40029, 40163):
                raise WeChatAuthError("微信登录凭证无效或已过期，请重新登录", status_code=401)
            raise WeChatAuthError("微信身份验证未通过，请稍后重试", status_code=502)

        openid = payload.get("openid")
        if not isinstance(openid, str) or not openid:
            raise WeChatAuthError("微信身份验证缺少有效用户标识", status_code=502)

        # session_key and openid stay strictly on the backend and are never returned or logged.
        return WeChatIdentityResult(
            provider="wechat_mp",
            app_id=self.settings.WECHAT_APP_ID,
            provider_user_id=openid,
        )

    async def generate_invite_wxacode(self, source: str) -> tuple[bytes, str] | None:
        if not self.settings.is_wechat_configured:
            return None

        base = self.settings.WECHAT_API_BASE.rstrip("/")
        token_url = f"{base}/cgi-bin/token"
        wxacode_url = f"{base}/wxa/getwxacodeunlimit"

        try:
            async with httpx.AsyncClient(
                timeout=self.settings.WECHAT_HTTP_TIMEOUT_SECONDS
            ) as client:
                token_resp = await client.get(
                    token_url,
                    params={
                        "grant_type": "client_credential",
                        "appid": self.settings.WECHAT_APP_ID,
                        "secret": self.settings.WECHAT_APP_SECRET,
                    },
                )
                if token_resp.status_code != 200:
                    return None
                token_data = token_resp.json()
                access_token = token_data.get("access_token")
                if not access_token:
                    return None

                scene = f"src={source}"[:32]
                code_resp = await client.post(
                    wxacode_url,
                    params={"access_token": access_token},
                    json={
                        "scene": scene,
                        "page": "pages/invite/index",
                        "check_path": False,
                        "width": 280,
                    },
                )
                content_type = code_resp.headers.get("content-type", "")
                if code_resp.status_code == 200 and content_type.startswith("image/"):
                    return code_resp.content, content_type.split(";")[0]
                return None
        except (httpx.HTTPError, ValueError):
            return None


def encode_image_base64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")
