"""Comprehensive Security & Section 4.5 Access Matrix Verification Suite."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from tests.conftest import register_user


@pytest.mark.asyncio(loop_scope="session")
async def test_section_4_5_access_matrix_enforcement(
    client: AsyncClient,
    seed_admin: dict,
    tiny_png_bytes: bytes,
) -> None:
    """Verifies EVERY cell of the Section 4.5 Access Matrix positively and negatively."""
    fam_a = await register_user(client, role="family", name="Family A")
    fam_b = await register_user(client, role="family", name="Family B")
    cg_unverified = await register_user(client, role="caregiver", name="Unverified Nurse")
    cg_verified = await register_user(client, role="caregiver", name="Verified Nurse")

    # Upload docs & approve cg_verified ONLY
    up_syn = await client.post(
        "/api/v1/caregivers/me/documents",
        headers=cg_verified["headers"],
        data={"document_type": "syndicate_id"},
        files={"file": ("syndicate.png", tiny_png_bytes, "image/png")},
    )
    assert up_syn.status_code == 201
    doc_id = up_syn.json()["id"]

    # Family MUST NEVER access verification documents or admin signed URLs
    fam_doc_attempt = await client.get(
        f"/api/v1/admin/verifications/documents/{doc_id}/signed-url",
        headers=fam_a["headers"],
    )
    assert fam_doc_attempt.status_code == 403

    # Get caregiver profile IDs
    cg_v_profile = (await client.get("/api/v1/caregivers/me", headers=cg_verified["headers"])).json()
    cg_u_profile = (await client.get("/api/v1/caregivers/me", headers=cg_unverified["headers"])).json()

    # Approve cg_verified
    approve = await client.post(
        f"/api/v1/admin/verifications/{cg_v_profile['id']}/decision",
        headers=seed_admin["headers"],
        json={"decision": "approve"},
    )
    assert approve.status_code == 200
    assert approve.json()["verification_status"] == "verified"

    # Family search MUST show verified caregivers ONLY (unverified hidden!)
    search = await client.get("/api/v1/caregivers", headers=fam_a["headers"])
    assert search.status_code == 200
    returned_ids = [c["id"] for c in search.json()["items"]]
    assert cg_v_profile["id"] in returned_ids
    assert cg_u_profile["id"] not in returned_ids

    # Direct fetch of unverified caregiver by family MUST return 404
    hidden = await client.get(f"/api/v1/caregivers/{cg_u_profile['id']}", headers=fam_a["headers"])
    assert hidden.status_code == 404

    # CareFile requires explicit consent_flag=true (Section 4.3 & 11.1)
    no_consent = await client.post(
        "/api/v1/care-files",
        headers=fam_a["headers"],
        json={
            "patient_pseudonym": "PAT-NOCONSENT",
            "patient_age_band": "70-79",
            "conditions": ["diabetes_monitoring"],
            "mobility_level": "independent",
            "area": "Nasr City",
            "consent_flag": False,
        },
    )
    assert no_consent.status_code == 422

    # Family A creates valid CareFile + Medication
    cf_resp = await client.post(
        "/api/v1/care-files",
        headers=fam_a["headers"],
        json={
            "patient_pseudonym": "PAT-SEC-01",
            "patient_age_band": "80-89",
            "conditions": ["hypertension_monitoring"],
            "mobility_level": "needs_some_support",
            "area": "Nasr City",
            "consent_flag": True,
        },
    )
    assert cf_resp.status_code == 201
    cf_id = cf_resp.json()["id"]

    med_resp = await client.post(
        f"/api/v1/care-files/{cf_id}/medications",
        headers=fam_a["headers"],
        json={"name": "Medication-A", "dose": "1 tablet", "schedule": "morning"},
    )
    assert med_resp.status_code == 201

    # --- ADMIN MUST HAVE NO ACCESS BY DEFAULT to Care Files, Meds, History, or Handoffs ---
    assert (await client.get("/api/v1/care-files", headers=seed_admin["headers"])).status_code == 403
    assert (await client.get(f"/api/v1/care-files/{cf_id}", headers=seed_admin["headers"])).status_code == 403
    assert (await client.get(f"/api/v1/care-files/{cf_id}/medications", headers=seed_admin["headers"])).status_code == 403
    assert (await client.get(f"/api/v1/care-files/{cf_id}/history", headers=seed_admin["headers"])).status_code == 403
    assert (
        await client.post(f"/api/v1/handoff/{cf_id}", headers=seed_admin["headers"], json={"language": "en"})
    ).status_code == 403

    # --- FAMILY B MUST NOT ACCESS FAMILY A's Care File, Meds, History, or Handoff ---
    assert (await client.get(f"/api/v1/care-files/{cf_id}", headers=fam_b["headers"])).status_code == 403
    assert (await client.put(f"/api/v1/care-files/{cf_id}", headers=fam_b["headers"], json={"area": "Maadi"})).status_code == 403
    assert (await client.get(f"/api/v1/care-files/{cf_id}/history", headers=fam_b["headers"])).status_code == 403
    assert (
        await client.post(f"/api/v1/handoff/{cf_id}", headers=fam_b["headers"], json={"language": "en"})
    ).status_code == 403

    # --- UNVERIFIED CAREGIVER CANNOT BROWSE REQUESTS ---
    assert (await client.get("/api/v1/requests", headers=cg_unverified["headers"])).status_code == 403

    # --- VERIFIED CAREGIVER WITHOUT GRANT CANNOT ACCESS CARE FILE OR HANDOFF ---
    assert (await client.get(f"/api/v1/care-files/{cf_id}", headers=cg_verified["headers"])).status_code == 403
    assert (
        await client.post(f"/api/v1/handoff/{cf_id}", headers=cg_verified["headers"], json={"language": "ar"})
    ).status_code == 403

    # --- FAMILY A GRANTS TIME-LIMITED ACCESS -> CAREGIVER CAN READ & GENERATE HANDOFF, NOT MODIFY ---
    grant_resp = await client.post(
        f"/api/v1/care-files/{cf_id}/access",
        headers=fam_a["headers"],
        json={
            "caregiver_id": cg_v_profile["id"],
            "expires_at": (datetime.now(UTC) + timedelta(hours=4)).isoformat(),
        },
    )
    assert grant_resp.status_code == 201
    grant_id = grant_resp.json()["id"]

    assert (await client.get(f"/api/v1/care-files/{cf_id}", headers=cg_verified["headers"])).status_code == 200
    assert (await client.get(f"/api/v1/care-files/{cf_id}/medications", headers=cg_verified["headers"])).status_code == 200
    # Caregiver has READ-ONLY access to care file & medications -> PUT/POST med MUST be 403
    assert (
        await client.put(f"/api/v1/care-files/{cf_id}", headers=cg_verified["headers"], json={"area": "Maadi"})
    ).status_code == 403
    assert (
        await client.post(
            f"/api/v1/care-files/{cf_id}/medications",
            headers=cg_verified["headers"],
            json={"name": "Unauthorized Med", "dose": "1", "schedule": "daily"},
        )
    ).status_code == 403

    # Handoff works while authorised
    ho = await client.post(f"/api/v1/handoff/{cf_id}", headers=cg_verified["headers"], json={"language": "ar"})
    assert ho.status_code == 200

    # --- FAMILY A REVOKES ACCESS -> CAREGIVER IMMEDIATELY BLOCKED (403) ---
    rev = await client.post(
        f"/api/v1/care-files/{cf_id}/access/{grant_id}/revoke",
        headers=fam_a["headers"],
        json={"reason": "Shift ended early"},
    )
    assert rev.status_code == 200
    assert rev.json()["is_currently_active"] is False
    assert (await client.get(f"/api/v1/care-files/{cf_id}", headers=cg_verified["headers"])).status_code == 403
    assert (
        await client.post(f"/api/v1/handoff/{cf_id}", headers=cg_verified["headers"], json={"language": "ar"})
    ).status_code == 403

    # Verify denied & allowed care-file accesses are recorded in immutable audit_logs
    audits = await client.get(
        "/api/v1/admin/audit-logs",
        headers=seed_admin["headers"],
        params={"resource_type": "care_file"},
    )
    assert audits.status_code == 200
    outcomes = {row["outcome"] for row in audits.json()["items"]}
    assert "allowed" in outcomes
    assert "denied" in outcomes


@pytest.mark.asyncio(loop_scope="session")
async def test_redis_rate_limiter_enforces_429(client: AsyncClient) -> None:
    """Explicitly verifies Redis-backed rate limiting returns 429 Too Many Requests."""
    settings = get_settings()
    prev_enabled = settings.rate_limit_enabled
    prev_auth_limit = settings.rate_limit_auth_per_minute
    settings.rate_limit_enabled = True
    settings.rate_limit_auth_per_minute = 3
    try:
        statuses = []
        for _ in range(5):
            r = await client.post(
                "/api/v1/auth/login",
                json={"identifier": "nobody@kinly.app", "password": "WrongPassword1"},
            )
            statuses.append(r.status_code)
        assert 429 in statuses
    finally:
        settings.rate_limit_enabled = prev_enabled
        settings.rate_limit_auth_per_minute = prev_auth_limit
