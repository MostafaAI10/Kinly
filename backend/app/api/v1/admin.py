"""Platform Administrator Console: Caregiver Verification, Moderation, Platform KPIs, and ML Monitoring."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Query, Request, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import selectinload

from app.api.deps import AdminUser, DBSession
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.storage import get_storage_service
from app.db.models.care_history import Rating, VisitNote
from app.db.models.caregiver import CaregiverProfile, VerificationDocument
from app.db.models.governance import AuditLog, MLInvocationLog, ModerationReport
from app.db.models.marketplace import Booking, CareRequest
from app.db.models.user import RefreshToken, User
from app.schemas.auth import UserOut
from app.schemas.caregiver import (
    AdminSignedUrlResponse,
    AdminVerificationDecisionRequest,
    AdminVerificationSubmissionOut,
    VerificationDocumentOut,
)
from app.schemas.common import PaginatedResponse
from app.schemas.communication import (
    AuditLogOut,
    ModerationReportOut,
    ModerationReportUpdate,
    UserSuspensionRequest,
)
from app.services.audit_service import record_audit
from app.services.notification_service import notify_user

router = APIRouter(prefix="/admin", tags=["Admin Console"])


@router.get(
    "/verifications",
    response_model=list[AdminVerificationSubmissionOut],
    summary="List caregiver verification submissions for manual admin review (Section 9.1)",
)
async def list_verifications(
    admin_user: AdminUser,
    db: DBSession,
    status_filter: str | None = Query(default="pending", alias="status"),
) -> list[AdminVerificationSubmissionOut]:
    stmt = (
        select(CaregiverProfile)
        .options(
            selectinload(CaregiverProfile.user),
            selectinload(CaregiverProfile.verification_documents),
        )
        .order_by(CaregiverProfile.updated_at.desc())
    )
    if status_filter and status_filter != "all":
        stmt = stmt.where(CaregiverProfile.verification_status == status_filter)

    profiles = list((await db.execute(stmt)).scalars().all())
    return [
        AdminVerificationSubmissionOut(
            caregiver_id=p.id,
            user_id=p.user_id,
            full_name=p.user.full_name,
            email=p.user.email,
            area=p.area,
            governorate=p.governorate,
            experience_years=p.experience_years,
            verification_status=p.verification_status,
            verification_rejection_reason=p.verification_rejection_reason,
            documents=[VerificationDocumentOut.model_validate(d) for d in p.verification_documents],
        )
        for p in profiles
    ]


@router.get(
    "/verifications/documents/{document_id}/signed-url",
    response_model=AdminSignedUrlResponse,
    summary="Generate short-lived signed URL for private verification ID image (Admin only, audited)",
)
async def get_verification_document_signed_url(
    document_id: uuid.UUID,
    request: Request,
    admin_user: AdminUser,
    db: DBSession,
) -> AdminSignedUrlResponse:
    doc = await db.get(VerificationDocument, document_id)
    if doc is None:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="document_not_found",
            message="Verification document not found.",
        )
    if not doc.storage_key or doc.purged_at is not None:
        raise AppError(
            status_code=status.HTTP_410_GONE,
            code="document_purged_per_retention_policy",
            message="Document image has been deleted in accordance with the verification retention policy.",
            message_ar="تم حذف صورة المستند وفقًا لسياسة الاحتفاظ بالبيانات بعد اتخاذ القرار النهائي.",
        )

    storage = get_storage_service()
    signed_url, ttl = await storage.generate_admin_presigned_url(doc.storage_key)

    await record_audit(
        db,
        action="verification_document.signed_url_issued",
        resource_type="verification_document",
        resource_id=doc.id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role,
        request=request,
        metadata={"caregiver_id": str(doc.caregiver_id), "document_type": doc.document_type, "ttl_seconds": ttl},
    )
    await db.commit()
    return AdminSignedUrlResponse(
        document_id=doc.id,
        document_type=doc.document_type,
        signed_url=signed_url,
        expires_in_seconds=ttl,
    )


@router.post(
    "/verifications/{caregiver_id}/decision",
    response_model=AdminVerificationSubmissionOut,
    summary="Approve, reject, or request resubmission for a caregiver (enforces Section 11.2 retention purge)",
)
async def decide_verification(
    caregiver_id: uuid.UUID,
    payload: AdminVerificationDecisionRequest,
    request: Request,
    admin_user: AdminUser,
    db: DBSession,
) -> AdminVerificationSubmissionOut:
    if payload.decision in ("reject", "resubmit") and not (payload.reason and payload.reason.strip()):
        raise AppError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="reason_required",
            message="A clear reason is required when rejecting or requesting resubmission.",
            message_ar="يجب ذكر السبب بوضوح عند الرفض أو طلب إعادة الرفع.",
        )

    stmt = (
        select(CaregiverProfile)
        .options(
            selectinload(CaregiverProfile.user),
            selectinload(CaregiverProfile.verification_documents),
        )
        .where(CaregiverProfile.id == caregiver_id)
    )
    profile = (await db.execute(stmt)).scalar_one_or_none()
    if profile is None:
        raise AppError(status_code=status.HTTP_404_NOT_FOUND, code="caregiver_not_found", message="Caregiver not found.")

    now = datetime.now(UTC)
    settings = get_settings()
    storage = get_storage_service()

    status_map = {
        "approve": ("verified", "approved"),
        "reject": ("rejected", "rejected"),
        "resubmit": ("resubmission_required", "resubmission_required"),
    }
    cg_status, doc_status = status_map[payload.decision]
    profile.verification_status = cg_status
    profile.verification_rejection_reason = payload.reason.strip() if payload.reason else None
    if payload.decision == "approve":
        profile.verified_at = now

    purged_count = 0
    should_purge = (
        payload.decision in ("approve", "reject")
        and settings.retention_delete_verification_docs_on_final_decision
    )
    for doc in profile.verification_documents:
        doc.status = doc_status
        doc.reviewer_id = admin_user.id
        doc.review_reason = payload.reason.strip() if payload.reason else None
        doc.reviewed_at = now
        if should_purge and doc.storage_key:
            deleted = await storage.delete_object(doc.storage_key)
            if deleted:
                doc.storage_key = None
                doc.purged_at = now
                purged_count += 1

    notif_copy = {
        "approve": (
            "Verification Approved — Verified Badge Active",
            "تم قبول توثيق حسابك — شارة التوثيق مفعّلة",
            "Your Nursing Syndicate ID and National ID were verified. You now appear in family search and can receive care requests.",
            "تم توثيق بطاقة نقابة التمريض والرقم القومي بنجاح. يظهر ملفك الآن للعائلات ويمكنك استلام طلبات الرعاية.",
        ),
        "reject": (
            "Verification Rejected",
            "تم رفض طلب التوثيق",
            f"Your verification submission was rejected. Reason: {payload.reason}",
            f"تم رفض طلب التوثيق الخاص بك. السبب: {payload.reason}",
        ),
        "resubmit": (
            "Verification Resubmission Requested",
            "مطلوب إعادة رفع مستندات التوثيق",
            f"Please upload clearer verification images. Note: {payload.reason}",
            f"يُرجى إعادة رفع صور واضحة لمستندات التوثيق. الملاحظة: {payload.reason}",
        ),
    }
    t_en, t_ar, b_en, b_ar = notif_copy[payload.decision]
    await notify_user(
        db,
        user_id=profile.user_id,
        notification_type=f"verification_{payload.decision}",
        title_en=t_en,
        title_ar=t_ar,
        body_en=b_en,
        body_ar=b_ar,
        entity_type="caregiver_profile",
        entity_id=profile.id,
    )

    await record_audit(
        db,
        action=f"verification.{payload.decision}",
        resource_type="caregiver_profile",
        resource_id=profile.id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role,
        request=request,
        metadata={"decision": payload.decision, "documents_purged": purged_count},
    )
    await db.commit()
    await db.refresh(profile)

    return AdminVerificationSubmissionOut(
        caregiver_id=profile.id,
        user_id=profile.user_id,
        full_name=profile.user.full_name,
        email=profile.user.email,
        area=profile.area,
        governorate=profile.governorate,
        experience_years=profile.experience_years,
        verification_status=profile.verification_status,
        verification_rejection_reason=profile.verification_rejection_reason,
        documents=[VerificationDocumentOut.model_validate(d) for d in profile.verification_documents],
    )


# --- Moderation Reports & Account Suspension (Section 4.4) ---
@router.get("/reports", response_model=list[ModerationReportOut], summary="List moderation reports")
async def list_moderation_reports(
    admin_user: AdminUser,
    db: DBSession,
    status_filter: str | None = Query(default=None, alias="status"),
) -> list[ModerationReportOut]:
    stmt = select(ModerationReport).order_by(ModerationReport.created_at.desc())
    if status_filter:
        stmt = stmt.where(ModerationReport.status == status_filter)
    rows = list((await db.execute(stmt)).scalars().all())
    return [ModerationReportOut.model_validate(r) for r in rows]


@router.patch("/reports/{report_id}", response_model=ModerationReportOut, summary="Resolve or update a moderation report")
async def update_moderation_report(
    report_id: uuid.UUID,
    payload: ModerationReportUpdate,
    request: Request,
    admin_user: AdminUser,
    db: DBSession,
) -> ModerationReportOut:
    report = await db.get(ModerationReport, report_id)
    if report is None:
        raise AppError(status_code=status.HTTP_404_NOT_FOUND, code="report_not_found", message="Report not found.")
    report.status = payload.status
    report.resolution_notes = payload.resolution_notes
    if payload.status in ("resolved", "dismissed"):
        report.resolved_by_user_id = admin_user.id
        report.resolved_at = datetime.now(UTC)

    await record_audit(
        db,
        action="moderation_report.update",
        resource_type="moderation_report",
        resource_id=report.id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role,
        request=request,
        metadata={"status": payload.status},
    )
    await db.commit()
    await db.refresh(report)
    return ModerationReportOut.model_validate(report)


@router.post("/users/{user_id}/suspend", response_model=UserOut, summary="Suspend an account and revoke sessions")
async def suspend_user(
    user_id: uuid.UUID,
    payload: UserSuspensionRequest,
    request: Request,
    admin_user: AdminUser,
    db: DBSession,
) -> UserOut:
    user = await db.get(User, user_id)
    if user is None:
        raise AppError(status_code=status.HTTP_404_NOT_FOUND, code="user_not_found", message="User not found.")
    if user.role == "admin":
        raise AppError(status_code=status.HTTP_400_BAD_REQUEST, code="cannot_suspend_admin", message="Cannot suspend admin accounts.")

    now = datetime.now(UTC)
    user.is_suspended = True
    user.suspension_reason = payload.reason.strip()
    user.suspended_at = now

    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await record_audit(
        db,
        action="user.suspend",
        resource_type="user",
        resource_id=user.id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role,
        request=request,
        metadata={"reason": payload.reason.strip()[:200]},
    )
    await db.commit()
    await db.refresh(user)
    return UserOut.model_validate(user)


@router.post("/users/{user_id}/unsuspend", response_model=UserOut, summary="Restore a suspended account")
async def unsuspend_user(
    user_id: uuid.UUID,
    request: Request,
    admin_user: AdminUser,
    db: DBSession,
) -> UserOut:
    user = await db.get(User, user_id)
    if user is None:
        raise AppError(status_code=status.HTTP_404_NOT_FOUND, code="user_not_found", message="User not found.")
    user.is_suspended = False
    user.suspension_reason = None
    user.suspended_at = None
    await record_audit(
        db,
        action="user.unsuspend",
        resource_type="user",
        resource_id=user.id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role,
        request=request,
    )
    await db.commit()
    await db.refresh(user)
    return UserOut.model_validate(user)


# --- Platform Statistics & ML Monitoring (Section 4.4 & 8.3 — aggregate KPIs only, ZERO PHI) ---
@router.get("/stats", summary="Aggregate platform statistics (never exposes individual care records)")
async def get_platform_stats(admin_user: AdminUser, db: DBSession) -> dict:
    users_by_role = dict(
        (await db.execute(select(User.role, func.count(User.id)).group_by(User.role))).all()
    )
    caregivers_by_verif = dict(
        (
            await db.execute(
                select(CaregiverProfile.verification_status, func.count(CaregiverProfile.id)).group_by(
                    CaregiverProfile.verification_status
                )
            )
        ).all()
    )
    requests_by_status = dict(
        (
            await db.execute(
                select(CareRequest.status, func.count(CareRequest.id)).group_by(CareRequest.status)
            )
        ).all()
    )
    bookings_by_status = dict(
        (
            await db.execute(
                select(Booking.status, func.count(Booking.id)).group_by(Booking.status)
            )
        ).all()
    )
    total_visits = int((await db.execute(select(func.count(VisitNote.id)))).scalar_one())
    avg_rating = (await db.execute(select(func.avg(Rating.score)))).scalar_one_or_none()
    open_reports = int(
        (
            await db.execute(
                select(func.count(ModerationReport.id)).where(ModerationReport.status == "open")
            )
        ).scalar_one()
    )

    return {
        "users_by_role": users_by_role,
        "caregivers_by_verification_status": caregivers_by_verif,
        "requests_by_status": requests_by_status,
        "bookings_by_status": bookings_by_status,
        "total_visits_logged": total_visits,
        "average_platform_rating": round(float(avg_rating), 2) if avg_rating is not None else None,
        "open_moderation_reports": open_reports,
        "generated_at": datetime.now(UTC).isoformat(),
    }


@router.get(
    "/ml-monitoring",
    summary="ML/AI operational telemetry: latency percentiles, fallback rates, and handoff validation failures",
)
async def get_ml_monitoring(admin_user: AdminUser, db: DBSession) -> dict:
    logs = list(
        (
            await db.execute(
                select(MLInvocationLog).order_by(MLInvocationLog.created_at.desc()).limit(2000)
            )
        )
        .scalars()
        .all()
    )

    by_feature: dict[str, list[MLInvocationLog]] = {"matching": [], "handoff": [], "fee": []}
    for log in logs:
        by_feature.setdefault(log.feature, []).append(log)

    def _percentile(sorted_vals: list[float], pct: float) -> float | None:
        if not sorted_vals:
            return None
        idx = min(len(sorted_vals) - 1, max(0, int(round((pct / 100.0) * (len(sorted_vals) - 1)))))
        return round(sorted_vals[idx], 2)

    summary = {}
    for feature, rows in by_feature.items():
        latencies = sorted(r.latency_ms for r in rows)
        total = len(rows)
        val_failures = sum(1 for r in rows if r.validation_failed)
        external_learned_count = sum(1 for r in rows if r.source_mode == "external_service")
        external_rule_count = sum(1 for r in rows if r.source_mode == "external_rule_fallback")
        fallback_count = sum(1 for r in rows if r.source_mode == "baseline_fallback")
        error_count = sum(1 for r in rows if not r.success)
        summary[feature] = {
            "total_invocations": total,
            "external_learned_count": external_learned_count,
            "external_rule_fallback_count": external_rule_count,
            "baseline_fallback_count": fallback_count,
            "latency_ms_p50": _percentile(latencies, 50),
            "latency_ms_p95": _percentile(latencies, 95),
            "latency_ms_p99": _percentile(latencies, 99),
            "validation_failure_count": val_failures,
            "validation_failure_rate": round(val_failures / total, 4) if total else 0.0,
            "fallback_rate": round((fallback_count + external_rule_count) / total, 4) if total else 0.0,
            "error_rate": round(error_count / total, 4) if total else 0.0,
        }

    return {"features": summary, "sample_window_size": len(logs)}


@router.get(
    "/audit-logs",
    response_model=PaginatedResponse[AuditLogOut],
    summary="Query immutable security & care-file access audit logs",
)
async def list_audit_logs(
    admin_user: AdminUser,
    db: DBSession,
    action: str | None = Query(default=None),
    resource_type: str | None = Query(default=None),
    outcome: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> PaginatedResponse[AuditLogOut]:
    stmt = select(AuditLog)
    count_stmt = select(func.count(AuditLog.id))
    if action:
        stmt = stmt.where(AuditLog.action == action)
        count_stmt = count_stmt.where(AuditLog.action == action)
    if resource_type:
        stmt = stmt.where(AuditLog.resource_type == resource_type)
        count_stmt = count_stmt.where(AuditLog.resource_type == resource_type)
    if outcome:
        stmt = stmt.where(AuditLog.outcome == outcome)
        count_stmt = count_stmt.where(AuditLog.outcome == outcome)

    total = int((await db.execute(count_stmt)).scalar_one())
    rows = list(
        (await db.execute(stmt.order_by(AuditLog.created_at.desc()).limit(limit).offset(offset)))
        .scalars()
        .all()
    )
    return PaginatedResponse(
        items=[AuditLogOut.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )
