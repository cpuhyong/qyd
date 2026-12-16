from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DEV_SESSION_SECRET = "dev-only-insecure-session-secret-change-in-production-32bytes"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    APP_ENV: Literal["development", "test", "production"] = "development"
    APP_NAME: str = "轻一点 API"
    APP_VERSION: str = "0.1.0"
    GIT_SHA: str = "local"

    DATABASE_URL: str = "sqlite:///./data/qyd.db"
    SUPPRESSION_DB_PATH: str = "./data/suppression.db"

    SESSION_SECRET: str = DEFAULT_DEV_SESSION_SECRET
    SUPPRESSION_KEY: str = ""
    SESSION_TTL_DAYS: int = Field(default=30, ge=1, le=90)
    SESSION_COOKIE_NAME: str = "qyd_session"
    CSRF_COOKIE_NAME: str = "qyd_csrf"
    COOKIE_SECURE: bool | None = None

    ALLOW_DEV_AUTH: bool = False

    WECHAT_APP_ID: str = ""
    WECHAT_APP_SECRET: str = ""
    WECHAT_API_BASE: str = "https://api.weixin.qq.com"
    WECHAT_HTTP_TIMEOUT_SECONDS: float = Field(default=5.0, ge=1.0, le=30.0)
    PUBLIC_H5_ORIGIN: str = "http://127.0.0.1:5173"

    ALLOWED_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    PAIRING_TTL_SECONDS: int = Field(default=300, ge=30, le=900)
    PAIRING_MAX_ATTEMPTS: int = Field(default=5, ge=1, le=20)
    DELETION_SUPPRESSION_RETENTION_DAYS: int = Field(default=14, ge=1, le=365)

    # Weight bounds: 20.0 kg to 300.0 kg stored in integer grams
    MIN_WEIGHT_GRAMS: int = 20_000
    MAX_WEIGHT_GRAMS: int = 300_000
    MAX_QUERY_RANGE_DAYS: int = 366

    # Rate limiting windows (requests per minute)
    RATE_LIMIT_AUTH_PER_MIN: int = 20
    RATE_LIMIT_PAIRING_CREATE_PER_MIN: int = 15
    RATE_LIMIT_PAIRING_CONFIRM_PER_MIN: int = 15
    RATE_LIMIT_PAIRING_CLAIM_PER_MIN: int = 60
    RATE_LIMIT_EXPORT_PER_MIN: int = 6

    PRIVACY_POLICY_VERSION: str = "2026-12-v1"

    @field_validator("ALLOWED_ORIGINS")
    @classmethod
    def validate_no_wildcard_origin(cls, value: str) -> str:
        origins = [item.strip() for item in value.split(",") if item.strip()]
        if "*" in origins:
            raise ValueError("ALLOWED_ORIGINS must not contain wildcard '*'")
        return ",".join(origins)

    @model_validator(mode="after")
    def validate_production_guards(self) -> Settings:
        if self.APP_ENV == "production":
            if self.ALLOW_DEV_AUTH:
                raise ValueError("ALLOW_DEV_AUTH must be False in production")
            if self.SESSION_SECRET == DEFAULT_DEV_SESSION_SECRET or len(self.SESSION_SECRET) < 32:
                raise ValueError(
                    "SESSION_SECRET must be a strong secret (>= 32 chars) in production"
                )
            if self.COOKIE_SECURE is False:
                raise ValueError("COOKIE_SECURE cannot be False in production")
            if not self.SUPPRESSION_KEY or len(self.SUPPRESSION_KEY) < 32:
                raise ValueError("SUPPRESSION_KEY must be configured (>= 32 chars) in production")
        return self

    @property
    def allowed_origins_list(self) -> list[str]:
        return [
            item.strip().rstrip("/") for item in self.ALLOWED_ORIGINS.split(",") if item.strip()
        ]

    @property
    def effective_cookie_secure(self) -> bool:
        if self.COOKIE_SECURE is not None:
            return self.COOKIE_SECURE
        return self.APP_ENV == "production"

    @property
    def effective_suppression_key(self) -> str:
        return self.SUPPRESSION_KEY or f"suppression:{self.SESSION_SECRET}"

    @property
    def is_dev_auth_enabled(self) -> bool:
        return self.APP_ENV in ("development", "test") and self.ALLOW_DEV_AUTH

    @property
    def is_wechat_configured(self) -> bool:
        return bool(self.WECHAT_APP_ID.strip() and self.WECHAT_APP_SECRET.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
