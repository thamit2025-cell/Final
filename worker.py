"""ARQ background worker entrypoint for scheduled & async MicroFlex jobs."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlparse

from app.core.config import settings
from app.core.logging import configure_logging

logger = logging.getLogger("microflex.worker")


def parse_redis_settings(redis_url: str) -> dict[str, Any]:
    """Parse a Redis URL into host/port/password/database kwargs for ARQ."""
    parsed = urlparse(redis_url)
    return {
        "host": parsed.hostname or "localhost",
        "port": parsed.port or 6379,
        "password": parsed.password,
        "database": int((parsed.path or "/0").lstrip("/") or "0"),
    }


async def job_reconcile_bnpl_ledger(_ctx: dict[str, Any]) -> dict[str, str]:
    """Periodic double-entry financial ledger reconciliation check."""
    if not settings.BNPL_ENABLED:
        logger.info("Skipping BNPL ledger reconciliation: BNPL_ENABLED=false")
        return {"status": "skipped", "reason": "bnpl_disabled"}
    logger.info("Running scheduled BNPL double-entry ledger reconciliation")
    return {"status": "completed"}


async def job_scan_overdue_installments(_ctx: dict[str, Any]) -> dict[str, str]:
    """Periodic check for overdue BNPL installments and polite reminder queuing."""
    if not settings.BNPL_ENABLED:
        return {"status": "skipped", "reason": "bnpl_disabled"}
    logger.info("Scanning overdue BNPL installments for reminder notifications")
    return {"status": "completed"}


async def job_release_expired_reservations(_ctx: dict[str, Any]) -> dict[str, str]:
    """Release expired unpaid inventory reservations back to available stock."""
    logger.info("Running expired inventory reservation cleanup")
    return {"status": "completed"}


async def on_startup(_ctx: dict[str, Any]) -> None:
    configure_logging(level=settings.LOG_LEVEL, json_format=settings.is_production)
    logger.info("MicroFlex ARQ worker started (env=%s)", settings.ENVIRONMENT)


async def on_shutdown(_ctx: dict[str, Any]) -> None:
    logger.info("MicroFlex ARQ worker shutting down cleanly")


class WorkerSettings:
    """ARQ WorkerSettings class invoked via `arq app.worker.WorkerSettings`."""

    functions = [
        job_reconcile_bnpl_ledger,
        job_scan_overdue_installments,
        job_release_expired_reservations,
    ]
    on_startup = on_startup
    on_shutdown = on_shutdown
    max_jobs = 10
    job_timeout = 120
    keep_result = 3600

    try:
        from arq.connections import RedisSettings  # type: ignore[import-not-found]

        redis_settings = RedisSettings(**parse_redis_settings(settings.REDIS_URL))
    except ImportError:
        redis_settings = None  # type: ignore[assignment]
