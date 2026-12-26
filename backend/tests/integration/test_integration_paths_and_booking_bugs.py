"""Integration tests for Step 3, Step 4, Step 8, and Step 9 verification:
- Booking preserves offer.proposed_schedule on booking.agreed_schedule
- Future-dated booking schedules CareFileAccessGrant at start_date (blocks early access with 403)
- Overlapping caregiver bookings across separate care requests are blocked with 409 (sequential & concurrent)
- External ML gateway contracts: eligible_count preserved before top_n truncation, source_mode distinguishes
  learned_model vs external_rule_fallback vs baseline_fallback, fee proposed_rate mapping, flexible shift,
  assumption notes passthrough, and failure fallback logging.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from tests.conftest import register_user


async def _create_verified_caregiver(
    client: AsyncClient,
    seed_admin: dict,
    tiny_png_bytes: bytes,
    *,
    name: str,
    area: str = "Nasr City",
    fee: int = 220,
) -> tuple[dict, str]:
    cg = await register_user(client, role="caregiver", name=name)
    await client.put(
        "/api/v1/caregivers/me",
        headers=cg["headers"],
        json={
            "area": area,
            "experience_years": 8,
            "specialties": ["medication_reminders", "mobility_support"],
            "certifications": ["basic_nursing"],
            "available_days": ["Mon", "Tue", "Wed", "Thu", "Sat"],
            "available_shift_types": ["day", "night", "flexible"],
            "languages": ["Arabic", "English"],
            "hourly_fee_egp": fee,
        },
    )
    await client.post(
        "/api/v1/caregivers/me/documents",
        headers=cg["headers"],
        data={"document_type": "syndicate_id"},
        files={"file": ("id.png", tiny_png_bytes, "image/png")},
    )
    cid = (await client.get("/api/v1/caregivers/me", headers=cg["headers"])).json()["id"]
    dec = await client.post(
        f"/api/v1/admin/verifications/{cid}/decision",
        headers=seed_admin["headers"],
        json={"decision": "approve"},
    )
    assert dec.status_code == 200
    return cg, cid


@pytest.mark.asyncio(loop_scope="session")
async def test_booking_preserves_schedule_defers_future_access_and_blocks_caregiver_overlap(
    client: AsyncClient,
    seed_admin: dict,
    tiny_png_bytes: bytes,
) -> None:
    fam1 = await register_user(client, role="family", name="Future Booking Family 1")
    fam2 = await register_user(client, role="family", name="Overlap Booking Family 2")
    cg, _cg_id = await _create_verified_caregiver(client, seed_admin, tiny_png_bytes, name="Single Schedule Nurse")

    # Both families create care files
    cf1 = (
        await client.post(
            "/api/v1/care-files",
            headers=fam1["headers"],
            json={
                "patient_pseudonym": "PAT-FUT-01",
                "patient_age_band": "80-89",
                "conditions": ["diabetes_monitoring"],
                "mobility_level": "needs_some_support",
                "area": "Nasr City",
                "consent_flag": True,
            },
        )
    ).json()
    cf2 = (
        await client.post(
            "/api/v1/care-files",
            headers=fam2["headers"],
            json={
                "patient_pseudonym": "PAT-OVL-02",
                "patient_age_band": "70-79",
                "conditions": ["hypertension_monitoring"],
                "mobility_level": "independent",
                "area": "Nasr City",
                "consent_flag": True,
            },
        )
    ).json()

    # Future-dated requests overlapping on [today+5 .. today+8] and [today+6 .. today+10]
    future_start_1 = date.today() + timedelta(days=5)
    future_end_1 = date.today() + timedelta(days=8)
    future_start_2 = date.today() + timedelta(days=6)
    future_end_2 = date.today() + timedelta(days=10)
    non_overlap_start = date.today() + timedelta(days=12)
    non_overlap_end = date.today() + timedelta(days=14)

    req1 = (
        await client.post(
            "/api/v1/requests",
            headers=fam1["headers"],
            json={
                "care_file_id": cf1["id"],
                "start_date": future_start_1.isoformat(),
                "end_date": future_end_1.isoformat(),
                "requested_days": ["Mon", "Wed"],
                "requested_shift_type": "day",
                "hours_per_shift": 8,
                "required_skills": ["medication_reminders"],
                "budget_egp": 650,
            },
        )
    ).json()
    req2 = (
        await client.post(
            "/api/v1/requests",
            headers=fam2["headers"],
            json={
                "care_file_id": cf2["id"],
                "start_date": future_start_2.isoformat(),
                "end_date": future_end_2.isoformat(),
                "requested_days": ["Tue", "Thu"],
                "requested_shift_type": "day",
                "hours_per_shift": 8,
                "required_skills": ["medication_reminders"],
                "budget_egp": 680,
            },
        )
    ).json()
    req3_non_overlap = (
        await client.post(
            "/api/v1/requests",
            headers=fam2["headers"],
            json={
                "care_file_id": cf2["id"],
                "start_date": non_overlap_start.isoformat(),
                "end_date": non_overlap_end.isoformat(),
                "requested_days": ["Sat"],
                "requested_shift_type": "flexible",
                "hours_per_shift": 6,
                "required_skills": ["mobility_support"],
                "budget_egp": 550,
            },
        )
    ).json()

    # Same caregiver submits offers on all three requests with explicit proposed_schedule
    o1 = (
        await client.post(
            f"/api/v1/requests/{req1['id']}/offers",
            headers=cg["headers"],
            json={"rate_egp": 640, "proposed_schedule": "Mon & Wed 08:30-16:30"},
        )
    ).json()
    o2 = (
        await client.post(
            f"/api/v1/requests/{req2['id']}/offers",
            headers=cg["headers"],
            json={"rate_egp": 660, "proposed_schedule": "Tue & Thu 09:00-17:00"},
        )
    ).json()
    o3 = (
        await client.post(
            f"/api/v1/requests/{req3_non_overlap['id']}/offers",
            headers=cg["headers"],
            json={"rate_egp": 520, "proposed_schedule": "Sat 10:00-16:00"},
        )
    ).json()

    # Concurrent accepts on overlapping requests for the SAME caregiver -> EXACTLY ONE succeeds (200) and ONE gets 409!
    r1, r2 = await asyncio.gather(
        client.post(f"/api/v1/offers/{o1['id']}/accept", headers=fam1["headers"]),
        client.post(f"/api/v1/offers/{o2['id']}/accept", headers=fam2["headers"]),
    )
    assert sorted([r1.status_code, r2.status_code]) == [200, 409]
    conflict = r1 if r1.status_code == 409 else r2
    assert conflict.json()["error"]["code"] == "caregiver_schedule_conflict"

    won = r1 if r1.status_code == 200 else r2
    won_body = won.json()
    won_cf_id = cf1["id"] if r1.status_code == 200 else cf2["id"]
    expected_sched = "Mon & Wed 08:30-16:30" if r1.status_code == 200 else "Tue & Thu 09:00-17:00"

    # Bug 8a: proposed_schedule MUST be preserved on booking.agreed_schedule
    assert won_body["booking"]["agreed_schedule"] == expected_sched

    # Bug 8b: Future-dated booking MUST NOT grant immediate care-file access before start_date!
    starts_at = datetime.fromisoformat(won_body["access_starts_at"])
    assert starts_at > datetime.now(UTC) + timedelta(days=3)
    early_read = await client.get(f"/api/v1/care-files/{won_cf_id}", headers=cg["headers"])
    assert early_read.status_code == 403
    early_handoff = await client.post(
        f"/api/v1/handoff/{won_cf_id}",
        headers=cg["headers"],
        json={"language": "en"},
    )
    assert early_handoff.status_code == 403

    # Non-overlapping future booking for the same caregiver MUST succeed (200)
    r3 = await client.post(f"/api/v1/offers/{o3['id']}/accept", headers=fam2["headers"])
    assert r3.status_code == 200
    assert r3.json()["booking"]["agreed_schedule"] == "Sat 10:00-16:00"


@pytest.mark.asyncio(loop_scope="session")
async def test_ml_gateway_contract_learned_rule_fallback_and_failure_paths(
    client: AsyncClient,
    seed_admin: dict,
    tiny_png_bytes: bytes,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Proves eligible_count preservation, honest source_mode mapping (learned vs internal rule fallback),
    fee proposed_rate + flexible + notes passthrough, and failure-path fallback logging."""
    fam = await register_user(client, role="family", name="ML Contract Family")
    _, cg1_id = await _create_verified_caregiver(client, seed_admin, tiny_png_bytes, name="ML Nurse 1")
    _, cg2_id = await _create_verified_caregiver(client, seed_admin, tiny_png_bytes, name="ML Nurse 2")

    cf = (
        await client.post(
            "/api/v1/care-files",
            headers=fam["headers"],
            json={
                "patient_pseudonym": "PAT-ML-01",
                "patient_age_band": "80-89",
                "conditions": ["diabetes_monitoring"],
                "mobility_level": "needs_some_support",
                "care_complexity": "medium",
                "area": "Nasr City",
                "consent_flag": True,
            },
        )
    ).json()
    req = (
        await client.post(
            "/api/v1/requests",
            headers=fam["headers"],
            json={
                "care_file_id": cf["id"],
                "start_date": date.today().isoformat(),
                "end_date": (date.today() + timedelta(days=2)).isoformat(),
                "requested_days": ["Mon", "Wed"],
                "requested_shift_type": "flexible",
                "hours_per_shift": 8,
                "required_skills": ["medication_reminders", "mobility_support"],
                "budget_egp": 700,
            },
        )
    ).json()

    settings = get_settings()
    orig_match_url = settings.matching_service_url
    orig_fee_url = settings.fee_service_url
    captured_fee_payload: dict = {}

    class _StubClient:
        mode = "learned"

        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url: str, json: dict, headers: dict):
            req_obj = httpx.Request("POST", url)
            if url.endswith("/match"):
                if self.mode == "fail":
                    return httpx.Response(401, json={"detail": "invalid key"}, request=req_obj)
                if self.mode == "rule_fallback":
                    return httpx.Response(
                        200,
                        json={
                            "care_request_id": json["care_request_id"],
                            "model_version": "matching-rule-fallback-v1.0.0",
                            "source_mode": "rule_fallback",
                            "eligible_count": 2,
                            "disclaimer": "Fallback disclaimer",
                            "results": [{"caregiver_id": cg1_id, "score": 0.72, "reasons": ["Rule reason"]}],
                        },
                        request=req_obj,
                    )
                return httpx.Response(
                    200,
                    json={
                        "care_request_id": json["care_request_id"],
                        "model_version": "matching-ranker-v1.0.0",
                        "source_mode": "learned_model",
                        "eligible_count": 2,
                        "disclaimer": "Learned model disclaimer",
                        "results": [{"caregiver_id": cg1_id, "score": 0.91, "reasons": ["Covers 2 of 2 required skills"]}],
                    },
                    request=req_obj,
                )
            if url.endswith("/price"):
                captured_fee_payload.clear()
                captured_fee_payload.update(json)
                if self.mode == "fail":
                    return httpx.Response(503, json={"detail": "fee service down"}, request=req_obj)
                return httpx.Response(
                    200,
                    json={
                        "care_request_id": json.get("care_request_id"),
                        "model_version": "1.0.0",
                        "source_mode": "learned_model",
                        "low": 590,
                        "median": 670,
                        "high": 760,
                        "currency": "EGP",
                        "signal": "within",
                        "drivers": ["Shift duration (8) raises the fee by about 120 EGP vs. an average request"],
                        "notes": [
                            "Caregiver experience not provided: assumed typical value 12.",
                            "Shift type 'flexible' was evaluated as the midpoint of day and night shifts.",
                        ],
                    },
                    request=req_obj,
                )
            raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr("app.services.ml_matching_service.httpx.AsyncClient", _StubClient)
    monkeypatch.setattr("app.services.ml_fee_service.httpx.AsyncClient", _StubClient)

    try:
        settings.matching_service_url = "http://matching:8001"
        settings.fee_service_url = "http://fee:8003"

        # 1. Learned matching path: top_n=1 returns 1 result while preserving full eligible_count=2!
        _StubClient.mode = "learned"
        m_learned = (
            await client.post(
                "/api/v1/match",
                headers=fam["headers"],
                json={"care_request_id": req["id"], "top_n": 1, "language": "en"},
            )
        ).json()
        assert m_learned["source_mode"] == "external_service"
        assert m_learned["model_version"] == "matching-ranker-v1.0.0"
        assert len(m_learned["results"]) == 1
        assert m_learned["eligible_count"] == 2

        # 2. External matching internal rule fallback MUST NOT claim external_service!
        _StubClient.mode = "rule_fallback"
        m_rule = (
            await client.post(
                "/api/v1/match",
                headers=fam["headers"],
                json={"care_request_id": req["id"], "top_n": 1, "language": "en"},
            )
        ).json()
        assert m_rule["source_mode"] == "external_rule_fallback"
        assert m_rule["eligible_count"] == 2
        assert m_rule["fallback_reason"] is not None

        # 3. External fee learned path: proposed_rate mapped, flexible accepted, notes & signed SHAP impact passed through!
        _StubClient.mode = "learned"
        p_learned = (
            await client.post(
                "/api/v1/price",
                headers=fam["headers"],
                json={"care_request_id": req["id"], "language": "en"},
            )
        ).json()
        assert captured_fee_payload["proposed_rate"] == 700.0
        assert captured_fee_payload["shift_type"] == "flexible"
        assert captured_fee_payload["caregiver_experience_years"] is None
        assert p_learned["source_mode"] == "external_service"
        assert p_learned["signal"] == "within"
        assert len(p_learned["notes"]) == 2
        assert p_learned["drivers"][0]["impact_egp"] == 120.0

        # 4. Failure paths (401 on matching, 503 on fee) fall back honestly with fallback_reason
        _StubClient.mode = "fail"
        m_fail = (
            await client.post(
                "/api/v1/match",
                headers=fam["headers"],
                json={"care_request_id": req["id"], "top_n": 2, "language": "en"},
            )
        ).json()
        assert m_fail["source_mode"] == "baseline_fallback"
        assert "HTTP 401" in (m_fail["fallback_reason"] or "")

        p_fail = (
            await client.post(
                "/api/v1/price",
                headers=fam["headers"],
                json={"care_request_id": req["id"], "language": "en"},
            )
        ).json()
        assert p_fail["source_mode"] == "baseline_fallback"
        assert "HTTP 503" in (p_fail["fallback_reason"] or "")
        assert any("baseline" in n.lower() for n in p_fail["notes"])

        # Admin ML monitoring exposes separate learned vs rule_fallback vs baseline counts!
        mon = (await client.get("/api/v1/admin/ml-monitoring", headers=seed_admin["headers"])).json()
        assert mon["features"]["matching"]["external_learned_count"] == 1
        assert mon["features"]["matching"]["external_rule_fallback_count"] == 1
        assert mon["features"]["matching"]["baseline_fallback_count"] == 1
        assert mon["features"]["fee"]["external_learned_count"] == 1
        assert mon["features"]["fee"]["baseline_fallback_count"] == 1
    finally:
        settings.matching_service_url = orig_match_url
        settings.fee_service_url = orig_fee_url
