"""Integration tests for authentication, JWT refresh rotation, replay detection, logout, and suspension."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.conftest import register_user


@pytest.mark.asyncio(loop_scope="session")
async def test_register_verify_login_refresh_and_replay_attack_detection(client: AsyncClient) -> None:
    # Self-registering as admin MUST be blocked
    bad_role = await client.post(
        "/api/v1/auth/register",
        json={
            "role": "admin",
            "full_name": "Attacker",
            "email": "attacker@kinly.app",
            "phone": "+201099998888",
            "password": "Password123",
        },
    )
    assert bad_role.status_code == 422

    # Register family user
    fam = await register_user(client, role="family", name="Synthetic Family One", language="ar")
    assert fam["user"]["role"] == "family"
    assert fam["dev_verification_code"] is not None

    # Duplicate email MUST return 409
    dup = await client.post(
        "/api/v1/auth/register",
        json={
            "role": "family",
            "full_name": "Duplicate",
            "email": fam["user"]["email"],
            "phone": "+201299997777",
            "password": "Password123",
        },
    )
    assert dup.status_code == 409

    # Verify email using issued 6-digit code
    ver = await client.post(
        "/api/v1/auth/verify-contact",
        headers=fam["headers"],
        json={"channel": "email", "code": fam["dev_verification_code"]},
    )
    assert ver.status_code == 200
    assert ver.json()["email_verified"] is True

    # Login via phone number
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"identifier": fam["user"]["phone"], "password": fam["password"]},
    )
    assert login_resp.status_code == 200
    rt1 = login_resp.json()["refresh_token"]

    # Rotate refresh token (rt1 -> rt2)
    ref1 = await client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert ref1.status_code == 200
    rt2 = ref1.json()["refresh_token"]
    assert rt2 != rt1

    # Replay attack: reusing rt1 MUST revoke the entire token family (including rt2!)
    replay = await client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "refresh_token_reuse_detected"

    # Now rt2 must ALSO be revoked!
    ref2_after_replay = await client.post("/api/v1/auth/refresh", json={"refresh_token": rt2})
    assert ref2_after_replay.status_code == 401


@pytest.mark.asyncio(loop_scope="session")
async def test_logout_revokes_jwt_immediately_and_suspension_blocks_access(
    client: AsyncClient,
    seed_admin: dict,
) -> None:
    fam = await register_user(client, role="family", name="Logout Family")

    # Authenticated request works
    me_ok = await client.get("/api/v1/auth/me", headers=fam["headers"])
    assert me_ok.status_code == 200

    # Logout revokes JTI in Redis
    out = await client.post(
        "/api/v1/auth/logout",
        headers=fam["headers"],
        json={"refresh_token": fam["refresh_token"]},
    )
    assert out.status_code == 200

    # Reusing the same access token MUST immediately fail with 401
    me_revoked = await client.get("/api/v1/auth/me", headers=fam["headers"])
    assert me_revoked.status_code == 401
    assert me_revoked.json()["error"]["code"] == "token_revoked"

    # Re-login and test Admin suspension
    login2 = await client.post(
        "/api/v1/auth/login",
        json={"identifier": fam["user"]["email"], "password": fam["password"]},
    )
    assert login2.status_code == 200
    headers2 = {"Authorization": f"Bearer {login2.json()['access_token']}"}

    susp = await client.post(
        f"/api/v1/admin/users/{fam['user']['id']}/suspend",
        headers=seed_admin["headers"],
        json={"reason": "Synthetic test policy violation"},
    )
    assert susp.status_code == 200
    assert susp.json()["is_suspended"] is True

    # Suspended user immediately blocked on existing JWT AND login
    blocked = await client.get("/api/v1/auth/me", headers=headers2)
    assert blocked.status_code == 403
    login_blocked = await client.post(
        "/api/v1/auth/login",
        json={"identifier": fam["user"]["email"], "password": fam["password"]},
    )
    assert login_blocked.status_code == 403

    # Unsuspend restores login
    unsusp = await client.post(
        f"/api/v1/admin/users/{fam['user']['id']}/unsuspend",
        headers=seed_admin["headers"],
    )
    assert unsusp.status_code == 200
    assert unsusp.json()["is_suspended"] is False
