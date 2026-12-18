"""Liveness, readiness, and lightweight runtime telemetry endpoints."""

from __future__ import annotations

import time
from datetime import UTC, datetime

from fastapi import APIRouter, Response, status
from sqlalchemy import text

from app.api.deps import DBSession
from app.core.config import get_settings
from app.core.rate_limit import check_redis_health
from app.core.storage import get_storage_service

router = APIRouter(tags=["Health & Telemetry"])

_STARTED_AT = time.monotonic()


@router.get("/health", summary="Liveness probe")
async def health_check() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
        "uptime_seconds": round(time.monotonic() - _STARTED_AT, 2),
        "timestamp": datetime.now(UTC).isoformat(),
    }


@router.get("/ready", summary="Readiness probe (PostgreSQL, Redis, MinIO)")
async def readiness_check(db: DBSession, response: Response) -> dict:
    checks: dict[str, bool] = {}

    try:
        await db.execute(text("SELECT 1"))
        checks["postgres"] = True
    except Exception:
        checks["postgres"] = False

    checks["redis"] = await check_redis_health()
    checks["storage"] = await get_storage_service().check_health()

    all_ready = checks["postgres"] and checks["redis"] and checks["storage"]
    if not all_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return {
        "status": "ready" if all_ready else "degraded",
        "dependencies": checks,
        "timestamp": datetime.now(UTC).isoformat(),
    }
