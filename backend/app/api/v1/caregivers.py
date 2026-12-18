"""Caregiver profile management, private document upload, and verified caregiver directory search."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, File, Form, Query, Request, UploadFile, status
from sqlalchemy import and_, func, select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentCaregiver, CurrentUser, DBSession
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.storage import get_storage_service, validate_verification_image
from app.core.vocabularies import resolve_area_metadata
from app.db.models.care_history import Rating
from app.db.models.caregiver import CaregiverProfile, VerificationDocument
from app.db.models.user import User
from app.schemas.care_history import RatingOut
from app.schemas.caregiver import (
    CaregiverMeOut,
    CaregiverProfileUpdate,
    CaregiverPublicOut,
    VerificationDocumentOut,
)
from app.schemas.common import PaginatedResponse
from app.services.audit_service import record_audit

router = APIRouter(prefix="/caregivers", tags=["Caregivers"])


def _to_public(profile: CaregiverProfile, full_name: str | None = None) -> CaregiverPublicOut:
    return CaregiverPublicOut(
        id=profile.id,
        user_id=profile.user_id,
        external_ref=profile.external_ref,
        full_name=full_name or (profile.user.full_name if profile.user else None),
        area=profile.area,
        governorate=profile.governorate,
        area_tier=profile.area_tier,
        experience_years=profile.experience_years,
        specialties=profile.specialties,
        certifications=profile.certifications,
        available_days=profile.available_days,
        available_shift_types=profile.available_shift_types,
        languages=profile.languages,
        hourly_fee_egp=profile.hourly_fee_egp,
        bio=profile.bio,
        past_cases_summary=profile.past_cases_summary,
        verification_status=profile.verification_status,
        is_verified=profile.verification_status == "verified",
        verified_at=profile.verified_at,
        rating_avg=profile.rating_avg,
        rating_count=profile.rating_count,
        response_rate=profile.response_rate,
        past_case_count=profile.past_case_count,
    )


@router.get("/me", response_model=CaregiverMeOut, summary="Get authenticated caregiver's own profile")
async def get_my_caregiver_profile(
    profile: CurrentCaregiver,
    current_user: CurrentUser,
) -> CaregiverMeOut:
    base = _to_public(profile, full_name=current_user.full_name)
    return CaregiverMeOut(
        **base.model_dump(),
        verification_rejection_reason=profile.verification_rejection_reason,
        updated_at=profile.updated_at,
    )


@router.put("/me", response_model=CaregiverMeOut, summary="Update authenticated caregiver's own profile")
async def update_my_caregiver_profile(
    payload: CaregiverProfileUpdate,
    profile: CurrentCaregiver,
    current_user: CurrentUser,
    db: DBSession,
) -> CaregiverMeOut:
    data = payload.model_dump(exclude_unset=True)
    if "area" in data and data["area"] is not None:
        canonical_area, canonical_gov, tier = resolve_area_metadata(
            data["area"],
            data.get("governorate") or profile.governorate,
        )
        profile.area = canonical_area
        profile.governorate = canonical_gov
        profile.area_tier = tier
        data.pop("area", None)
        data.pop("governorate", None)
    elif "governorate" in data and data["governorate"] is not None:
        profile.governorate = data.pop("governorate").strip()

    for field_name, value in data.items():
        setattr(profile, field_name, value)

    await db.commit()
    await db.refresh(profile)
    base = _to_public(profile, full_name=current_user.full_name)
    return CaregiverMeOut(
        **base.model_dump(),
        verification_rejection_reason=profile.verification_rejection_reason,
        updated_at=profile.updated_at,
    )


@router.post(
    "/me/documents",
    response_model=VerificationDocumentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Upload Egyptian Nursing Syndicate ID or National ID image to private storage",
)
async def upload_verification_document(
    request: Request,
    profile: CurrentCaregiver,
    current_user: CurrentUser,
    db: DBSession,
    document_type: Literal["syndicate_id", "national_id"] = Form(...),
    file: UploadFile = File(...),
) -> VerificationDocumentOut:
    settings = get_settings()
    raw_bytes = await file.read()
    content_type, extension, checksum = validate_verification_image(
        raw_bytes,
        max_bytes=settings.max_upload_size_bytes,
    )

    storage = get_storage_service()
    storage_key = await storage.upload_verification_document(
        caregiver_id=profile.id,
        document_type=document_type,
        content=raw_bytes,
        content_type=content_type,
        extension=extension,
        sha256_checksum=checksum,
    )

    doc = VerificationDocument(
        caregiver_id=profile.id,
        document_type=document_type,
        storage_key=storage_key,
        original_filename=(file.filename or f"{document_type}.{extension}")[:255],
        content_type=content_type,
        file_size_bytes=len(raw_bytes),
        sha256_checksum=checksum,
        status="pending",
    )
    db.add(doc)
    await db.flush()

    # Transition caregiver status to pending for admin verification workflow (Section 9.1)
    if profile.verification_status in ("unsubmitted", "resubmission_required", "rejected"):
        profile.verification_status = "pending"
        profile.verification_rejection_reason = None

    await record_audit(
        db,
        action="verification_document.upload",
        resource_type="verification_document",
        resource_id=doc.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role,
        request=request,
        metadata={"document_type": document_type, "size_bytes": len(raw_bytes)},
    )
    await db.commit()
    await db.refresh(doc)
    return VerificationDocumentOut.model_validate(doc)


@router.get(
    "/me/documents",
    response_model=list[VerificationDocumentOut],
    summary="List own uploaded verification document metadata (never exposes public URLs)",
)
async def list_my_verification_documents(
    profile: CurrentCaregiver,
    db: DBSession,
) -> list[VerificationDocumentOut]:
    stmt = (
        select(VerificationDocument)
        .where(VerificationDocument.caregiver_id == profile.id)
        .order_by(VerificationDocument.created_at.desc())
    )
    docs = list((await db.execute(stmt)).scalars().all())
    return [VerificationDocumentOut.model_validate(d) for d in docs]


@router.get(
    "",
    response_model=PaginatedResponse[CaregiverPublicOut],
    summary="Search verified caregivers with filters (Section 4.5 & 9.1: verified only)",
)
async def search_caregivers(
    db: DBSession,
    current_user: CurrentUser,
    area: str | None = Query(default=None),
    governorate: str | None = Query(default=None),
    specialty: str | None = Query(default=None),
    language: str | None = Query(default=None),
    shift_type: str | None = Query(default=None),
    available_day: str | None = Query(default=None),
    min_experience: int | None = Query(default=None, ge=0),
    max_fee: Decimal | None = Query(default=None, gt=0),
    min_rating: Decimal | None = Query(default=None, ge=0, le=5),
    sort_by: Literal["rating", "fee_asc", "fee_desc", "experience"] = Query(default="rating"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> PaginatedResponse[CaregiverPublicOut]:
    filters = [User.is_active.is_(True), User.is_suspended.is_(False)]

    # Section 4.5 & 9.1: Families and caregivers ONLY ever see admin-verified caregivers
    if current_user.role != "admin":
        filters.append(CaregiverProfile.verification_status == "verified")

    if area:
        filters.append(func.lower(CaregiverProfile.area) == area.strip().lower())
    if governorate:
        filters.append(func.lower(CaregiverProfile.governorate) == governorate.strip().lower())
    if specialty:
        filters.append(CaregiverProfile.specialties.any(specialty.strip()))
    if language:
        filters.append(CaregiverProfile.languages.any(language.strip()))
    if shift_type:
        filters.append(CaregiverProfile.available_shift_types.any(shift_type.strip()))
    if available_day:
        filters.append(CaregiverProfile.available_days.any(available_day.strip()))
    if min_experience is not None:
        filters.append(CaregiverProfile.experience_years >= min_experience)
    if max_fee is not None:
        filters.append(CaregiverProfile.hourly_fee_egp <= max_fee)
    if min_rating is not None:
        filters.append(CaregiverProfile.rating_avg >= min_rating)

    where_clause = and_(*filters)
    total = int(
        (
            await db.execute(
                select(func.count(CaregiverProfile.id))
                .join(User, User.id == CaregiverProfile.user_id)
                .where(where_clause)
            )
        ).scalar_one()
    )

    order_map = {
        "rating": (CaregiverProfile.rating_avg.desc(), CaregiverProfile.experience_years.desc()),
        "fee_asc": (CaregiverProfile.hourly_fee_egp.asc(), CaregiverProfile.rating_avg.desc()),
        "fee_desc": (CaregiverProfile.hourly_fee_egp.desc(), CaregiverProfile.rating_avg.desc()),
        "experience": (CaregiverProfile.experience_years.desc(), CaregiverProfile.rating_avg.desc()),
    }

    stmt = (
        select(CaregiverProfile)
        .join(User, User.id == CaregiverProfile.user_id)
        .options(selectinload(CaregiverProfile.user))
        .where(where_clause)
        .order_by(*order_map[sort_by])
        .limit(limit)
        .offset(offset)
    )
    rows = list((await db.execute(stmt)).scalars().all())
    return PaginatedResponse(
        items=[_to_public(p) for p in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{caregiver_id}",
    response_model=CaregiverPublicOut,
    summary="View a caregiver profile (families see verified caregivers only; never documents)",
)
async def get_caregiver_by_id(
    caregiver_id: uuid.UUID,
    current_user: CurrentUser,
    db: DBSession,
) -> CaregiverPublicOut:
    stmt = (
        select(CaregiverProfile)
        .options(selectinload(CaregiverProfile.user))
        .where(CaregiverProfile.id == caregiver_id)
    )
    profile = (await db.execute(stmt)).scalar_one_or_none()
    if profile is None:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="caregiver_not_found",
            message="Caregiver profile not found.",
            message_ar="ملف مقدم الرعاية غير موجود.",
        )

    is_own = profile.user_id == current_user.id
    if current_user.role != "admin" and not is_own and profile.verification_status != "verified":
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="caregiver_not_found",
            message="Caregiver profile not found.",
            message_ar="ملف مقدم الرعاية غير موجود.",
        )

    return _to_public(profile)


@router.get(
    "/{caregiver_id}/ratings",
    response_model=PaginatedResponse[RatingOut],
    summary="List completed-case family reviews for a verified caregiver",
)
async def list_caregiver_ratings(
    caregiver_id: uuid.UUID,
    current_user: CurrentUser,
    db: DBSession,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> PaginatedResponse[RatingOut]:
    profile = await db.get(CaregiverProfile, caregiver_id)
    if profile is None or (
        current_user.role != "admin"
        and profile.user_id != current_user.id
        and profile.verification_status != "verified"
    ):
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="caregiver_not_found",
            message="Caregiver not found.",
            message_ar="مقدم الرعاية غير موجود.",
        )

    total = int(
        (
            await db.execute(
                select(func.count(Rating.id)).where(Rating.caregiver_id == caregiver_id)
            )
        ).scalar_one()
    )
    rows = list(
        (
            await db.execute(
                select(Rating)
                .where(Rating.caregiver_id == caregiver_id)
                .order_by(Rating.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )
    return PaginatedResponse(
        items=[RatingOut.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )
