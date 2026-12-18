"""Shared pytest fixtures targeting live PostgreSQL (`kinly_test`), Redis, and MinIO containers."""

from __future__ import annotations

import contextlib
import os
import uuid
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

# Point tests at isolated `kinly_test` database on localhost Docker Compose stack
os.environ.setdefault("APP_ENV", "testing")
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://kinly_user:kinly_dev_password_change_me@localhost:5432/kinly_test",
)
os.environ.setdefault(
    "REDIS_URL",
    "redis://:kinly_redis_dev_password_change_me@localhost:6379/1",
)
os.environ.setdefault("S3_ENDPOINT_URL", "http://localhost:9000")
os.environ.setdefault("S3_PUBLIC_ENDPOINT_URL", "http://localhost:9000")
os.environ.setdefault("S3_ACCESS_KEY", "kinly_minio_admin")
os.environ.setdefault("S3_SECRET_KEY", "kinly_minio_secret_change_me")
os.environ.setdefault("S3_VERIFICATION_BUCKET", "kinly-verification-docs")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")

import app.db.models  # noqa: E402, F401
from app.core.config import get_settings  # noqa: E402
from app.core.rate_limit import close_redis, get_redis, reset_in_memory_rate_limits  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.models.user import User  # noqa: E402
from app.db.session import dispose_engine, get_engine, get_session_factory  # noqa: E402
from app.main import app  # noqa: E402

# Valid minimal 1x1 PNG bytes for synthetic verification document upload tests
TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc`\x00\x00"
    b"\x00\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"
)


@pytest_asyncio.fixture(scope="session", autouse=True)
async def prepare_test_database() -> AsyncIterator[None]:
    """Recreate clean schema in `kinly_test` database before running integration tests."""
    get_settings.cache_clear()
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    await close_redis()
    await dispose_engine()


@pytest_asyncio.fixture(autouse=True)
async def clean_tables_between_tests() -> AsyncIterator[None]:
    """Truncate all tables and flush test Redis DB between integration tests for strict isolation."""
    reset_in_memory_rate_limits()
    await close_redis()
    redis_client = get_redis()
    if redis_client is not None:
        with contextlib.suppress(Exception):
            await redis_client.flushdb()
    await close_redis()

    factory = get_session_factory()
    async with factory() as session:
        table_names = ", ".join(f'"{t.name}"' for t in reversed(Base.metadata.sorted_tables))
        await session.execute(text(f"TRUNCATE TABLE {table_names} RESTART IDENTITY CASCADE"))
        await session.commit()
    yield
    await close_redis()


@pytest_asyncio.fixture
async def client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as ac:
        yield ac


@pytest_asyncio.fixture
async def seed_admin(client: AsyncClient) -> dict:
    """Create a synthetic Platform Administrator directly in DB and return login tokens + headers."""
    factory = get_session_factory()
    admin_email = f"admin.{uuid.uuid4().hex[:6]}@kinly.app"
    admin_password = "AdminPassword2026!"
    async with factory() as session:
        admin = User(
            role="admin",
            full_name="Test Platform Admin",
            phone=f"+20100{uuid.uuid4().int % 10_000_000:07d}",
            email=admin_email,
            password_hash=hash_password(admin_password),
            language="en",
            email_verified=True,
            phone_verified=True,
        )
        session.add(admin)
        await session.commit()

    resp = await client.post(
        "/api/v1/auth/login",
        json={"identifier": admin_email, "password": admin_password},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    return {
        "user": data["user"],
        "access_token": data["access_token"],
        "refresh_token": data["refresh_token"],
        "headers": {"Authorization": f"Bearer {data['access_token']}"},
    }


async def register_user(
    client: AsyncClient,
    *,
    role: str,
    name: str,
    email: str | None = None,
    phone: str | None = None,
    password: str = "KinlyPass2026!",
    language: str = "ar",
) -> dict:
    suffix = uuid.uuid4().hex[:8]
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "role": role,
            "full_name": name,
            "email": email or f"{role}.{suffix}@kinly.app",
            "phone": phone or f"+2011{uuid.uuid4().int % 100_000_000:08d}",
            "password": password,
            "language": language,
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return {
        "user": data["user"],
        "access_token": data["access_token"],
        "refresh_token": data["refresh_token"],
        "dev_verification_code": data.get("dev_verification_code"),
        "headers": {"Authorization": f"Bearer {data['access_token']}"},
        "password": password,
    }


@pytest.fixture
def tiny_png_bytes() -> bytes:
    return TINY_PNG
