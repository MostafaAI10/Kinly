"""Idempotent showcase seeder: 5 Families, 5 Caregivers, 5 Admins + full demo scenario.

Creates 15 clean, memorable accounts (password: `KinlyDemo2026!`) plus:
- Rich care files, medications, bilingual visit notes (for Handoff & Timeline)
- Open care request (today-dated, ideal for XGBoost matching & LightGBM fee guidance)
- Future-dated flexible care request (ideal for flexible fee & deferred care-file access)
- Active in-progress booking + conversation + active access grant (visit logging & chat)
- Completed booking (ready for 5-star family rating)
- Pending caregiver with real synthetic PNG verification documents in MinIO (admin review)
- Open moderation report (admin moderation queue)

Run inside backend container:
    docker exec kinly-backend python /app/database/seeds/seed_showcase.py
"""

from __future__ import annotations

import asyncio
import hashlib
import sys
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.core.storage import get_storage_service  # noqa: E402
from app.db.models.care_file import CareFile, CareFileAccessGrant, Medication  # noqa: E402
from app.db.models.care_history import VisitNote  # noqa: E402
from app.db.models.caregiver import CaregiverProfile, VerificationDocument  # noqa: E402
from app.db.models.communication import Conversation, Message, Notification  # noqa: E402
from app.db.models.governance import ModerationReport  # noqa: E402
from app.db.models.marketplace import Booking, CareRequest, Offer  # noqa: E402
from app.db.models.user import User  # noqa: E402
from app.db.session import dispose_engine, get_session_factory  # noqa: E402

SHOWCASE_PASSWORD = "KinlyDemo2026!"

# Valid 1x1 teal PNG (sample placeholder verification document — synthetic only)
SAMPLE_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x0cIDATx\x9cc\x10\x65\x60\x00\x00\x00\x69\x00\x46\x0d\x0a\x2d\xb4"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)
# Standard valid 1x1 PNG
VALID_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
)


async def _upsert_user(
    db: AsyncSession,
    *,
    email: str,
    phone: str,
    full_name: str,
    role: str,
    language: str,
    pw_hash: str,
) -> User:
    existing = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if existing:
        existing.full_name = full_name
        existing.role = role
        existing.language = language
        existing.password_hash = pw_hash
        existing.email_verified = True
        existing.phone_verified = True
        existing.is_active = True
        existing.is_suspended = False
        return existing
    user = User(
        email=email,
        phone=phone,
        full_name=full_name,
        role=role,
        language=language,
        password_hash=pw_hash,
        email_verified=True,
        phone_verified=True,
        is_active=True,
        is_suspended=False,
    )
    db.add(user)
    await db.flush()
    return user


async def _upsert_caregiver_profile(
    db: AsyncSession,
    *,
    user: User,
    external_ref: str,
    area: str,
    governorate: str,
    area_tier: str,
    experience_years: int,
    specialties: list[str],
    certifications: list[str],
    available_days: list[str],
    available_shift_types: list[str],
    languages: list[str],
    hourly_fee_egp: Decimal,
    rating_avg: Decimal,
    rating_count: int,
    response_rate: Decimal,
    past_case_count: int,
    verification_status: str,
    bio: str,
    rejection_reason: str | None = None,
) -> CaregiverProfile:
    prof = (
        await db.execute(select(CaregiverProfile).where(CaregiverProfile.user_id == user.id))
    ).scalar_one_or_none()
    if prof is None:
        prof = CaregiverProfile(user_id=user.id)
        db.add(prof)
    prof.external_ref = external_ref
    prof.area = area
    prof.governorate = governorate
    prof.area_tier = area_tier
    prof.experience_years = experience_years
    prof.specialties = specialties
    prof.certifications = certifications
    prof.available_days = available_days
    prof.available_shift_types = available_shift_types
    prof.languages = languages
    prof.hourly_fee_egp = hourly_fee_egp
    prof.rating_avg = rating_avg
    prof.rating_count = rating_count
    prof.response_rate = response_rate
    prof.past_case_count = past_case_count
    prof.verification_status = verification_status
    prof.verification_rejection_reason = rejection_reason
    prof.verified_at = datetime.now(UTC) if verification_status == "verified" else None
    prof.bio = bio
    await db.flush()
    return prof


async def seed_showcase() -> None:
    pw_hash = hash_password(SHOWCASE_PASSWORD)
    storage = get_storage_service()
    now = datetime.now(UTC)
    today = date.today()

    factory = get_session_factory()
    async with factory() as db:
        # ------------------------------------------------------------------
        # 1. FIVE ADMINS (admin1..admin5@kinly.demo)
        # ------------------------------------------------------------------
        admins_spec = [
            ("admin1@kinly.demo", "+201010000001", "Omar El-Sherif (Lead Admin)", "en"),
            ("admin2@kinly.demo", "+201010000002", "Nadine Mansour (Trust & Safety Admin)", "en"),
            ("admin3@kinly.demo", "+201010000003", "Khaled Mostafa (Governance & Audit Admin)", "ar"),
            ("admin4@kinly.demo", "+201010000004", "Yara Hossam (ML Operations Admin)", "en"),
            ("admin5@kinly.demo", "+201010000005", "Tamer Nabil (Platform Support Admin)", "ar"),
        ]
        admins: list[User] = []
        for email, phone, name, lang in admins_spec:
            admins.append(
                await _upsert_user(
                    db, email=email, phone=phone, full_name=name, role="admin", language=lang, pw_hash=pw_hash
                )
            )

        # ------------------------------------------------------------------
        # 2. FIVE FAMILIES (family1..family5@kinly.demo)
        # ------------------------------------------------------------------
        families_spec = [
            ("family1@kinly.demo", "+201000000101", "Salma El-Masry", "en"),
            ("family2@kinly.demo", "+201000000102", "Karim Abdelrahman", "en"),
            ("family3@kinly.demo", "+201010000103", "Noha Hassan", "ar"),
            ("family4@kinly.demo", "+201010000104", "Tarek Mansour", "en"),
            ("family5@kinly.demo", "+201010000105", "Heba Mostafa", "ar"),
        ]
        families: list[User] = []
        for email, phone, name, lang in families_spec:
            families.append(
                await _upsert_user(
                    db, email=email, phone=phone, full_name=name, role="family", language=lang, pw_hash=pw_hash
                )
            )

        # ------------------------------------------------------------------
        # 3. FIVE CAREGIVERS (caregiver1..caregiver5@kinly.demo)
        # ------------------------------------------------------------------
        caregivers_spec = [
            (
                "caregiver1@kinly.demo", "+201010000201", "Nurse Mona Ibrahim", "en",
                dict(
                    external_ref="SHOW-CG01", area="Nasr City", governorate="Cairo", area_tier="A",
                    experience_years=11,
                    specialties=[
                        "medication_reminders", "mobility_support", "vital_sign_recording",
                        "personal_care", "companionship",
                    ],
                    certifications=["basic_nursing", "elderly_care", "first_aid"],
                    available_days=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
                    available_shift_types=["day", "flexible"],
                    languages=["Arabic", "English"],
                    hourly_fee_egp=Decimal("85.00"), rating_avg=Decimal("4.92"), rating_count=34,
                    response_rate=Decimal("0.97"), past_case_count=42, verification_status="verified",
                    bio="Senior home-care nurse in Nasr City specializing in diabetes, blood pressure tracking, and safe elderly mobility.",
                ),
            ),
            (
                "caregiver2@kinly.demo", "+201010000202", "Nurse Ahmed Sherif", "en",
                dict(
                    external_ref="SHOW-CG02", area="Heliopolis", governorate="Cairo", area_tier="A",
                    experience_years=13,
                    specialties=[
                        "dementia_care", "postoperative_support", "vital_sign_recording",
                        "night_supervision", "medication_reminders",
                    ],
                    certifications=["basic_nursing", "first_aid", "infection_control", "elderly_care"],
                    available_days=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
                    available_shift_types=["day", "night", "overnight", "flexible"],
                    languages=["Arabic", "English"],
                    hourly_fee_egp=Decimal("95.00"), rating_avg=Decimal("4.85"), rating_count=28,
                    response_rate=Decimal("0.95"), past_case_count=38, verification_status="verified",
                    bio="Experienced postoperative and dementia care specialist covering Heliopolis and Nasr City across day and overnight shifts.",
                ),
            ),
            (
                "caregiver3@kinly.demo", "+201010000203", "Mariam Youssef", "ar",
                dict(
                    external_ref="SHOW-CG03", area="Maadi", governorate="Cairo", area_tier="A",
                    experience_years=6,
                    specialties=[
                        "mobility_support", "personal_care", "medication_reminders",
                        "feeding_support", "companionship",
                    ],
                    certifications=["elderly_care", "caregiver_training"],
                    available_days=["Mon", "Tue", "Wed", "Thu", "Sat", "Sun"],
                    available_shift_types=["day", "flexible"],
                    languages=["Arabic", "English"],
                    hourly_fee_egp=Decimal("68.00"), rating_avg=Decimal("4.72"), rating_count=16,
                    response_rate=Decimal("0.92"), past_case_count=19, verification_status="verified",
                    bio="Compassionate elderly caregiver in Maadi focused on daily routine, meal support, and medication reminders.",
                ),
            ),
            (
                "caregiver4@kinly.demo", "+201010000204", "Youssef Adel (Pending Review)", "en",
                dict(
                    external_ref="SHOW-CG04", area="New Cairo", governorate="Cairo", area_tier="A",
                    experience_years=7,
                    specialties=["wound_dressing_basic", "vital_sign_recording", "postoperative_support"],
                    certifications=["basic_nursing", "first_aid"],
                    available_days=["Mon", "Wed", "Fri", "Sat", "Sun"],
                    available_shift_types=["day", "night"],
                    languages=["Arabic", "English"],
                    hourly_fee_egp=Decimal("82.00"), rating_avg=Decimal("0.00"), rating_count=0,
                    response_rate=Decimal("0.90"), past_case_count=8, verification_status="pending",
                    bio="Nursing graduate awaiting admin verification of uploaded Syndicate ID and National ID.",
                ),
            ),
            (
                "caregiver5@kinly.demo", "+201010000205", "Dina Fawzy (Resubmission Needed)", "ar",
                dict(
                    external_ref="SHOW-CG05", area="Dokki", governorate="Giza", area_tier="A",
                    experience_years=4,
                    specialties=["companionship", "personal_care", "medication_reminders"],
                    certifications=["caregiver_training"],
                    available_days=["Tue", "Thu", "Fri", "Sat"],
                    available_shift_types=["day"],
                    languages=["Arabic"],
                    hourly_fee_egp=Decimal("60.00"), rating_avg=Decimal("0.00"), rating_count=0,
                    response_rate=Decimal("0.88"), past_case_count=3, verification_status="resubmission_required",
                    rejection_reason="Sample Syndicate ID image was cropped; please upload a clearer copy.",
                    bio="Elderly care assistant in Dokki.",
                ),
            ),
        ]
        cg_users: list[User] = []
        cg_profiles: list[CaregiverProfile] = []
        for email, phone, name, lang, p_kwargs in caregivers_spec:
            u = await _upsert_user(
                db, email=email, phone=phone, full_name=name, role="caregiver", language=lang, pw_hash=pw_hash
            )
            cg_users.append(u)
            cg_profiles.append(await _upsert_caregiver_profile(db, user=u, **p_kwargs))

        # Upload sample verification PNGs for caregiver4 (pending) so admin can open real 300s presigned URLs
        cg4 = cg_profiles[3]
        existing_docs = list(
            (await db.execute(select(VerificationDocument).where(VerificationDocument.caregiver_id == cg4.id)))
            .scalars()
            .all()
        )
        if not existing_docs:
            sha = hashlib.sha256(VALID_PNG).hexdigest()
            for doc_type, fname in [
                ("syndicate_id", "sample_syndicate_id.png"),
                ("national_id", "sample_national_id.png"),
            ]:
                key = await storage.upload_verification_document(
                    caregiver_id=cg4.id,
                    document_type=doc_type,
                    content=VALID_PNG,
                    content_type="image/png",
                    extension="png",
                    sha256_checksum=sha,
                )
                db.add(
                    VerificationDocument(
                        caregiver_id=cg4.id,
                        document_type=doc_type,
                        storage_key=key,
                        original_filename=fname,
                        content_type="image/png",
                        file_size_bytes=len(VALID_PNG),
                        sha256_checksum=sha,
                        status="pending",
                    )
                )

        # ------------------------------------------------------------------
        # 4. CARE FILES, MEDICATIONS & VISIT NOTES FOR ALL 5 FAMILIES
        # ------------------------------------------------------------------
        async def _ensure_care_file(ref: str, family: User, **kwargs) -> CareFile:
            cf = (await db.execute(select(CareFile).where(CareFile.external_ref == ref))).scalar_one_or_none()
            if cf:
                return cf
            cf = CareFile(
                external_ref=ref,
                family_id=family.id,
                consent_flag=True,
                consent_recorded_at=now,
                consent_version="v1.0-pdpl-2020",
                **kwargs,
            )
            db.add(cf)
            await db.flush()
            return cf

        # Family 1 — Main Showcase Care File (Nasr City)
        cf1 = await _ensure_care_file(
            "SHOW-CF01",
            families[0],
            patient_pseudonym="PAT-NASR-01",
            patient_age_band="80-89",
            conditions=["diabetes_monitoring", "hypertension_monitoring", "mobility_limitation"],
            mobility_level="needs_some_support",
            care_complexity="medium",
            preferred_language="Arabic",
            area="Nasr City",
            governorate="Cairo",
            allergies="Penicillin",
            dietary_notes="Low-sodium, diabetic-friendly meals; warm tea after lunch.",
            routine_notes="Morning walk in apartment at 10:00 AM; afternoon rest 2:00-4:00 PM.",
            comfort_notes="Prefers calm voice and familiar Arabic radio.",
            special_instructions="Check fasting blood glucose before breakfast and log BP twice daily.",
        )
        # Seed meds + 3 rich bilingual visit notes for cf1 if empty
        if not (await db.execute(select(Medication).where(Medication.care_file_id == cf1.id))).scalars().first():
            db.add_all([
                Medication(
                    care_file_id=cf1.id, name="Metformin 500mg", dose="1 tablet",
                    schedule="Morning & evening after meals", status="active", effective_date=today - timedelta(days=30),
                ),
                Medication(
                    care_file_id=cf1.id, name="Amlodipine 5mg", dose="1 tablet",
                    schedule="Daily at 08:00 AM", status="active", effective_date=today - timedelta(days=30),
                ),
                Medication(
                    care_file_id=cf1.id, name="Vitamin D3 2000 IU", dose="1 capsule",
                    schedule="Daily with lunch", status="changed", effective_date=today - timedelta(days=5),
                    notes="Dose adjusted from 1000 IU per family doctor update.",
                ),
            ])
        if not (await db.execute(select(VisitNote).where(VisitNote.care_file_id == cf1.id))).scalars().first():
            db.add_all([
                VisitNote(
                    external_ref="SHOW-VN01", care_file_id=cf1.id, caregiver_id=cg_profiles[0].id,
                    visited_at=now - timedelta(days=3), event_type="routine_visit", status_tag="unchanged",
                    language="en",
                    free_text="Patient was cheerful and ate full breakfast. Fasting glucose 118 mg/dL, BP 128/80. Completed 15-minute indoor walk with walker.",
                    tasks_completed=["medication_reminder", "vital_recording", "mobility_support"],
                    vitals={"systolic_bp": 128, "diastolic_bp": 80, "blood_glucose_mgdl": 118, "spo2_pct": 98},
                ),
                VisitNote(
                    external_ref="SHOW-VN02", care_file_id=cf1.id, caregiver_id=cg_profiles[0].id,
                    visited_at=now - timedelta(days=2), event_type="medication_reminder", status_tag="improved",
                    language="ar",
                    free_text="تناول المريض جرعة الصباح بانتظام مع وجبة خفيفة. السكر الصائم 114 والضغط 124/78. المزاج ممتاز والنوم كان هادئًا.",
                    tasks_completed=["medication_reminder", "meal_support"],
                    vitals={"systolic_bp": 124, "diastolic_bp": 78, "blood_glucose_mgdl": 114},
                ),
                VisitNote(
                    external_ref="SHOW-VN03", care_file_id=cf1.id, caregiver_id=cg_profiles[0].id,
                    visited_at=now - timedelta(days=1), event_type="shift_handover", status_tag="needs_follow_up",
                    language="en",
                    free_text="Mild knee stiffness after afternoon rest; remind next caregiver to assist carefully when standing and monitor evening hydration.",
                    tasks_completed=["mobility_support", "family_update"],
                    vitals={"systolic_bp": 132, "diastolic_bp": 82, "heart_rate_bpm": 74},
                ),
            ])

        # Family 2 — Future-Dated Flexible Shift Showcase (Maadi)
        cf2 = await _ensure_care_file(
            "SHOW-CF02",
            families[1],
            patient_pseudonym="PAT-MAADI-02",
            patient_age_band="80-89",
            conditions=["memory_support_need", "frailty_support", "multiple_medications"],
            mobility_level="needs_substantial_support",
            care_complexity="high",
            preferred_language="Arabic",
            area="Maadi",
            governorate="Cairo",
            routine_notes="Needs gentle reorientation in the evening and assistance with meals.",
        )
        if not (await db.execute(select(Medication).where(Medication.care_file_id == cf2.id))).scalars().first():
            db.add_all([
                Medication(care_file_id=cf2.id, name="Donepezil 5mg", dose="1 tablet", schedule="Bedtime", status="active"),
                Medication(care_file_id=cf2.id, name="Aspirin 81mg", dose="1 tablet", schedule="Morning", status="active"),
            ])

        # Family 3 — Active In-Progress Booking Showcase (Heliopolis)
        cf3 = await _ensure_care_file(
            "SHOW-CF03",
            families[2],
            patient_pseudonym="PAT-HELIO-03",
            patient_age_band="70-79",
            conditions=["postoperative_recovery", "mobility_limitation"],
            mobility_level="needs_some_support",
            care_complexity="high",
            preferred_language="Arabic",
            area="Heliopolis",
            governorate="Cairo",
            special_instructions="Keep surgical dressing dry; record temperature every shift.",
        )

        # Family 4 — Completed Booking Ready to Rate (New Cairo)
        cf4 = await _ensure_care_file(
            "SHOW-CF04",
            families[3],
            patient_pseudonym="PAT-NCAIRO-04",
            patient_age_band="70-79",
            conditions=["hypertension_monitoring"],
            mobility_level="independent",
            care_complexity="low",
            preferred_language="English",
            area="New Cairo",
            governorate="Cairo",
        )

        # Family 5 — Fresh Clean Family (Dokki)
        await _ensure_care_file(
            "SHOW-CF05",
            families[4],
            patient_pseudonym="PAT-DOKKI-05",
            patient_age_band="60-69",
            conditions=["diabetes_monitoring"],
            mobility_level="independent",
            care_complexity="low",
            preferred_language="Arabic",
            area="Dokki",
            governorate="Giza",
        )

        # ------------------------------------------------------------------
        # 5. IDEAL SHOWCASE REQUESTS, OFFERS, BOOKINGS, CHAT & REPORT
        # ------------------------------------------------------------------
        # (A) Family 1 OPEN Care Request (Ideal for live XGBoost Matching + LightGBM Fee + Accepting Offer!)
        req1 = (
            await db.execute(select(CareRequest).where(CareRequest.external_ref == "SHOW-REQ01"))
        ).scalar_one_or_none()
        if req1 is None:
            req1 = CareRequest(
                external_ref="SHOW-REQ01",
                care_file_id=cf1.id,
                family_id=families[0].id,
                area="Nasr City",
                governorate="Cairo",
                area_tier="A",
                start_date=today,
                end_date=today + timedelta(days=7),
                requested_days=["Mon", "Wed", "Sat"],
                requested_shift_type="day",
                hours_per_shift=8,
                required_skills=["medication_reminders", "mobility_support", "vital_sign_recording"],
                max_distance_km=15,
                budget_egp=Decimal("720.00"),
                urgency="soon",
                notes="Looking for a verified Nasr City / Heliopolis nurse for 8h day shifts (9 AM - 5 PM).",
                status="open",
            )
            db.add(req1)
            await db.flush()

            # Pre-seed 1 competing pending offer from caregiver3 (Mariam) so family1 can ALSO accept/compare immediately
            # while caregiver1 (Mona) is free to be invited & submit a fresh offer live on stage!
            db.add(
                Offer(
                    request_id=req1.id,
                    caregiver_id=cg_profiles[2].id,
                    rate_egp=Decimal("680.00"),
                    proposed_schedule="Mon, Wed, Sat · 09:00 AM - 05:00 PM",
                    message="Happy to support PAT-NASR-01 with morning medications, mobility, and meal prep.",
                    fee_signal="within",
                    status="pending",
                )
            )
            db.add(
                Notification(
                    user_id=families[0].id,
                    notification_type="offer_received",
                    title_en="New caregiver offer received",
                    title_ar="تم استلام عرض جديد من مقدم رعاية",
                    body_en="Mariam Youssef submitted an offer of 680 EGP/shift for your Nasr City care request.",
                    body_ar="قدّمت مريم يوسف عرضًا بقيمة 680 ج.م للوردية لطلب الرعاية في مدينة نصر.",
                    entity_type="care_request",
                    entity_id=str(req1.id),
                )
            )

        # (B) Family 2 OPEN Future-Dated FLEXIBLE Care Request (Showcases LightGBM flexible shift + Step 8 deferred access!)
        req2 = (
            await db.execute(select(CareRequest).where(CareRequest.external_ref == "SHOW-REQ02"))
        ).scalar_one_or_none()
        if req2 is None:
            req2 = CareRequest(
                external_ref="SHOW-REQ02",
                care_file_id=cf2.id,
                family_id=families[1].id,
                area="Maadi",
                governorate="Cairo",
                area_tier="A",
                start_date=today + timedelta(days=5),
                end_date=today + timedelta(days=12),
                requested_days=["Tue", "Thu", "Sat"],
                requested_shift_type="flexible",
                hours_per_shift=10,
                required_skills=["dementia_care", "medication_reminders", "personal_care"],
                max_distance_km=20,
                budget_egp=Decimal("1050.00"),
                urgency="standard",
                notes="Starts next week — flexible 10-hour shifts with dementia care experience.",
                status="open",
            )
            db.add(req2)
            await db.flush()

        # (C) Family 3 ACTIVE In-Progress Booking with Caregiver 2 (Showcases Visit Logging, Handoff, Chat!)
        req3 = (
            await db.execute(select(CareRequest).where(CareRequest.external_ref == "SHOW-REQ03"))
        ).scalar_one_or_none()
        if req3 is None:
            req3 = CareRequest(
                external_ref="SHOW-REQ03",
                care_file_id=cf3.id,
                family_id=families[2].id,
                area="Heliopolis",
                governorate="Cairo",
                area_tier="A",
                start_date=today - timedelta(days=1),
                end_date=today + timedelta(days=4),
                requested_days=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
                requested_shift_type="day",
                hours_per_shift=8,
                required_skills=["postoperative_support", "vital_sign_recording"],
                max_distance_km=15,
                budget_egp=Decimal("820.00"),
                urgency="urgent",
                status="matched",
            )
            db.add(req3)
            await db.flush()
            off3 = Offer(
                request_id=req3.id,
                caregiver_id=cg_profiles[1].id,
                rate_egp=Decimal("800.00"),
                proposed_schedule="Daily · 10:00 AM - 06:00 PM (Post-op recovery)",
                message="Available immediately for postoperative care in Heliopolis.",
                fee_signal="within",
                status="accepted",
            )
            db.add(off3)
            await db.flush()
            bk3 = Booking(
                request_id=req3.id,
                offer_id=off3.id,
                care_file_id=cf3.id,
                family_id=families[2].id,
                caregiver_id=cg_profiles[1].id,
                start_at=now - timedelta(days=1),
                end_at=now + timedelta(days=4),
                agreed_rate_egp=Decimal("800.00"),
                agreed_schedule=off3.proposed_schedule,
                status="in_progress",
            )
            db.add(bk3)
            await db.flush()
            db.add(
                CareFileAccessGrant(
                    care_file_id=cf3.id,
                    caregiver_id=cg_profiles[1].id,
                    booking_id=bk3.id,
                    granted_by_user_id=families[2].id,
                    starts_at=bk3.start_at,
                    expires_at=bk3.end_at,
                )
            )
            db.add(
                VisitNote(
                    external_ref="SHOW-VN04", care_file_id=cf3.id, booking_id=bk3.id,
                    caregiver_id=cg_profiles[1].id, visited_at=now - timedelta(hours=6),
                    event_type="vital_recording", status_tag="improved", language="ar",
                    free_text="تغيير الضمادة بنجاح، الجرح جاف ولا توجد علامات التهاب. الحرارة 36.8 والنبض 76.",
                    tasks_completed=["wound_dressing_basic", "vital_recording"],
                    vitals={"temperature_c": 36.8, "heart_rate_bpm": 76, "spo2_pct": 99},
                )
            )
            conv3 = Conversation(
                family_id=families[2].id,
                caregiver_id=cg_profiles[1].id,
                request_id=req3.id,
                booking_id=bk3.id,
                last_message_at=now - timedelta(hours=1),
            )
            db.add(conv3)
            await db.flush()
            db.add_all([
                Message(
                    conversation_id=conv3.id, sender_id=families[2].id,
                    content="مرحبًا أستاذ أحمد، هل تم قياس الحرارة اليوم؟",
                ),
                Message(
                    conversation_id=conv3.id, sender_id=cg_users[1].id,
                    content="أهلاً أستاذة نهى، نعم سجّلت القياسات في ملاحظة الزيارة والحرارة 36.8 مستقرة تمامًا.",
                ),
            ])

        # (D) Family 4 COMPLETED Booking with Caregiver 1 (Ready to Rate 1-5 stars!)
        req4 = (
            await db.execute(select(CareRequest).where(CareRequest.external_ref == "SHOW-REQ04"))
        ).scalar_one_or_none()
        if req4 is None:
            req4 = CareRequest(
                external_ref="SHOW-REQ04",
                care_file_id=cf4.id,
                family_id=families[3].id,
                area="New Cairo",
                governorate="Cairo",
                area_tier="A",
                start_date=today - timedelta(days=6),
                end_date=today - timedelta(days=2),
                requested_days=["Mon", "Wed"],
                requested_shift_type="day",
                hours_per_shift=6,
                required_skills=["vital_sign_recording", "companionship"],
                max_distance_km=20,
                budget_egp=Decimal("560.00"),
                urgency="standard",
                status="closed",
            )
            db.add(req4)
            await db.flush()
            off4 = Offer(
                request_id=req4.id,
                caregiver_id=cg_profiles[0].id,
                rate_egp=Decimal("540.00"),
                proposed_schedule="Mon, Wed · 10:00 AM - 04:00 PM",
                message="Completed shifts smoothly.",
                fee_signal="within",
                status="accepted",
            )
            db.add(off4)
            await db.flush()
            db.add(
                Booking(
                    request_id=req4.id,
                    offer_id=off4.id,
                    care_file_id=cf4.id,
                    family_id=families[3].id,
                    caregiver_id=cg_profiles[0].id,
                    start_at=now - timedelta(days=6),
                    end_at=now - timedelta(days=2),
                    agreed_rate_egp=Decimal("540.00"),
                    agreed_schedule=off4.proposed_schedule,
                    status="completed",
                    completed_at=now - timedelta(days=2),
                )
            )

        # (E) Open Moderation Report for Admin Console showcase
        existing_rep = (
            await db.execute(
                select(ModerationReport).where(
                    ModerationReport.reporter_user_id == families[3].id,
                    ModerationReport.status == "open",
                )
            )
        ).scalar_one_or_none()
        if existing_rep is None:
            db.add(
                ModerationReport(
                    reporter_user_id=families[3].id,
                    target_user_id=cg_users[4].id,
                    category="identity_concern",
                    description="Synthetic demo moderation report: requested admin verification double-check on profile details.",
                    status="open",
                )
            )

        await db.commit()
        print("Showcase seed complete: 5 families, 5 caregivers, 5 admins + end-to-end demo data ready.")
    await dispose_engine()


if __name__ == "__main__":
    asyncio.run(seed_showcase())
