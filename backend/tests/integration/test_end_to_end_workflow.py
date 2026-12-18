"""Full 10-Step End-to-End Workflow Test (Section 9) including MinIO Presigned URLs,
Retention Purge, Concurrency Double-Booking Protection, Grounded Handoff, Shift Change,
Auto-Expiring Access, Ratings, Messaging, and Admin Monitoring."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest
from httpx import AsyncClient

from tests.conftest import register_user


@pytest.mark.asyncio(loop_scope="session")
async def test_complete_kinly_end_to_end_workflow(
    client: AsyncClient,
    seed_admin: dict,
    tiny_png_bytes: bytes,
) -> None:
    # =========================================================================
    # 1. Caregiver Onboarding, Invalid File Rejection, Private MinIO Upload & Admin Review
    # =========================================================================
    cg1 = await register_user(client, role="caregiver", name="Nurse Amira Synthetic", language="ar")
    cg2 = await register_user(client, role="caregiver", name="Nurse Tarek Synthetic", language="en")
    fam = await register_user(client, role="family", name="Family Nasr City", language="ar")

    # Complete caregiver profiles
    for cg_user, area, exp, fee, specs in (
        (
            cg1,
            "Nasr City",
            10,
            230,
            ["medication_reminders", "mobility_support", "vital_sign_recording"],
        ),
        (
            cg2,
            "Heliopolis",
            7,
            210,
            ["mobility_support", "personal_care", "medication_reminders"],
        ),
    ):
        upd = await client.put(
            "/api/v1/caregivers/me",
            headers=cg_user["headers"],
            json={
                "area": area,
                "experience_years": exp,
                "specialties": specs,
                "certifications": ["basic_nursing", "elderly_care"],
                "available_days": ["Mon", "Tue", "Wed", "Thu", "Sat"],
                "available_shift_types": ["day", "flexible"],
                "languages": ["Arabic", "English"],
                "hourly_fee_egp": fee,
                "bio": "Synthetic experienced home-care nurse.",
            },
        )
        assert upd.status_code == 200

    # Attacker upload: fake SVG disguised as PNG MUST be rejected (415)
    bad_upload = await client.post(
        "/api/v1/caregivers/me/documents",
        headers=cg1["headers"],
        data={"document_type": "syndicate_id"},
        files={"file": ("evil.png", b"<svg onload=alert(1)></svg>", "image/png")},
    )
    assert bad_upload.status_code == 415

    # Valid Syndicate ID + National ID uploads for CG1 & CG2
    cg1_docs = []
    for dtype in ("syndicate_id", "national_id"):
        up = await client.post(
            "/api/v1/caregivers/me/documents",
            headers=cg1["headers"],
            data={"document_type": dtype},
            files={"file": (f"{dtype}.png", tiny_png_bytes, "image/png")},
        )
        assert up.status_code == 201
        cg1_docs.append(up.json())

    for dtype in ("syndicate_id", "national_id"):
        up2 = await client.post(
            "/api/v1/caregivers/me/documents",
            headers=cg2["headers"],
            data={"document_type": dtype},
            files={"file": (f"{dtype}.png", tiny_png_bytes, "image/png")},
        )
        assert up2.status_code == 201

    cg1_id = (await client.get("/api/v1/caregivers/me", headers=cg1["headers"])).json()["id"]
    cg2_id = (await client.get("/api/v1/caregivers/me", headers=cg2["headers"])).json()["id"]

    # Admin inspects pending queue and fetches REAL short-lived presigned URL from MinIO
    pending = await client.get("/api/v1/admin/verifications", headers=seed_admin["headers"])
    assert pending.status_code == 200
    assert len(pending.json()) == 2

    signed_resp = await client.get(
        f"/api/v1/admin/verifications/documents/{cg1_docs[0]['id']}/signed-url",
        headers=seed_admin["headers"],
    )
    assert signed_resp.status_code == 200
    signed_url = signed_resp.json()["signed_url"]

    # Real HTTP GET against MinIO: signed URL MUST work (200 + exact bytes), unsigned URL MUST be 403!
    async with httpx.AsyncClient() as real_http:
        dl = await real_http.get(signed_url)
        assert dl.status_code == 200
        assert dl.content == tiny_png_bytes

        unsigned_url = signed_url.split("?")[0]
        anon = await real_http.get(unsigned_url)
        assert anon.status_code in (401, 403)

    # Admin resubmission flow requires reason (422 without reason)
    bad_resub = await client.post(
        f"/api/v1/admin/verifications/{cg1_id}/decision",
        headers=seed_admin["headers"],
        json={"decision": "resubmit"},
    )
    assert bad_resub.status_code == 422

    # Admin approves CG1 & CG2 -> Section 11.2 retention policy purges raw ID blobs from MinIO!
    for cid in (cg1_id, cg2_id):
        dec = await client.post(
            f"/api/v1/admin/verifications/{cid}/decision",
            headers=seed_admin["headers"],
            json={"decision": "approve"},
        )
        assert dec.status_code == 200
        assert dec.json()["verification_status"] == "verified"
        assert all(d["purged_at"] is not None for d in dec.json()["documents"])

    # Attempting to re-sign a purged document returns 410 Gone
    purged_check = await client.get(
        f"/api/v1/admin/verifications/documents/{cg1_docs[0]['id']}/signed-url",
        headers=seed_admin["headers"],
    )
    assert purged_check.status_code == 410

    # =========================================================================
    # 2. Care File, Medications, Care Request, Fee Guidance & Caregiver Matching
    # =========================================================================
    cf_resp = await client.post(
        "/api/v1/care-files",
        headers=fam["headers"],
        json={
            "patient_pseudonym": "PAT-E2E-001",
            "patient_age_band": "80-89",
            "conditions": ["diabetes_monitoring", "mobility_limitation"],
            "mobility_level": "needs_some_support",
            "care_complexity": "medium",
            "preferred_language": "Arabic",
            "area": "Nasr City",
            "allergies": "Penicillin",
            "consent_flag": True,
        },
    )
    assert cf_resp.status_code == 201
    cf_id = cf_resp.json()["id"]

    med_resp = await client.post(
        f"/api/v1/care-files/{cf_id}/medications",
        headers=fam["headers"],
        json={
            "name": "Medication-A",
            "dose": "1 tablet",
            "schedule": "morning;evening",
            "status": "changed",
            "notes": "Evening schedule updated",
        },
    )
    assert med_resp.status_code == 201

    today = date.today()
    req_resp = await client.post(
        "/api/v1/requests",
        headers=fam["headers"],
        json={
            "care_file_id": cf_id,
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=3)).isoformat(),
            "requested_days": ["Mon", "Wed", "Sat"],
            "requested_shift_type": "day",
            "hours_per_shift": 8,
            "required_skills": ["medication_reminders", "mobility_support", "vital_sign_recording"],
            "max_distance_km": 15,
            "budget_egp": 700,
            "urgency": "soon",
        },
    )
    assert req_resp.status_code == 201
    req_id = req_resp.json()["id"]

    # Fee Recommendation (both /api/v1/price and Section 10 compatibility alias /price)
    price_resp = await client.post(
        "/price",
        headers=fam["headers"],
        json={"care_request_id": req_id, "language": "en"},
    )
    assert price_resp.status_code == 200
    price_data = price_resp.json()
    assert price_data["currency"] == "EGP"
    assert price_data["low"] <= price_data["median"] <= price_data["high"]
    assert price_data["signal"] in ("below", "within", "above")
    assert len(price_data["drivers"]) >= 1

    # Caregiver Matching & Ranking
    match_resp = await client.post(
        "/match",
        headers=fam["headers"],
        json={"care_request_id": req_id, "top_n": 5, "language": "en"},
    )
    assert match_resp.status_code == 200
    match_data = match_resp.json()
    assert match_data["eligible_count"] == 2
    # CG1 covers 3/3 skills and lives in Nasr City -> MUST rank #1!
    assert match_data["results"][0]["caregiver_id"] == cg1_id
    assert len(match_data["results"][0]["reasons"]) >= 1

    # Explicit MatchFeedback action (viewed)
    fb_resp = await client.post(
        "/api/v1/match/feedback",
        headers=fam["headers"],
        json={
            "request_id": req_id,
            "caregiver_id": cg1_id,
            "shown_rank": 1,
            "action": "viewed",
        },
    )
    assert fb_resp.status_code == 201

    # =========================================================================
    # 3. Invitations, Offers & Concurrent Double-Booking Race Prevention
    # =========================================================================
    inv_resp = await client.post(
        f"/api/v1/requests/{req_id}/invitations",
        headers=fam["headers"],
        json={"caregiver_id": cg1_id, "message": "Please review our request", "shown_rank": 1},
    )
    assert inv_resp.status_code == 201

    offer1 = await client.post(
        f"/api/v1/requests/{req_id}/offers",
        headers=cg1["headers"],
        json={"rate_egp": 650, "proposed_schedule": "9am-5pm", "message": "Ready to help"},
    )
    assert offer1.status_code == 201
    assert offer1.json()["fee_signal"] in ("below", "within", "above")

    offer2 = await client.post(
        f"/api/v1/requests/{req_id}/offers",
        headers=cg2["headers"],
        json={"rate_egp": 620, "proposed_schedule": "9am-5pm", "message": "Available"},
    )
    assert offer2.status_code == 201

    # Concurrency test: simultaneously accept offer1 and offer2 -> EXACTLY ONE succeeds!
    r_a, r_b = await asyncio.gather(
        client.post(f"/api/v1/offers/{offer1.json()['id']}/accept", headers=fam["headers"]),
        client.post(f"/api/v1/offers/{offer2.json()['id']}/accept", headers=fam["headers"]),
    )
    codes = sorted([r_a.status_code, r_b.status_code])
    assert codes == [200, 409], f"Expected atomic [200, 409], got {codes}"

    accepted_resp = r_a if r_a.status_code == 200 else r_b
    booking_data = accepted_resp.json()
    booking_id = booking_data["booking"]["id"]
    conv_id = booking_data["conversation_id"]
    winner = cg1 if booking_data["booking"]["caregiver_id"] == cg1_id else cg2
    incoming_cg = cg2 if winner is cg1 else cg1
    incoming_cg_id = cg2_id if winner is cg1 else cg1_id

    # =========================================================================
    # 4. Messaging, Visit Logging (with PII + Red Flags), Timeline & Shift-Change Handoff
    # =========================================================================
    msg_resp = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=fam["headers"],
        json={"content": "Welcome! Please arrive at 9 AM."},
    )
    assert msg_resp.status_code == 201
    assert (await client.post(f"/api/v1/conversations/{conv_id}/read", headers=winner["headers"])).status_code == 200

    # Winning caregiver logs 2 visits (note #2 intentionally embeds PII + needs_follow_up to verify redaction!)
    v1 = await client.post(
        f"/api/v1/bookings/{booking_id}/visits",
        headers=winner["headers"],
        json={
            "event_type": "routine_visit",
            "status_tag": "improved",
            "language": "en",
            "free_text": "Assisted with morning mobility and breakfast. Appetite was steady.",
            "tasks_completed": ["mobility_support", "meal_support"],
            "vitals": {"systolic_bp": 128, "diastolic_bp": 80, "heart_rate_bpm": 72, "spo2_pct": 97},
        },
    )
    assert v1.status_code == 201
    assert v1.json()["urgency_level"] == "none"

    v2 = await client.post(
        f"/api/v1/bookings/{booking_id}/visits",
        headers=winner["headers"],
        json={
            "event_type": "sleep_observation",
            "status_tag": "needs_follow_up",
            "language": "en",
            "free_text": (
                "Mr. Mahmoud Hassan had interrupted sleep and missed medication in the evening. "
                "Family phone +201012345678, ID 24901010101234, address 18 Abbas El-Akkad Street Apt 4."
            ),
            "tasks_completed": ["medication_reminder"],
            "medications_given": [{"name": "Medication-A", "dose": "1 tablet", "given": False}],
        },
    )
    assert v2.status_code == 201
    assert "missed_medication" in v2.json()["red_flags"]
    assert v2.json()["urgency_level"] == "medium"
    assert v2.json()["red_flag_disclaimer"] is not None

    # Timeline accessible by family & authorised caregiver
    hist = await client.get(f"/api/v1/care-files/{cf_id}/history", headers=fam["headers"])
    assert hist.status_code == 200
    assert hist.json()["total_visits"] == 2

    # Shift Change (Section 9.5): Family authorises incoming caregiver -> generates grounded PII-redacted handoff!
    shift_grant = await client.post(
        f"/api/v1/care-files/{cf_id}/access",
        headers=fam["headers"],
        json={
            "caregiver_id": incoming_cg_id,
            "expires_at": (datetime.now(UTC) + timedelta(hours=8)).isoformat(),
        },
    )
    assert shift_grant.status_code == 201

    handoff = await client.post(
        f"/handoff/{cf_id}",
        headers=incoming_cg["headers"],
        json={"language": "en", "window": 10},
    )
    assert handoff.status_code == 200
    ho = handoff.json()
    assert ho["valid_source_reference_rate"] == 1.0
    assert ho["pii_redactions_count"] >= 3
    assert "rather than replaces" in ho["disclaimer"].lower()
    serialized_ho = str(ho)
    # ZERO PII leaks in handoff output!
    assert "+201012345678" not in serialized_ho
    assert "24901010101234" not in serialized_ho
    assert "Abbas El-Akkad" not in serialized_ho
    assert set(ho["sources"]).issubset({v1.json()["id"], v2.json()["id"]})

    # =========================================================================
    # 5. Booking Completion -> Auto-Expiry of Caregiver Access -> Post-Case Rating
    # =========================================================================
    # Rating BEFORE completion MUST fail (409)
    early_rate = await client.post(
        f"/api/v1/bookings/{booking_id}/rating",
        headers=fam["headers"],
        json={"score": 5, "comment": "Too early"},
    )
    assert early_rate.status_code == 409

    comp = await client.post(f"/api/v1/bookings/{booking_id}/complete", headers=fam["headers"])
    assert comp.status_code == 200
    assert comp.json()["status"] == "completed"

    # Section 9.4 #4: Winning caregiver's care-file access MUST expire automatically!
    expired_read = await client.get(f"/api/v1/care-files/{cf_id}", headers=winner["headers"])
    assert expired_read.status_code == 403

    # Family submits rating -> caregiver rating_avg & past_case_count updated!
    rate = await client.post(
        f"/api/v1/bookings/{booking_id}/rating",
        headers=fam["headers"],
        json={"score": 5, "comment": "Compassionate and punctual"},
    )
    assert rate.status_code == 201

    # Duplicate rating rejected (409)
    dup_rate = await client.post(
        f"/api/v1/bookings/{booking_id}/rating",
        headers=fam["headers"],
        json={"score": 4},
    )
    assert dup_rate.status_code == 409

    winner_profile = (await client.get("/api/v1/caregivers/me", headers=winner["headers"])).json()
    assert float(winner_profile["rating_avg"]) == 5.0
    assert winner_profile["rating_count"] == 1
    assert winner_profile["past_case_count"] == 1

    # =========================================================================
    # 6. Admin Stats, ML Monitoring, Notifications, Reports & Privacy Export
    # =========================================================================
    notifs = await client.get("/api/v1/notifications", headers=fam["headers"])
    assert notifs.status_code == 200
    assert notifs.json()["total"] >= 3

    stats = await client.get("/api/v1/admin/stats", headers=seed_admin["headers"])
    assert stats.status_code == 200
    assert stats.json()["total_visits_logged"] == 2
    assert stats.json()["average_platform_rating"] == 5.0

    ml_mon = await client.get("/api/v1/admin/ml-monitoring", headers=seed_admin["headers"])
    assert ml_mon.status_code == 200
    assert ml_mon.json()["features"]["matching"]["total_invocations"] >= 1
    assert ml_mon.json()["features"]["fee"]["total_invocations"] >= 1
    assert ml_mon.json()["features"]["handoff"]["total_invocations"] >= 1

    notice = await client.get("/api/v1/privacy/notice")
    assert notice.status_code == 200
    my_data = await client.get("/api/v1/privacy/my-data", headers=fam["headers"])
    assert my_data.status_code == 200
    assert len(my_data.json()["care_files"]) == 1
