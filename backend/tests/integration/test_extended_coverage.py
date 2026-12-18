"""Extended integration tests covering health/readiness, CRUD edge cases, verification reject/resubmit,
booking cancel, offer decline/withdraw, moderation reports, bilingual ML responses, and notifications."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from httpx import AsyncClient

from tests.conftest import register_user


@pytest.mark.asyncio(loop_scope="session")
async def test_health_readiness_metrics_and_profile_updates(client: AsyncClient) -> None:
    h = await client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    r = await client.get("/ready")
    assert r.status_code == 200
    assert r.json()["dependencies"] == {"postgres": True, "redis": True, "storage": True}

    m = await client.get("/metrics")
    assert m.status_code == 200
    assert m.json()["requests_total"] >= 1

    fam = await register_user(client, role="family", name="Update Me Family", language="ar")
    upd = await client.patch(
        "/api/v1/auth/me",
        headers=fam["headers"],
        json={"full_name": "Updated Family Name", "language": "en"},
    )
    assert upd.status_code == 200
    assert upd.json()["full_name"] == "Updated Family Name"
    assert upd.json()["language"] == "en"


@pytest.mark.asyncio(loop_scope="session")
async def test_care_file_crud_archive_and_medication_lifecycle(client: AsyncClient) -> None:
    fam = await register_user(client, role="family", name="CareFile CRUD Family")
    cf = (
        await client.post(
            "/api/v1/care-files",
            headers=fam["headers"],
            json={
                "patient_pseudonym": "PAT-CRUD-1",
                "patient_age_band": "70-79",
                "conditions": ["frailty_support"],
                "mobility_level": "independent",
                "area": "Maadi",
                "consent_flag": True,
            },
        )
    ).json()
    cf_id = cf["id"]

    # Update care file
    upd = await client.put(
        f"/api/v1/care-files/{cf_id}",
        headers=fam["headers"],
        json={"area": "Heliopolis", "care_complexity": "high", "allergies": "Dust"},
    )
    assert upd.status_code == 200
    assert upd.json()["area"] == "Heliopolis"
    assert upd.json()["care_complexity"] == "high"

    # Add -> Update -> Delete medication
    med = (
        await client.post(
            f"/api/v1/care-files/{cf_id}/medications",
            headers=fam["headers"],
            json={"name": "Medication-C", "dose": "5 ml", "schedule": "morning"},
        )
    ).json()
    med_upd = await client.put(
        f"/api/v1/care-files/{cf_id}/medications/{med['id']}",
        headers=fam["headers"],
        json={"status": "discontinued", "dose": "0 ml"},
    )
    assert med_upd.status_code == 200
    assert med_upd.json()["status"] == "discontinued"

    med_del = await client.delete(
        f"/api/v1/care-files/{cf_id}/medications/{med['id']}",
        headers=fam["headers"],
    )
    assert med_del.status_code == 200

    # Archive care file -> subsequent GET returns 404
    arch = await client.delete(f"/api/v1/care-files/{cf_id}", headers=fam["headers"])
    assert arch.status_code == 200
    assert (await client.get(f"/api/v1/care-files/{cf_id}", headers=fam["headers"])).status_code == 404


@pytest.mark.asyncio(loop_scope="session")
async def test_verification_resubmit_reject_and_moderation_reports(
    client: AsyncClient,
    seed_admin: dict,
    tiny_png_bytes: bytes,
) -> None:
    cg = await register_user(client, role="caregiver", name="Resubmit Caregiver")
    fam = await register_user(client, role="family", name="Reporter Family")

    up = await client.post(
        "/api/v1/caregivers/me/documents",
        headers=cg["headers"],
        data={"document_type": "syndicate_id"},
        files={"file": ("syn.png", tiny_png_bytes, "image/png")},
    )
    assert up.status_code == 201
    my_docs = await client.get("/api/v1/caregivers/me/documents", headers=cg["headers"])
    assert my_docs.status_code == 200
    assert len(my_docs.json()) == 1

    cg_id = (await client.get("/api/v1/caregivers/me", headers=cg["headers"])).json()["id"]

    # Request resubmission
    resub = await client.post(
        f"/api/v1/admin/verifications/{cg_id}/decision",
        headers=seed_admin["headers"],
        json={"decision": "resubmit", "reason": "Image is blurry"},
    )
    assert resub.status_code == 200
    assert resub.json()["verification_status"] == "resubmission_required"

    # Re-upload transitions back to pending
    up2 = await client.post(
        "/api/v1/caregivers/me/documents",
        headers=cg["headers"],
        data={"document_type": "national_id"},
        files={"file": ("nid.png", tiny_png_bytes, "image/png")},
    )
    assert up2.status_code == 201
    assert (await client.get("/api/v1/caregivers/me", headers=cg["headers"])).json()["verification_status"] == "pending"

    # Reject with reason purges images
    rej = await client.post(
        f"/api/v1/admin/verifications/{cg_id}/decision",
        headers=seed_admin["headers"],
        json={"decision": "reject", "reason": "Mismatch in syndicate number"},
    )
    assert rej.status_code == 200
    assert rej.json()["verification_status"] == "rejected"

    # Moderation report flow
    rep = await client.post(
        "/api/v1/reports",
        headers=fam["headers"],
        json={
            "target_user_id": cg["user"]["id"],
            "category": "identity_concern",
            "description": "Synthetic test report regarding verification status.",
        },
    )
    assert rep.status_code == 201
    rep_id = rep.json()["id"]

    reps = await client.get("/api/v1/admin/reports", headers=seed_admin["headers"])
    assert reps.status_code == 200
    assert any(r["id"] == rep_id for r in reps.json())

    res = await client.patch(
        f"/api/v1/admin/reports/{rep_id}",
        headers=seed_admin["headers"],
        json={"status": "resolved", "resolution_notes": "Account verified as rejected."},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "resolved"


@pytest.mark.asyncio(loop_scope="session")
async def test_offer_decline_withdraw_booking_cancel_and_arabic_ml(
    client: AsyncClient,
    seed_admin: dict,
    tiny_png_bytes: bytes,
) -> None:
    fam = await register_user(client, role="family", name="Booking Flows Family", language="ar")
    cg1 = await register_user(client, role="caregiver", name="Flow CG1", language="ar")
    cg2 = await register_user(client, role="caregiver", name="Flow CG2", language="ar")
    cg3 = await register_user(client, role="caregiver", name="Flow CG3", language="ar")

    cg_ids = []
    for cg in (cg1, cg2, cg3):
        await client.put(
            "/api/v1/caregivers/me",
            headers=cg["headers"],
            json={
                "area": "Dokki",
                "experience_years": 6,
                "specialties": ["personal_care", "companionship"],
                "available_days": ["Mon", "Wed", "Fri"],
                "available_shift_types": ["night", "flexible"],
                "languages": ["Arabic"],
                "hourly_fee_egp": 200,
            },
        )
        await client.post(
            "/api/v1/caregivers/me/documents",
            headers=cg["headers"],
            data={"document_type": "syndicate_id"},
            files={"file": ("id.png", tiny_png_bytes, "image/png")},
        )
        cid = (await client.get("/api/v1/caregivers/me", headers=cg["headers"])).json()["id"]
        await client.post(
            f"/api/v1/admin/verifications/{cid}/decision",
            headers=seed_admin["headers"],
            json={"decision": "approve"},
        )
        cg_ids.append(cid)

    cf = (
        await client.post(
            "/api/v1/care-files",
            headers=fam["headers"],
            json={
                "patient_pseudonym": "PAT-AR-01",
                "patient_age_band": "90+",
                "conditions": ["memory_support_need"],
                "mobility_level": "needs_substantial_support",
                "care_complexity": "high",
                "area": "Dokki",
                "consent_flag": True,
            },
        )
    ).json()

    today = date.today()
    req = (
        await client.post(
            "/api/v1/requests",
            headers=fam["headers"],
            json={
                "care_file_id": cf["id"],
                "start_date": today.isoformat(),
                "end_date": (today + timedelta(days=2)).isoformat(),
                "requested_days": ["Mon", "Wed"],
                "requested_shift_type": "night",
                "hours_per_shift": 10,
                "required_skills": ["personal_care", "companionship"],
                "max_distance_km": 20,
                "budget_egp": 900,
                "urgency": "urgent",
            },
        )
    ).json()

    # Ad-hoc Arabic /price + Arabic /match
    adhoc_price = await client.post(
        "/api/v1/price",
        headers=fam["headers"],
        json={
            "area": "Dokki",
            "hours_per_shift": 10,
            "shift_type": "night",
            "care_complexity": "high",
            "offer_rate_egp": 300,
            "language": "ar",
        },
    )
    assert adhoc_price.status_code == 200
    assert adhoc_price.json()["signal"] == "below"

    ar_match = await client.post(
        "/api/v1/match",
        headers=fam["headers"],
        json={"care_request_id": req["id"], "language": "ar", "top_n": 5},
    )
    assert ar_match.status_code == 200
    assert len(ar_match.json()["results"]) == 3

    # Offers: CG1 withdraws, CG2 declined by family, CG3 accepted -> started -> cancelled
    o1 = (await client.post(f"/api/v1/requests/{req['id']}/offers", headers=cg1["headers"], json={"rate_egp": 850})).json()
    o2 = (await client.post(f"/api/v1/requests/{req['id']}/offers", headers=cg2["headers"], json={"rate_egp": 950})).json()
    o3 = (await client.post(f"/api/v1/requests/{req['id']}/offers", headers=cg3["headers"], json={"rate_egp": 880})).json()

    assert (await client.post(f"/api/v1/offers/{o1['id']}/withdraw", headers=cg1["headers"])).json()["status"] == "withdrawn"
    assert (await client.post(f"/api/v1/offers/{o2['id']}/decline", headers=fam["headers"])).json()["status"] == "declined"

    acc = (await client.post(f"/api/v1/offers/{o3['id']}/accept", headers=fam["headers"])).json()
    bid = acc["booking"]["id"]

    assert (await client.post(f"/api/v1/bookings/{bid}/start", headers=cg3["headers"])).json()["status"] == "in_progress"
    cancel = await client.post(
        f"/api/v1/bookings/{bid}/cancel",
        headers=fam["headers"],
        json={"reason": "Family schedule changed"},
    )
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "cancelled"

    # Cancelled booking MUST immediately revoke CG3 care-file access
    assert (await client.get(f"/api/v1/care-files/{cf['id']}", headers=cg3["headers"])).status_code == 403

    # Mark all notifications read
    notifs = (await client.get("/api/v1/notifications", headers=fam["headers"])).json()["items"]
    if notifs:
        assert (await client.patch(f"/api/v1/notifications/{notifs[0]['id']}/read", headers=fam["headers"])).status_code == 200
    assert (await client.post("/api/v1/notifications/read-all", headers=fam["headers"])).status_code == 200
