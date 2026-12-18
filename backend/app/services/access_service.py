"""Strict RBAC + Case-Based + Time-Limited Access Control (Section 4.5 & Section 11.1)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import Request, status
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.db.models.care_file import CareFile, CareFileAccessGrant
from app.db.models.caregiver import CaregiverProfile
from app.db.models.marketplace import Booking
from app.db.models.user import User
from app.services.audit_service import record_audit

AccessMode = Literal["read", "write_family", "write_visit", "handoff_read", "handoff_generate"]


async def get_active_caregiver_grant(
    db: AsyncSession,
    *,
    care_file_id: uuid.UUID,
    caregiver_id: uuid.UUID,
    now: datetime | None = None,
) -> CareFileAccessGrant | None:
    """Return an active, non-revoked, within-window access grant (and valid booking if bound)."""
    current = now or datetime.now(UTC)
    stmt = (
        select(CareFileAccessGrant)
        .where(
            and_(
                CareFileAccessGrant.care_file_id == care_file_id,
                CareFileAccessGrant.caregiver_id == caregiver_id,
                CareFileAccessGrant.revoked_at.is_(None),
                CareFileAccessGrant.starts_at <= current,
                CareFileAccessGrant.expires_at >= current,
            )
        )
        .order_by(CareFileAccessGrant.expires_at.desc())
    )
    grants = list((await db.execute(stmt)).scalars().all())
    for grant in grants:
        if grant.booking_id is None:
            return grant
        booking = await db.get(Booking, grant.booking_id)
        if booking is not None and booking.status in ("confirmed", "in_progress"):
            return grant
    return None


async def assert_care_file_access(
    db: AsyncSession,
    *,
    user: User,
    care_file_id: uuid.UUID,
    mode: AccessMode,
    request: Request | None = None,
    audit_action: str | None = None,
) -> tuple[CareFile, CaregiverProfile | None]:
    """Enforce Section 4.5 Access Matrix and write an audit trail entry for every attempt.

    Matrix enforced:
    - Admin: NO access by default to care files, medications, visit notes, or handoff summaries.
    - Family: Full access to OWN care files; Read access to visit notes & handoff summaries.
    - Caregiver: Read care file/meds, Read+Write visit notes, Generate+Read handoff ONLY if
      verified AND holding an active, non-expired, non-revoked grant for the case.
    """
    action_name = audit_action or f"care_file.{mode}"

    # Section 4.5: Admin has NO default access to health/care records or handoffs
    if user.role == "admin":
        await record_audit(
            db,
            action=action_name,
            resource_type="care_file",
            resource_id=care_file_id,
            actor_user_id=user.id,
            actor_role=user.role,
            outcome="denied",
            request=request,
            metadata={"reason": "admin_no_default_care_file_access"},
        )
        await db.commit()
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="admin_care_file_restricted",
            message="Platform administrators do not have default access to patient care files, visit notes, or handoff summaries.",
            message_ar="لا يمتلك مديرو المنصة صلاحية افتراضية للوصول إلى ملفات الرعاية أو ملاحظات الزيارات أو ملخصات التسليم.",
        )

    care_file = await db.get(CareFile, care_file_id)
    if care_file is None or care_file.is_archived:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="care_file_not_found",
            message="Care file not found.",
            message_ar="ملف الرعاية غير موجود.",
        )

    if user.role == "family":
        if care_file.family_id != user.id:
            await record_audit(
                db,
                action=action_name,
                resource_type="care_file",
                resource_id=care_file_id,
                actor_user_id=user.id,
                actor_role=user.role,
                outcome="denied",
                request=request,
                metadata={"reason": "not_care_file_owner"},
            )
            await db.commit()
            raise AppError(
                status_code=status.HTTP_403_FORBIDDEN,
                code="care_file_forbidden",
                message="You do not have permission to access this care file.",
                message_ar="ليس لديك صلاحية الوصول إلى ملف الرعاية هذا.",
            )
        if mode == "write_visit":
            raise AppError(
                status_code=status.HTTP_403_FORBIDDEN,
                code="caregiver_only_visit_logging",
                message="Only an authorised caregiver assigned to the booking can log visits.",
                message_ar="فقط مقدم الرعاية المصرح له في الحجز يمكنه تسجيل الزيارات.",
            )
        await record_audit(
            db,
            action=action_name,
            resource_type="care_file",
            resource_id=care_file_id,
            actor_user_id=user.id,
            actor_role=user.role,
            outcome="allowed",
            request=request,
            metadata={"access_basis": "family_owner"},
        )
        return care_file, None

    if user.role == "caregiver":
        if mode == "write_family":
            await record_audit(
                db,
                action=action_name,
                resource_type="care_file",
                resource_id=care_file_id,
                actor_user_id=user.id,
                actor_role=user.role,
                outcome="denied",
                request=request,
                metadata={"reason": "caregiver_cannot_modify_care_file"},
            )
            await db.commit()
            raise AppError(
                status_code=status.HTTP_403_FORBIDDEN,
                code="family_only_care_file_edit",
                message="Caregivers have read-only access to care files and medication schedules.",
                message_ar="يمتلك مقدمو الرعاية صلاحية القراءة فقط لملفات الرعاية وجداول الأدوية.",
            )

        cg_stmt = select(CaregiverProfile).where(CaregiverProfile.user_id == user.id)
        caregiver = (await db.execute(cg_stmt)).scalar_one_or_none()
        if caregiver is None or caregiver.verification_status != "verified":
            await record_audit(
                db,
                action=action_name,
                resource_type="care_file",
                resource_id=care_file_id,
                actor_user_id=user.id,
                actor_role=user.role,
                outcome="denied",
                request=request,
                metadata={"reason": "caregiver_not_verified"},
            )
            await db.commit()
            raise AppError(
                status_code=status.HTTP_403_FORBIDDEN,
                code="caregiver_not_verified",
                message="Only verified caregivers can access authorised care files.",
                message_ar="فقط مقدمو الرعاية الموثقون يمكنهم الوصول إلى ملفات الرعاية المصرح بها.",
            )

        grant = await get_active_caregiver_grant(
            db,
            care_file_id=care_file_id,
            caregiver_id=caregiver.id,
        )
        if grant is None:
            await record_audit(
                db,
                action=action_name,
                resource_type="care_file",
                resource_id=care_file_id,
                actor_user_id=user.id,
                actor_role=user.role,
                outcome="denied",
                request=request,
                metadata={"reason": "no_active_case_authorization"},
            )
            await db.commit()
            raise AppError(
                status_code=status.HTTP_403_FORBIDDEN,
                code="care_file_access_expired_or_unauthorized",
                message="Your access to this care file is not authorised, has been revoked, or has expired.",
                message_ar="صلاحية وصولك إلى ملف الرعاية غير متاحة أو تم إلغاؤها أو انتهت مدتها.",
            )

        await record_audit(
            db,
            action=action_name,
            resource_type="care_file",
            resource_id=care_file_id,
            actor_user_id=user.id,
            actor_role=user.role,
            outcome="allowed",
            request=request,
            metadata={"access_basis": "active_grant", "grant_id": str(grant.id)},
        )
        return care_file, caregiver

    raise AppError(
        status_code=status.HTTP_403_FORBIDDEN,
        code="forbidden",
        message="Access denied.",
        message_ar="تم رفض الوصول.",
    )
