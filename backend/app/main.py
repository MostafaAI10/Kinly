"""Kinly FastAPI Application Entrypoint.

Features:
- Structured JSON logging with per-request correlation IDs (`X-Request-ID`).
- Security response headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, HSTS).
- Redis-backed sliding/fixed-window rate limiting with graceful fallback.
- Canonical versioned API under `/api/v1` plus Section 10 unprefixed compatibility routes.
- Health (`/health`), Readiness (`/ready`), and lightweight runtime telemetry (`/metrics`).
"""

from __future__ import annotations

import time
import uuid
from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import ORJSONResponse

from app.api.router import api_v1_router
from app.api.v1 import health as health_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.rate_limit import close_redis, enforce_rate_limit
from app.db.session import dispose_engine

logger = structlog.get_logger(__name__)

# Lightweight in-process telemetry counters exposed via /metrics
_METRICS = {
    "requests_total": 0,
    "errors_5xx_total": 0,
    "status_counts": defaultdict(int),
    "total_latency_ms": 0.0,
}


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    settings = get_settings()
    logger.info(
        "kinly_backend_starting",
        version=settings.app_version,
        environment=settings.app_env,
        matching_external=bool(settings.matching_service_url),
        handoff_external=bool(settings.handoff_service_url),
        fee_external=bool(settings.fee_service_url),
        llm_external=bool(settings.llm_api_base_url and settings.llm_api_key),
    )
    yield
    await close_redis()
    await dispose_engine()
    logger.info("kinly_backend_stopped")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Kinly — Trusted Home Care, Continuous Care Records. "
            "Bilingual (Arabic/English) REST API, RBAC/Case-Based Privacy Enforcement, "
            "Private Verification Storage, and AI/ML Integration Gateway."
        ),
        default_response_class=ORJSONResponse,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    register_exception_handlers(app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept-Language", "X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context_security_and_telemetry(request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id, path=request.url.path)

        t0 = time.perf_counter()
        remaining = None
        reset_sec = None

        # Global default rate limit (exempt health/readiness probes)
        if request.url.path not in ("/health", "/ready", "/metrics", "/docs", "/openapi.json", "/redoc"):
            try:
                remaining, reset_sec = await enforce_rate_limit(
                    request,
                    bucket="global",
                    limit=settings.rate_limit_default_per_minute,
                )
            except Exception as exc:
                # Re-use standardized AppError handler when rate limited
                from app.core.exceptions import AppError

                if isinstance(exc, AppError):
                    return ORJSONResponse(
                        status_code=exc.status_code,
                        headers={"Retry-After": str(exc.details.get("retry_after_seconds", 60))},
                        content={
                            "error": {
                                "code": exc.code,
                                "message": exc.message,
                                "message_ar": exc.message_ar,
                                "details": exc.details,
                                "request_id": request_id,
                            }
                        },
                    )
                raise

        response: Response = await call_next(request)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        # Update metrics
        _METRICS["requests_total"] += 1
        _METRICS["total_latency_ms"] += elapsed_ms
        _METRICS["status_counts"][str(response.status_code)] += 1
        if response.status_code >= 500:
            _METRICS["errors_5xx_total"] += 1

        # Security headers (OWASP baseline)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.2f}"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        if settings.app_env == "production":
            response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        if remaining is not None and reset_sec is not None:
            response.headers["X-RateLimit-Limit"] = str(settings.rate_limit_default_per_minute)
            response.headers["X-RateLimit-Remaining"] = str(remaining)
            response.headers["X-RateLimit-Reset"] = str(reset_sec)

        logger.info(
            "http_request",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            latency_ms=round(elapsed_ms, 2),
        )
        return response

    # Health & Telemetry
    app.include_router(health_router.router)

    @app.get("/metrics", tags=["Health & Telemetry"], summary="Lightweight runtime request metrics")
    async def get_metrics() -> dict:
        total = _METRICS["requests_total"]
        avg_ms = round(_METRICS["total_latency_ms"] / total, 2) if total else 0.0
        return {
            "requests_total": total,
            "errors_5xx_total": _METRICS["errors_5xx_total"],
            "avg_latency_ms": avg_ms,
            "status_counts": dict(_METRICS["status_counts"]),
        }

    # Canonical versioned API (documented in OpenAPI /docs)
    app.include_router(api_v1_router, prefix=settings.api_v1_prefix)

    # Unprefixed compatibility aliases matching Section 10 of Kinly-Report.pdf
    app.include_router(api_v1_router, include_in_schema=False)

    return app


app = create_app()
