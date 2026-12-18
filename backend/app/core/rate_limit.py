"""Redis client, JWT denylist, and atomic sliding/fixed-window rate limiting."""

from __future__ import annotations

import contextlib
import time
from collections import defaultdict

import redis.asyncio as redis
import structlog
from fastapi import Request, status

from app.core.config import get_settings
from app.core.exceptions import AppError

logger = structlog.get_logger(__name__)

_redis_client: redis.Redis | None = None
_in_memory_counters: dict[str, list[float]] = defaultdict(list)
_in_memory_revoked_jtis: dict[str, float] = {}

# Atomic fixed-window counter Lua script
_RATE_LIMIT_LUA = """
local current = redis.call("INCR", KEYS[1])
if current == 1 then
    redis.call("EXPIRE", KEYS[1], ARGV[1])
end
local ttl = redis.call("TTL", KEYS[1])
return {current, ttl}
"""


def get_redis() -> redis.Redis | None:
    global _redis_client
    if _redis_client is None:
        settings = get_settings()
        try:
            _redis_client = redis.from_url(
                settings.redis_url,
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
            )
        except Exception as exc:  # pragma: no cover
            logger.warning("redis_init_failed", error=str(exc))
            _redis_client = None
    return _redis_client


async def close_redis() -> None:
    global _redis_client
    if _redis_client is not None:
        client = _redis_client
        _redis_client = None
        with contextlib.suppress(RuntimeError):
            await client.aclose()


async def check_redis_health() -> bool:
    client = get_redis()
    if client is None:
        return False
    try:
        return bool(await client.ping())
    except Exception:
        return False


async def revoke_access_jti(jti: str, ttl_seconds: int) -> None:
    """Add an access token JTI to the revocation denylist until its natural expiration."""
    ttl = max(1, ttl_seconds)
    client = get_redis()
    if client is not None:
        try:
            await client.setex(f"revoked:jti:{jti}", ttl, "1")
            return
        except Exception as exc:
            logger.warning("redis_revoke_jti_fallback", error=str(exc))
    _in_memory_revoked_jtis[jti] = time.time() + ttl


async def is_access_jti_revoked(jti: str) -> bool:
    client = get_redis()
    if client is not None:
        try:
            return bool(await client.exists(f"revoked:jti:{jti}"))
        except Exception as exc:
            logger.warning("redis_check_jti_fallback", error=str(exc))
    exp = _in_memory_revoked_jtis.get(jti)
    if exp is None:
        return False
    if exp < time.time():
        _in_memory_revoked_jtis.pop(jti, None)
        return False
    return True


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


async def enforce_rate_limit(
    request: Request,
    *,
    bucket: str,
    limit: int,
    window_seconds: int = 60,
    subject: str | None = None,
) -> tuple[int, int]:
    """Enforce per-subject rate limit; returns (remaining, reset_seconds)."""
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return limit, window_seconds

    ident = subject or _extract_client_ip(request)
    key = f"rl:{bucket}:{ident}"

    client = get_redis()
    if client is not None:
        try:
            current, ttl = await client.eval(_RATE_LIMIT_LUA, 1, key, window_seconds)
            current = int(current)
            ttl = max(1, int(ttl))
            if current > limit:
                raise AppError(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    code="rate_limit_exceeded",
                    message=f"Rate limit exceeded. Retry after {ttl} seconds.",
                    message_ar=f"تم تجاوز حد الطلبات المسموح به. حاول مرة أخرى بعد {ttl} ثانية.",
                    details={"limit": limit, "retry_after_seconds": ttl},
                )
            return max(0, limit - current), ttl
        except AppError:
            raise
        except Exception as exc:
            logger.warning("redis_rate_limit_fallback", error=str(exc))

    # Graceful in-memory sliding window fallback
    now = time.time()
    cutoff = now - window_seconds
    timestamps = [ts for ts in _in_memory_counters[key] if ts > cutoff]
    if len(timestamps) >= limit:
        retry_after = max(1, int(timestamps[0] + window_seconds - now))
        _in_memory_counters[key] = timestamps
        raise AppError(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            code="rate_limit_exceeded",
            message=f"Rate limit exceeded. Retry after {retry_after} seconds.",
            message_ar=f"تم تجاوز حد الطلبات المسموح به. حاول مرة أخرى بعد {retry_after} ثانية.",
            details={"limit": limit, "retry_after_seconds": retry_after},
        )
    timestamps.append(now)
    _in_memory_counters[key] = timestamps
    return max(0, limit - len(timestamps)), window_seconds


def reset_in_memory_rate_limits() -> None:
    """Helper for test isolation."""
    _in_memory_counters.clear()
    _in_memory_revoked_jtis.clear()
