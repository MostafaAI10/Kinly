"""Privacy notice, retention disclosure, and data-subject export (Section 11 — Egypt Law No. 151 of 2020)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DBSession
from app.core.config import get_settings
from app.db.models.care_file import CareFile
from app.db.models.caregiver import CaregiverProfile
from app.db.models.marketplace import Booking, CareRequest

router = APIRouter(prefix="/privacy", tags=["Privacy & Compliance"])


@router.get("/notice", summary="Bilingual privacy, retention, and responsible-AI notice")
async def get_privacy_notice() -> dict:
    settings = get_settings()
    return {
        "jurisdiction_reference": "Egypt Personal Data Protection Law (Law No. 151 of 2020)",
        "consent_version": "pdpl-eg-2020-v1",
        "mvp_data_disclosure": "All MVP datasets and models are synthetic; no real patient or identity documents should be uploaded in development or demo environments.",
        "verification_document_retention": {
            "storage": "Private S3-compatible bucket (never publicly accessible)",
            "admin_access": f"Short-lived signed URLs ({settings.s3_presigned_url_expires_seconds}s TTL), audited",
            "auto_purge_on_final_decision": settings.retention_delete_verification_docs_on_final_decision,
            "family_visibility": "Families see only the Verified badge, never ID documents",
        },
        "llm_data_protection": {
            "server_side_only": True,
            "pii_redaction_before_llm": True,
            "zero_data_retention_requested": settings.llm_zero_data_retention,
            "medical_disclaimer_en": "Kinly provides decision support only — never medical diagnosis, treatment advice, or emergency response.",
            "medical_disclaimer_ar": "تقدم منصة كينلي أدوات دعم قرار فقط — ولا تقدم أي تشخيص طبي أو نصيحة علاجية أو استجابة للطوارئ.",
        },
    }


@router.get("/my-data", summary="Export authenticated user's own account and platform records")
async def export_my_data(current_user: CurrentUser, db: DBSession) -> dict:
    export: dict = {
        "exported_at": datetime.now(UTC).isoformat(),
        "user": {
            "id": str(current_user.id),
            "role": current_user.role,
            "full_name": current_user.full_name,
            "email": current_user.email,
            "phone": current_user.phone,
            "language": current_user.language,
            "created_at": current_user.created_at.isoformat(),
        },
    }

    if current_user.role == "family":
        care_files = list(
            (
                await db.execute(
                    select(CareFile)
                    .options(selectinload(CareFile.medications))
                    .where(CareFile.family_id == current_user.id)
                )
            )
            .scalars()
            .all()
        )
        requests_rows = list(
            (await db.execute(select(CareRequest).where(CareRequest.family_id == current_user.id)))
            .scalars()
            .all()
        )
        bookings = list(
            (await db.execute(select(Booking).where(Booking.family_id == current_user.id)))
            .scalars()
            .all()
        )
        export["care_files"] = [
            {
                "id": str(cf.id),
                "patient_pseudonym": cf.patient_pseudonym,
                "age_band": cf.patient_age_band,
                "conditions": cf.conditions,
                "area": cf.area,
                "consent_recorded_at": cf.consent_recorded_at.isoformat(),
                "medications_count": len(cf.medications),
            }
            for cf in care_files
        ]
        export["care_requests_count"] = len(requests_rows)
        export["bookings_count"] = len(bookings)
    elif current_user.role == "caregiver":
        cg = (
            await db.execute(select(CaregiverProfile).where(CaregiverProfile.user_id == current_user.id))
        ).scalar_one_or_none()
        if cg is not None:
            export["caregiver_profile"] = {
                "id": str(cg.id),
                "area": cg.area,
                "governorate": cg.governorate,
                "experience_years": cg.experience_years,
                "specialties": cg.specialties,
                "verification_status": cg.verification_status,
                "rating_avg": float(cg.rating_avg),
                "past_case_count": cg.past_case_count,
            }

    return export
