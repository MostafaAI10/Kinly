#!/usr/bin/env python3
"""Load synthetic seed data from the packaged canonical `datasets/` directory (or an explicit git ref).

Usage:
    python database/seeds/seed_from_datasets.py --limit-caregivers 60 --limit-care-files 30
    python database/seeds/seed_from_datasets.py --data-dir /app/datasets
    python database/seeds/seed_from_datasets.py --git-ref origin/Datasets
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import io
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app.core.security import hash_password  # noqa: E402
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


DEFAULT_DATASETS_DIR = Path(__file__).resolve().parents[2] / "datasets"


def _read_csv_rows(rel_path: str, *, data_dir: Path | None, git_ref: str | None) -> list[dict[str, str]]:
    if git_ref:
        proc = subprocess.run(
            ["git", "show", f"{git_ref}:{rel_path}"],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        raw = proc.stdout
    else:
        base_dir = data_dir or DEFAULT_DATASETS_DIR
        target = base_dir / rel_path
        if not target.exists():
            raise FileNotFoundError(
                f"Canonical dataset file not found at {target}. Pass --data-dir or --git-ref."
            )
        raw = target.read_text(encoding="utf-8")
    return list(csv.DictReader(io.StringIO(raw)))


def _split_semi(val: str | None) -> list[str]:
    if not val:
        return []
    return [part.strip() for part in val.split(";") if part.strip()]


async def seed_from_datasets(
    *,
    data_dir: Path | None,
    git_ref: str | None,
    limit_caregivers: int,
    limit_care_files: int,
    limit_requests: int,
) -> None:
    pw_hash = hash_password("KinlyDataset2026!")

    caregiver_rows = _read_csv_rows("matching/caregivers.csv", data_dir=data_dir, git_ref=git_ref)[:limit_caregivers]
    care_file_rows = _read_csv_rows("handoff/care_files.csv", data_dir=data_dir, git_ref=git_ref)[:limit_care_files]
    visit_rows = _read_csv_rows("handoff/visit_notes.csv", data_dir=data_dir, git_ref=git_ref)
    med_rows = _read_csv_rows("handoff/medication_records.csv", data_dir=data_dir, git_ref=git_ref)
    req_rows = _read_csv_rows("matching/care_requests.csv", data_dir=data_dir, git_ref=git_ref)[:limit_requests]
    area_price_rows = _read_csv_rows("fee_recommendation/area_pricing.csv", data_dir=data_dir, git_ref=git_ref)

    factory = get_session_factory()
    async with factory() as db:
        # Ensure synthetic owner family for dataset care files
        ds_family = (
            await db.execute(select(User).where(User.email == "datasets.family@kinly.demo"))
        ).scalar_one_or_none()
        if ds_family is None:
            ds_family = User(
                external_ref="DS-FAM-0001",
                role="family",
                full_name="Synthetic Dataset Family",
                phone="+201099990001",
                email="datasets.family@kinly.demo",
                password_hash=pw_hash,
                language="ar",
                email_verified=True,
                phone_verified=True,
            )
            db.add(ds_family)
            await db.flush()

        # 1. Caregivers
        cg_added = 0
        for idx, row in enumerate(caregiver_rows, start=1):
            ext = row["caregiver_id"]
            if (await db.execute(select(CaregiverProfile).where(CaregiverProfile.external_ref == ext))).scalar_one_or_none():
                continue
            email = f"{ext.lower()}@kinly.synthetic"
            phone = f"+20108{idx:07d}"
            u = User(
                external_ref=ext,
                role="caregiver",
                full_name=row["display_name"],
                phone=phone,
                email=email,
                password_hash=pw_hash,
                language="ar",
                email_verified=True,
                phone_verified=True,
            )
            db.add(u)
            await db.flush()
            vstat = row["verification_status"]
            db.add(
                CaregiverProfile(
                    user_id=u.id,
                    external_ref=ext,
                    area=row["area"],
                    governorate=row["governorate"],
                    area_tier=row["area_tier"],
                    experience_years=int(row["experience_years"]),
                    specialties=_split_semi(row["specialties"]),
                    certifications=_split_semi(row["certifications"]),
                    available_days=_split_semi(row["available_days"]),
                    available_shift_types=_split_semi(row["available_shift_types"]),
                    languages=_split_semi(row["languages"]) or ["Arabic"],
                    hourly_fee_egp=Decimal(row["hourly_fee_egp"]),
                    verification_status=vstat,
                    verified_at=datetime.now(UTC) if vstat == "verified" else None,
                    rating_avg=Decimal(row["rating"]),
                    rating_count=max(1, int(row["past_case_count"]) // 2),
                    response_rate=Decimal(row["response_rate"]),
                    past_case_count=int(row["past_case_count"]),
                )
            )
            cg_added += 1

        # 2. Handoff Care Files
        cf_map: dict[str, CareFile] = {}
        cf_added = 0
        for row in care_file_rows:
            ext = row["care_file_id"]
            existing = (await db.execute(select(CareFile).where(CareFile.external_ref == ext))).scalar_one_or_none()
            if existing is not None:
                cf_map[ext] = existing
                continue
            cf = CareFile(
                external_ref=ext,
                family_id=ds_family.id,
                patient_pseudonym=row["patient_pseudonym"],
                patient_age_band=row["age_band"],
                conditions=_split_semi(row["condition_categories"]),
                mobility_level=row["mobility_level"],
                care_complexity=row["care_complexity"],
                preferred_language=row["preferred_language"],
                area=row["area"],
                governorate=row["governorate"],
                consent_flag=True,
                consent_recorded_at=datetime.now(UTC),
            )
            db.add(cf)
            await db.flush()
            cf_map[ext] = cf
            cf_added += 1

        # 3. Visit Notes for loaded Care Files
        vn_map: dict[str, VisitNote] = {}
        vn_added = 0
        for row in visit_rows:
            if row["care_file_id"] not in cf_map:
                continue
            ext = row["visit_note_id"]
            existing = (await db.execute(select(VisitNote).where(VisitNote.external_ref == ext))).scalar_one_or_none()
            if existing is not None:
                vn_map[ext] = existing
                continue
            visited_at = datetime.fromisoformat(row["visit_date"]).replace(tzinfo=UTC)
            vn = VisitNote(
                external_ref=ext,
                care_file_id=cf_map[row["care_file_id"]].id,
                visited_at=visited_at,
                event_type=row["event_type"],
                status_tag=row["status_tag"],
                language=row["language"],
                free_text=row["note_text"],
                tasks_completed=_split_semi(row["tasks_completed"]),
            )
            db.add(vn)
            await db.flush()
            vn_map[ext] = vn
            vn_added += 1

        # 4. Medications for loaded Care Files
        med_added = 0
        for row in med_rows:
            if row["care_file_id"] not in cf_map:
                continue
            ext = row["medication_record_id"]
            if (await db.execute(select(Medication).where(Medication.external_ref == ext))).scalar_one_or_none():
                continue
            src_note = vn_map.get(row.get("source_note_id") or "")
            db.add(
                Medication(
                    external_ref=ext,
                    care_file_id=cf_map[row["care_file_id"]].id,
                    name=row["medication_label"],
                    dose=row["dose_text"],
                    schedule=row["schedule_text"],
                    status=row["status"],
                    effective_date=date.fromisoformat(row["effective_date"]) if row.get("effective_date") else None,
                    source_note_id=src_note.id if src_note else None,
                )
            )
            med_added += 1

        # 5. Matching Care Requests (linked to first loaded Care File)
        req_added = 0
        default_cf = next(iter(cf_map.values()), None)
        if default_cf is not None:
            for row in req_rows:
                ext = row["request_id"]
                if (await db.execute(select(CareRequest).where(CareRequest.external_ref == ext))).scalar_one_or_none():
                    continue
                db.add(
                    CareRequest(
                        external_ref=ext,
                        care_file_id=default_cf.id,
                        family_id=ds_family.id,
                        area=row["area"],
                        governorate=row["governorate"],
                        area_tier=row["area_tier"],
                        start_date=date.today(),
                        end_date=date.today() + timedelta(days=7),
                        requested_days=_split_semi(row["requested_days"]) or ["Mon"],
                        requested_shift_type=row["requested_shift_type"],
                        hours_per_shift=int(row["hours_per_shift"]),
                        required_skills=_split_semi(row["required_skills"]) or ["personal_care"],
                        max_distance_km=int(row["max_distance_km"]),
                        budget_egp=Decimal(row["budget_egp"]),
                        status=row["request_status"],
                    )
                )
                req_added += 1

        # 6. Area Pricing Baselines
        ap_added = 0
        for row in area_price_rows:
            ext = row["area_pricing_id"]
            if (await db.execute(select(AreaPricingBaseline).where(AreaPricingBaseline.external_ref == ext))).scalar_one_or_none():
                continue
            db.add(
                AreaPricingBaseline(
                    external_ref=ext,
                    area=row["area"],
                    governorate=row["governorate"],
                    area_tier=row["area_tier"],
                    period=row["period"],
                    median_fee_egp=Decimal(row["median_fee_egp"]),
                    sample_size_band=row["sample_size_band"],
                    baseline_note=row["baseline_note"],
                )
            )
            ap_added += 1

        await db.commit()
    await dispose_engine()
    print(
        f"Seeded from Datasets: caregivers={cg_added}, care_files={cf_added}, "
        f"visit_notes={vn_added}, medications={med_added}, requests={req_added}, area_pricing={ap_added}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed PostgreSQL from packaged canonical datasets/ CSVs.")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_DATASETS_DIR,
        help="Path to canonical datasets/ directory (default: packaged datasets/)",
    )
    parser.add_argument(
        "--git-ref",
        type=str,
        default=None,
        help="Optional git ref override (e.g., origin/Datasets) when running outside container",
    )
    parser.add_argument("--limit-caregivers", type=int, default=60)
    parser.add_argument("--limit-care-files", type=int, default=30)
    parser.add_argument("--limit-requests", type=int, default=30)
    args = parser.parse_args()
    asyncio.run(
        seed_from_datasets(
            data_dir=args.data_dir,
            git_ref=args.git_ref,
            limit_caregivers=args.limit_caregivers,
            limit_care_files=args.limit_care_files,
            limit_requests=args.limit_requests,
        )
    )


if __name__ == "__main__":
    main()
