#!/usr/bin/env python3
"""Idempotent synthetic demo seeder for Kinly MVP (100% synthetic accounts & care data).

Usage:
    python database/seeds/seed_demo.py
"""

from __future__ import annotations

import asyncio
import sys
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.core.vocabularies import EGYPT_AREAS  # noqa: E402
from app.db.models import (  # noqa: E402
    AreaPricingBaseline,
    CareFile,
    CaregiverProfile,
    CareRequest,
    Medication,
    User,
    VisitNote,
)
from app.db.session import dispose_engine, get_session_factory  # noqa: E402

DEMO_PASSWORD = "KinlyDemo2026!"  # Synthetic demo password only


async def seed_demo() -> None:
    factory = get_session_factory()
    async with factory() as db:
        pw_hash = hash_password(DEMO_PASSWORD)

        async def _get_or_create_user(
            *,
            email: str,
            phone: str,
            full_name: str,
            role: str,
            language: str = "ar",
            external_ref: str | None = None,
        ) -> User:
            existing = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
            if existing is not None:
                return existing
            user = User(
                external_ref=external_ref,
                role=role,
                full_name=full_name,
                phone=phone,
                email=email,
                password_hash=pw_hash,
                language=language,
                email_verified=True,
                phone_verified=True,
            )
            db.add(user)
            await db.flush()
            return user

        # 1. Synthetic Admin & Families
        await _get_or_create_user(
            email="admin@kinly.demo",
            phone="+201000000001",
            full_name="Kinly Demo Admin",
            role="admin",
            language="en",
        )
        family_1 = await _get_or_create_user(
            email="family1@kinly.demo",
            phone="+201000000101",
            full_name="Synthetic Family Nasr City",
            role="family",
            language="ar",
        )
        await _get_or_create_user(
            email="family2@kinly.demo",
            phone="+201000000102",
            full_name="Synthetic Family Maadi",
            role="family",
            language="en",
        )

        # 2. Synthetic Caregivers (3 verified, 1 pending, 1 rejected)
        demo_caregivers = [
            (
                "caregiver.verified1@kinly.demo",
                "+201000000201",
                "Synthetic Nurse Amira",
                "DEMO-CG01",
                "Nasr City",
                "Cairo",
                "A",
                9,
                ["medication_reminders", "mobility_support", "vital_sign_recording", "postoperative_support"],
                ["basic_nursing", "elderly_care", "first_aid"],
                ["Mon", "Tue", "Wed", "Thu", "Sat"],
                ["day", "night", "flexible"],
                ["Arabic", "English"],
                Decimal("240.00"),
                "verified",
                Decimal("4.85"),
                14,
                32,
            ),
            (
                "caregiver.verified2@kinly.demo",
                "+201000000202",
                "Synthetic Nurse Tarek",
                "DEMO-CG02",
                "Heliopolis",
                "Cairo",
                "A",
                12,
                ["dementia_care", "medication_reminders", "personal_care", "night_supervision"],
                ["basic_nursing", "infection_control"],
                ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri"],
                ["night", "overnight", "flexible"],
                ["Arabic"],
                Decimal("275.00"),
                "verified",
                Decimal("4.70"),
                9,
                45,
            ),
            (
                "caregiver.verified3@kinly.demo",
                "+201000000203",
                "Synthetic Caregiver Salma",
                "DEMO-CG03",
                "Maadi",
                "Cairo",
                "A",
                5,
                ["companionship", "mobility_support", "feeding_support", "personal_care"],
                ["elderly_care", "caregiver_training"],
                ["Mon", "Wed", "Fri", "Sat"],
                ["day", "flexible"],
                ["Arabic", "English"],
                Decimal("195.00"),
                "verified",
                Decimal("4.55"),
                6,
                18,
            ),
            (
                "caregiver.pending@kinly.demo",
                "+201000000204",
                "Synthetic Pending Nurse",
                "DEMO-CG04",
                "Dokki",
                "Giza",
                "A",
                4,
                ["personal_care", "companionship"],
                ["first_aid"],
                ["Mon", "Tue", "Wed"],
                ["day"],
                ["Arabic"],
                Decimal("180.00"),
                "pending",
                Decimal("0.00"),
                0,
                0,
            ),
            (
                "caregiver.rejected@kinly.demo",
                "+201000000205",
                "Synthetic Rejected Applicant",
                "DEMO-CG05",
                "Haram",
                "Giza",
                "B",
                1,
                ["companionship"],
                [],
                ["Sat", "Sun"],
                ["day"],
                ["Arabic"],
                Decimal("140.00"),
                "rejected",
                Decimal("0.00"),
                0,
                0,
            ),
        ]

        for (
            email,
            phone,
            name,
            ext_ref,
            area,
            gov,
            tier,
            exp,
            specs,
            certs,
            days,
            shifts,
            langs,
            fee,
            vstatus,
            r_avg,
            r_cnt,
            past_cnt,
        ) in demo_caregivers:
            u = await _get_or_create_user(
                email=email,
                phone=phone,
                full_name=name,
                role="caregiver",
                external_ref=ext_ref,
            )
            cg = (
                await db.execute(select(CaregiverProfile).where(CaregiverProfile.user_id == u.id))
            ).scalar_one_or_none()
            if cg is None:
                cg = CaregiverProfile(
                    user_id=u.id,
                    external_ref=ext_ref,
                    area=area,
                    governorate=gov,
                    area_tier=tier,
                    experience_years=exp,
                    specialties=specs,
                    certifications=certs,
                    available_days=days,
                    available_shift_types=shifts,
                    languages=langs,
                    hourly_fee_egp=fee,
                    bio="Synthetic caregiver profile created for Kinly MVP demonstration.",
                    verification_status=vstatus,
                    verified_at=datetime.now(UTC) if vstatus == "verified" else None,
                    rating_avg=r_avg,
                    rating_count=r_cnt,
                    response_rate=Decimal("0.920"),
                    past_case_count=past_cnt,
                )
                db.add(cg)

        # 3. Synthetic Care File + Medications + Visit Notes + Open Care Request
        cf = (
            await db.execute(select(CareFile).where(CareFile.external_ref == "DEMO-CF0001"))
        ).scalar_one_or_none()
        if cf is None:
            cf = CareFile(
                external_ref="DEMO-CF0001",
                family_id=family_1.id,
                patient_pseudonym="PAT-DEMO-01",
                patient_age_band="80-89",
                conditions=["diabetes_monitoring", "hypertension_monitoring", "mobility_limitation"],
                mobility_level="needs_some_support",
                care_complexity="medium",
                preferred_language="Arabic",
                area="Nasr City",
                governorate="Cairo",
                allergies="No known food allergies recorded",
                routine_notes="Prefers morning walk inside the apartment after breakfast.",
                consent_flag=True,
                consent_recorded_at=datetime.now(UTC),
            )
            db.add(cf)
            await db.flush()

            db.add_all(
                [
                    Medication(
                        external_ref="DEMO-MED01",
                        care_file_id=cf.id,
                        name="Medication-A",
                        dose="1 tablet",
                        schedule="morning",
                        status="active",
                        effective_date=date.today() - timedelta(days=30),
                        notes="Generic synthetic placeholder; not a real prescription.",
                    ),
                    Medication(
                        external_ref="DEMO-MED02",
                        care_file_id=cf.id,
                        name="Medication-B",
                        dose="1 tablet",
                        schedule="evening",
                        status="changed",
                        effective_date=date.today() - timedelta(days=3),
                        notes="Evening reminder adjusted per family note.",
                    ),
                ]
            )

            now = datetime.now(UTC)
            db.add_all(
                [
                    VisitNote(
                        external_ref="DEMO-VN001",
                        care_file_id=cf.id,
                        visited_at=now - timedelta(days=2),
                        event_type="mobility_observation",
                        status_tag="unchanged",
                        language="ar",
                        free_text="احتاج المريض إلى مساعدة بسيطة عند الانتقال من السرير إلى الكرسي. لم يتم الإبلاغ عن سقوط.",
                        tasks_completed=["mobility_support", "personal_care"],
                        vitals={"systolic_bp": 132, "diastolic_bp": 82, "heart_rate_bpm": 74},
                    ),
                    VisitNote(
                        external_ref="DEMO-VN002",
                        care_file_id=cf.id,
                        visited_at=now - timedelta(days=1),
                        event_type="sleep_observation",
                        status_tag="needs_follow_up",
                        language="ar",
                        free_text="أفادت الأسرة بوجود نوم متقطع ليلًا. يُرجى متابعة الراحة المسائية مع مقدم الرعاية التالي.",
                        tasks_completed=["medication_reminder", "companionship"],
                    ),
                ]
            )

            db.add(
                CareRequest(
                    external_ref="DEMO-REQ01",
                    care_file_id=cf.id,
                    family_id=family_1.id,
                    area="Nasr City",
                    governorate="Cairo",
                    area_tier="A",
                    start_date=date.today(),
                    end_date=date.today() + timedelta(days=7),
                    requested_days=["Mon", "Wed", "Sat"],
                    requested_shift_type="day",
                    hours_per_shift=8,
                    required_skills=["medication_reminders", "mobility_support", "vital_sign_recording"],
                    max_distance_km=15,
                    budget_egp=Decimal("680.00"),
                    urgency="standard",
                    notes="Synthetic demo request for Nasr City daytime care.",
                    status="open",
                )
            )

        # 4. Seed baseline area pricing rows for all 25 Egyptian areas (if empty)
        existing_ap = (await db.execute(select(AreaPricingBaseline).limit(1))).scalar_one_or_none()
        if existing_ap is None:
            for idx, (area, gov, tier) in enumerate(EGYPT_AREAS, start=1):
                median_val = Decimal("420.00") if tier == "A" else (Decimal("350.00") if tier == "B" else Decimal("295.00"))
                db.add(
                    AreaPricingBaseline(
                        external_ref=f"DEMO-AP{idx:03d}",
                        area=area,
                        governorate=gov,
                        area_tier=tier,
                        period="2026-Q4",
                        median_fee_egp=median_val,
                        sample_size_band="medium",
                        baseline_note="Synthetic MVP baseline; not verified Egyptian market pricing.",
                    )
                )

        await db.commit()
    await dispose_engine()
    print("Demo synthetic data seeded successfully.")


if __name__ == "__main__":
    asyncio.run(seed_demo())
