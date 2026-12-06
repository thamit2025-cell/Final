"""FastAPI application entrypoint."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging
import time
import uuid

from fastapi import Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_redis
from app.api.v1.router import api_router
from app.core.config import settings
from app.core.logging import configure_logging, init_sentry_if_configured
from app.core.redis import redis_pool
from app.db.dependencies import get_db
from app.db.session import dispose_engine

REQUIRED_EXTENSIONS = ("citext", "pg_trgm", "vector", "pgcrypto")
APP_VERSION = "1.0.0"

logger = logging.getLogger("microflex.api")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    configure_logging(level=settings.LOG_LEVEL, json_format=settings.is_production)
    init_sentry_if_configured(
        dsn=settings.SENTRY_DSN,
        environment=settings.ENVIRONMENT,
        release=f"microflex-backend@{APP_VERSION}",
    )
    cm_issues = settings.validate_chattermate_config()
    if cm_issues and settings.is_production:
        raise RuntimeError("Invalid production ChatterMate configuration: " + "; ".join(cm_issues))
    yield
    await dispose_engine()
    await redis_pool.disconnect()


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=APP_VERSION,
    openapi_url=(None if settings.is_production else f"{settings.API_V1_STR}/openapi.json"),
    docs_url=(None if settings.is_production else f"{settings.API_V1_STR}/docs"),
    redoc_url=(None if settings.is_production else f"{settings.API_V1_STR}/redoc"),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Content-Type",
        settings.CSRF_HEADER_NAME,
        "Idempotency-Key",
        "X-Request-Id",
        "X-AI-Guest-Token",
    ],
    expose_headers=["Retry-After", "X-Request-Id"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
    started = time.perf_counter()
    req_id = request.headers.get("X-Request-Id") or str(uuid.uuid4())
    response = await call_next(request)
    duration_ms = round((time.perf_counter() - started) * 1000, 2)

    response.headers.setdefault("X-Request-Id", req_id)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
    if settings.is_production:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=63072000; includeSubDomains; preload"
        )

    logger.info(
        "http_request",
        extra={
            "request_id": req_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": duration_ms,
        },
    )
    return response


# Canonical API surface is /v1 (per the specification).
app.include_router(api_router, prefix=settings.API_V1_STR)


@app.api_route(
    "/api/v1/{rest_of_path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    include_in_schema=False,
)
async def legacy_api_prefix(rest_of_path: str, request: Request) -> RedirectResponse:
    """Phase 01 compatibility: /api/v1/* redirects to the canonical /v1/*."""
    query = f"?{request.url.query}" if request.url.query else ""
    return RedirectResponse(
        url=f"/v1/{rest_of_path}{query}", status_code=status.HTTP_307_TEMPORARY_REDIRECT
    )


@app.get("/healthz", tags=["System Health"])
async def liveness() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/version", tags=["System Health"])
async def version() -> dict[str, str]:
    return {"name": settings.PROJECT_NAME, "version": app.version, "env": settings.ENVIRONMENT}


@app.get("/readyz", tags=["System Health"])
async def readiness(
    db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis)
) -> JSONResponse:
    """Verify the database, required extensions and Redis; returns 503 when degraded."""
    db_status = "unhealthy"
    redis_status = "unhealthy"
    extensions: list[str] = []

    try:
        result = await db.execute(text("SELECT extname FROM pg_extension"))
        extensions = sorted(r[0] for r in result.fetchall())
        missing = [e for e in REQUIRED_EXTENSIONS if e not in extensions]
        db_status = "healthy" if not missing else f"missing_extensions:{','.join(missing)}"
    except Exception as exc:  # noqa: BLE001
        db_status = f"error: {type(exc).__name__}"

    try:
        if await redis.ping():
            redis_status = "healthy"
    except Exception as exc:  # noqa: BLE001
        redis_status = f"error: {type(exc).__name__}"

    ok = db_status == "healthy" and redis_status == "healthy"
    payload: dict[str, object] = {
        "status": "ready" if ok else "degraded",
        "environment": settings.ENVIRONMENT,
        "database": db_status,
        "extensions": extensions,
        "redis": redis_status,
    }
    return JSONResponse(
        content=payload,
        status_code=(status.HTTP_200_OK if ok else status.HTTP_503_SERVICE_UNAVAILABLE),
    )


# Phase 01 compatibility alias
@app.get("/health", include_in_schema=False)
async def health_alias(
    db: AsyncSession = Depends(get_db), redis: Redis = Depends(get_redis)
) -> JSONResponse:
    return await readiness(db=db, redis=redis)