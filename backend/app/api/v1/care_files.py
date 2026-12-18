"""Care files, medication schedules, and family-controlled time-limited access grants."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Request, status
from sqlalchemy import and_, select, update
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DBSession, FamilyUser
from app.core.exceptions import AppError
from app.core.vocabularies import resolve_area_metadata
from app.db.models.care_file import CareFile, CareFileAccessGrant, Medication
from app.db.models.caregiver import CaregiverProfile
from app.schemas.care_file import (
    AccessGrantCreate,
    AccessGrantOut,
    AccessRevokeRequest,
    CareFileCreate,
    CareFileOut,
    CareFileUpdate,
    MedicationCreate,
    MedicationOut,
    MedicationUpdate,
)
from app.schemas.common import MessageResponse
from app.services.access_service import assert_care_file_access
from app.services.audit_service import record_audit
from app.services.notification_service import notify_user

router = APIRouter(prefix="/care-files", tags=["Care Files & Medications"])


def _serialize_grant(grant: CareFileAccessGrant) -> AccessGrantOut:
    now = datetime.now(UTC)
    active = grant.revoked_at is None and grant.starts_at <= now <= grant.expires_at
    return AccessGrantOut(
        id=grant.id,
        care_file_id=grant.care_file_id,
        caregiver_id=grant.caregiver_id,
        booking_id=grant.booking_id,
        granted_by_user_id=grant.granted_by_user_id,
        starts_at=grant.starts_at,
        expires_at=grant.expires_at,
        revoked_at=grant.revoked_at,
        revoke_reason=grant.revoke_reason,
        is_currently_active=active,
        created_at=grant.created_at,
    )


@router.post(
    "",
    response_model=CareFileOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a care file (family only; requires explicit consent_flag=true)",
)
async def create_care_file(
    payload: CareFileCreate,
    request: Request,
    family_user: FamilyUser,
    db: DBSession,
) -> CareFileOut:
    canonical_area, canonical_gov, _ = resolve_area_metadata(payload.area, payload.governorate)
    care_file = CareFile(
        family_id=family_user.id,
        patient_pseudonym=payload.patient_pseudonym.strip(),
        patient_age_band=payload.patient_age_band,
        conditions=payload.conditions,
        mobility_level=payload.mobility_level,
        care_complexity=payload.care_complexity,
        preferred_language=payload.preferred_language,
        area=canonical_area,
        governorate=canonical_gov,
        allergies=payload.allergies,
        dietary_notes=payload.dietary_notes,
        routine_notes=payload.routine_notes,
        comfort_notes=payload.comfort_notes,
        special_instructions=payload.special_instructions,
        consent_flag=True,
        consent_recorded_at=datetime.now(UTC),
    )
    db.add(care_file)
    await db.flush()

    await record_audit(
        db,
        action="care_file.create",
        resource_type="care_file",
        resource_id=care_file.id,
        actor_user_id=family_user.id,
        actor_role=family_user.role,
        request=request,
        metadata={"consent_recorded": True},
    )
    await db.commit()
    stmt = (
        select(CareFile)
        .options(selectinload(CareFile.medications))
        .where(CareFile.id == care_file.id)
    )
    loaded = (await db.execute(stmt)).scalar_one()
    return CareFileOut.model_validate(loaded)


@router.get(
    "",
    response_model=list[CareFileOut],
    summary="List accessible care files (family: own; caregiver: currently authorised; admin: forbidden)",
)
async def list_care_files(
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
) -> list[CareFileOut]:
    if current_user.role == "admin":
        await record_audit(
            db,
            action="care_file.list",
            resource_type="care_file",
            actor_user_id=current_user.id,
            actor_role=current_user.role,
            outcome="denied",
            request=request,
            metadata={"reason": "admin_no_default_care_file_access"},
        )
        await db.commit()
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="admin_care_file_restricted",
            message="Platform administrators do not have default access to care files.",
            message_ar="لا يمتلك مديرو المنصة صلاحية افتراضية للوصول إلى ملفات الرعاية.",
        )

    if current_user.role == "family":
        stmt = (
            select(CareFile)
            .options(selectinload(CareFile.medications))
            .where(and_(CareFile.family_id == current_user.id, CareFile.is_archived.is_(False)))
            .order_by(CareFile.created_at.desc())
        )
        files = list((await db.execute(stmt)).scalars().all())
        return [CareFileOut.model_validate(cf) for cf in files]

    # Caregiver: return ONLY care files with currently active, non-revoked access grants
    cg = (
        await db.execute(select(CaregiverProfile).where(CaregiverProfile.user_id == current_user.id))
    ).scalar_one_or_none()
    if cg is None or cg.verification_status != "verified":
        return []

    now = datetime.now(UTC)
    stmt = (
        select(CareFile)
        .join(CareFileAccessGrant, CareFileAccessGrant.care_file_id == CareFile.id)
        .options(selectinload(CareFile.medications))
        .where(
            and_(
                CareFile.is_archived.is_(False),
                CareFileAccessGrant.caregiver_id == cg.id,
                CareFileAccessGrant.revoked_at.is_(None),
                CareFileAccessGrant.starts_at <= now,
                CareFileAccessGrant.expires_at >= now,
            )
        )
        .distinct()
        .order_by(CareFile.created_at.desc())
    )
    files = list((await db.execute(stmt)).scalars().all())
    return [CareFileOut.model_validate(cf) for cf in files]


@router.get("/{care_file_id}", response_model=CareFileOut, summary="Read a care file (audited)")
async def get_care_file(
    care_file_id: uuid.UUID,
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
) -> CareFileOut:
    await assert_care_file_access(
        db,
        user=current_user,
        care_file_id=care_file_id,
        mode="read",
        request=request,
        audit_action="care_file.read",
    )
    stmt = (
        select(CareFile)
        .options(selectinload(CareFile.medications))
        .where(CareFile.id == care_file_id)
    )
    loaded = (await db.execute(stmt)).scalar_one()
    await db.commit()
    return CareFileOut.model_validate(loaded)


@router.put("/{care_file_id}", response_model=CareFileOut, summary="Update a care file (family owner only)")
async def update_care_file(
    care_file_id: uuid.UUID,
    payload: CareFileUpdate,
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
) -> CareFileOut:
    care_file, _ = await assert_care_file_access(
        db,
        user=current_user,
        care_file_id=care_file_id,
        mode="write_family",
        request=request,
        audit_action="care_file.update",
    )
    data = payload.model_dump(exclude_unset=True)
    if "area" in data and data["area"] is not None:
        canonical_area, canonical_gov, _ = resolve_area_metadata(
            data["area"],
            data.get("governorate") or care_file.governorate,
        )
        care_file.area = canonical_area
        care_file.governorate = canonical_gov
        data.pop("area", None)
        data.pop("governorate", None)

    for field_name, value in data.items():
        setattr(care_file, field_name, value)

    await db.commit()
    stmt = (
        select(CareFile)
        .options(selectinload(CareFile.medications))
        .where(CareFile.id == care_file_id)
    )
    loaded = (await db.execute(stmt)).scalar_one()
    return CareFileOut.model_validate(loaded)


@router.delete(
    "/{care_file_id}",
    response_model=MessageResponse,
    summary="Archive a care file and revoke all active caregiver access grants",
)
async def archive_care_file(
    care_file_id: uuid.UUID,
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
) -> MessageResponse:
    care_file, _ = await assert_care_file_access(
        db,
        user=current_user,
        care_file_id=care_file_id,
        mode="write_family",
        request=request,
        audit_action="care_file.archive",
    )
    care_file.is_archived = True
    now = datetime.now(UTC)
    await db.execute(
        update(CareFileAccessGrant)
        .where(
            CareFileAccessGrant.care_file_id == care_file_id,
            CareFileAccessGrant.revoked_at.is_(None),
        )
        .values(revoked_at=now, revoked_by_user_id=current_user.id, revoke_reason="care_file_archived")
    )
    await db.commit()
    return MessageResponse(message="Care file archived.", message_ar="تم أرشفة ملف الرعاية.")


# --- Medications ---
@router.post(
    "/{care_file_id}/medications",
    response_model=MedicationOut,
    status_code=status.HTTP_201_CREATED,
    summary="Add a medication to a care file (family owner only)",
)
async def add_medication(
    care_file_id: uuid.UUID,
    payload: MedicationCreate,
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
) -> MedicationOut:
    await assert_care_file_access(
        db,
        user=current_user,
        care_file_id=care_file_id,
        mode="write_family",
        request=request,
        audit_action="medication.create",
    )
    med = Medication(
        care_file_id=care_file_id,
        name=payload.name.strip(),
        dose=payload.dose.strip(),
        schedule=payload.schedule.strip(),
        status=payload.status,
        effective_date=payload.effective_date,
        notes=payload.notes,
        source_note_id=payload.source_note_id,
    )
    db.add(med)
    await db.commit()
    await db.refresh(med)
    return MedicationOut.model_validate(med)


@router.get(
    "/{care_file_id}/medications",
    response_model=list[MedicationOut],
    summary="List medications for a care file (family owner or authorised caregiver only)",
)
async def list_medications(
    care_file_id: uuid.UUID,
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
) -> list[MedicationOut]:
    await assert_care_file_access(
        db,
        user=current_user,
        care_file_id=care_file_id,
        mode="read",
        request=request,
        audit_action="medication.list",
    )
    rows = list(
        (
            await db.execute(
                select(Medication)
                .where(Medication.care_file_id == care_file_id)
                .order_by(Medication.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    await db.commit()
    return [MedicationOut.model_validate(m) for m in rows]


@router.put(
    "/{care_file_id}/medications/{medication_id}",
    response_model=MedicationOut,
    summary="Update a medication entry (family owner only)",
)
async def update_medication(
    care_file_id: uuid.UUID,
    medication_id: uuid.UUID,
    payload: MedicationUpdate,
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
) -> MedicationOut:
    await assert_care_file_access(
        db,
        user=current_user,
        care_file_id=care_file_id,
        mode="write_family",
        request=request,
        audit_action="medication.update",
    )
    med = await db.get(Medication, medication_id)
    if med is None or med.care_file_id != care_file_id:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="medication_not_found",
            message="Medication record not found.",
            message_ar="سجل الدواء غير موجود.",
        )
    for field_name, value in payload.model_dump(exclude_unset=True).items():
        setattr(med, field_name, value)
    await db.commit()
    await db.refresh(med)
    return MedicationOut.model_validate(med)


@router.delete(
    "/{care_file_id}/medications/{medication_id}",
    response_model=MessageResponse,
    summary="Delete a medication entry (family owner only)",
)
async def delete_medication(
    care_file_id: uuid.UUID,
    medication_id: uuid.UUID,
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
) -> MessageResponse:
    await assert_care_file_access(
        db,
        user=current_user,
        care_file_id=care_file_id,
        mode="write_family",
        request=request,
        audit_action="medication.delete",
    )
    med = await db.get(Medication, medication_id)
    if med is None or med.care_file_id != care_file_id:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="medication_not_found",
            message="Medication record not found.",
            message_ar="سجل الدواء غير موجود.",
        )
    await db.delete(med)
    await db.commit()
    return MessageResponse(message="Medication removed.", message_ar="تم حذف الدواء.")


# --- Explicit Time-Limited Caregiver Access Management (Section 4.1 & 9.4) ---
@router.get(
    "/{care_file_id}/access",
    response_model=list[AccessGrantOut],
    summary="List active and past caregiver access grants (family owner only)",
)
async def list_access_grants(
    care_file_id: uuid.UUID,
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
) -> list[AccessGrantOut]:
    await assert_care_file_access(
        db,
        user=current_user,
        care_file_id=care_file_id,
        mode="write_family",
        request=request,
        audit_action="care_file.access.list",
    )
    grants = list(
        (
            await db.execute(
                select(CareFileAccessGrant)
                .where(CareFileAccessGrant.care_file_id == care_file_id)
                .order_by(CareFileAccessGrant.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    await db.commit()
    return [_serialize_grant(g) for g in grants]


@router.post(
    "/{care_file_id}/access",
    response_model=AccessGrantOut,
    status_code=status.HTTP_201_CREATED,
    summary="Explicitly grant a verified caregiver time-limited access to a care file",
)
async def grant_care_file_access(
    care_file_id: uuid.UUID,
    payload: AccessGrantCreate,
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
) -> AccessGrantOut:
    await assert_care_file_access(
        db,
        user=current_user,
        care_file_id=care_file_id,
        mode="write_family",
        request=request,
        audit_action="care_file.access.grant",
    )
    caregiver = await db.get(CaregiverProfile, payload.caregiver_id)
    if caregiver is None or caregiver.verification_status != "verified":
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="caregiver_must_be_verified",
            message="Access can only be granted to an admin-verified caregiver.",
            message_ar="يمكن منح الصلاحية لمقدم رعاية موثق فقط.",
        )

    starts_at = payload.starts_at or datetime.now(UTC)
    if payload.expires_at <= starts_at:
        raise AppError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="invalid_access_window",
            message="expires_at must be later than starts_at.",
            message_ar="يجب أن يكون وقت انتهاء الصلاحية لاحقًا لوقت البدء.",
        )

    grant = CareFileAccessGrant(
        care_file_id=care_file_id,
        caregiver_id=caregiver.id,
        granted_by_user_id=current_user.id,
        starts_at=starts_at,
        expires_at=payload.expires_at,
    )
    db.add(grant)
    await db.flush()

    await notify_user(
        db,
        user_id=caregiver.user_id,
        notification_type="care_file_access_granted",
        title_en="Care File Access Authorised",
        title_ar="تم منح صلاحية الوصول إلى ملف الرعاية",
        body_en="A family has granted you time-limited access to a care file.",
        body_ar="قامت الأسرة بمنحك صلاحية محددة المدة للوصول إلى ملف رعاية.",
        entity_type="care_file",
        entity_id=care_file_id,
    )
    await db.commit()
    await db.refresh(grant)
    return _serialize_grant(grant)


@router.post(
    "/{care_file_id}/access/{grant_id}/revoke",
    response_model=AccessGrantOut,
    summary="Immediately revoke a caregiver's access to a care file",
)
async def revoke_care_file_access(
    care_file_id: uuid.UUID,
    grant_id: uuid.UUID,
    payload: AccessRevokeRequest,
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
) -> AccessGrantOut:
    await assert_care_file_access(
        db,
        user=current_user,
        care_file_id=care_file_id,
        mode="write_family",
        request=request,
        audit_action="care_file.access.revoke",
    )
    grant = await db.get(CareFileAccessGrant, grant_id)
    if grant is None or grant.care_file_id != care_file_id:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="access_grant_not_found",
            message="Access grant not found.",
            message_ar="إذن الوصول غير موجود.",
        )

    grant.revoked_at = datetime.now(UTC)
    grant.revoked_by_user_id = current_user.id
    grant.revoke_reason = payload.reason or "revoked_by_family"

    caregiver = await db.get(CaregiverProfile, grant.caregiver_id)
    if caregiver is not None:
        await notify_user(
            db,
            user_id=caregiver.user_id,
            notification_type="care_file_access_revoked",
            title_en="Care File Access Revoked",
            title_ar="تم إلغاء صلاحية الوصول إلى ملف الرعاية",
            body_en="The family has revoked your access to the care file.",
            body_ar="قامت الأسرة بإلغاء صلاحية وصولك إلى ملف الرعاية.",
            entity_type="care_file",
            entity_id=care_file_id,
        )

    await db.commit()
    await db.refresh(grant)
    return _serialize_grant(grant)
