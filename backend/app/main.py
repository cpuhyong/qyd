from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.config import Settings, get_settings
from app.database import build_engine, build_session_factory
from app.routers import auth, entries, goals, habits, invites, journals, me, statistics
from app.security import SlidingWindowRateLimiter

logger = logging.getLogger("qingyidian.access")


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    engine = build_engine(cfg.DATABASE_URL)
    session_factory = build_session_factory(engine)
    rate_limiter = SlidingWindowRateLimiter()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        app.state.engine.dispose()

    app = FastAPI(
        title=cfg.APP_NAME,
        version=cfg.APP_VERSION,
        docs_url="/api/v1/docs" if cfg.APP_ENV != "production" else None,
        redoc_url=None,
        openapi_url="/api/v1/openapi.json" if cfg.APP_ENV != "production" else None,
        lifespan=lifespan,
    )

    app.state.settings = cfg
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.rate_limiter = rate_limiter

    # Strict origin allowlist only (never wildcard '*'); in production H5 is same-origin
    if cfg.allowed_origins_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cfg.allowed_origins_list,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "Idempotency-Key"],
        )

    @app.middleware("http")
    async def request_id_and_sanitized_logging(request: Request, call_next):
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        request.state.request_id = request_id
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            # Never log tokens, cookies, openids, journal bodies, or leak stack traces
            logger.error(
                "request_id=%s method=%s path=%s status=500 duration_ms=%.2f",
                request_id,
                request.method,
                request.url.path,
                elapsed_ms,
            )
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"detail": "服务暂时不可用，请稍后重试", "request_id": request_id},
                headers={"X-Request-Id": request_id},
            )

        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers["X-Request-Id"] = request_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        logger.info(
            "request_id=%s method=%s path=%s status=%s duration_ms=%.2f",
            request_id,
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
        )
        return response

    @app.get("/healthz", tags=["ops"])
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz", tags=["ops"])
    def readyz(request: Request):
        try:
            with request.app.state.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return {"status": "ready"}
        except Exception:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"status": "not_ready"},
            )

    @app.get("/api/v1/meta", tags=["ops"])
    def public_meta(request: Request) -> dict[str, object]:
        s: Settings = request.app.state.settings
        return {
            "app_name": "轻一点",
            "timezone": "Asia/Hong_Kong",
            "privacy_policy_version": s.PRIVACY_POLICY_VERSION,
            "dev_auth_enabled": s.is_dev_auth_enabled,
            "wechat_configured": s.is_wechat_configured,
            "weight_bounds_kg": {"min": "20.0", "max": "300.0"},
        }

    api_v1 = APIRouter(prefix="/api/v1")
    api_v1.include_router(auth.router)
    api_v1.include_router(me.router)
    api_v1.include_router(habits.router)
    api_v1.include_router(entries.router)
    api_v1.include_router(goals.router)
    api_v1.include_router(journals.router)
    api_v1.include_router(statistics.router)
    api_v1.include_router(invites.router)
    app.include_router(api_v1)

    @app.api_route(
        "/api/{rest:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"],
        include_in_schema=False,
    )
    def unknown_api_route(rest: str):
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": "接口不存在"},
        )

    return app


app = create_app()
