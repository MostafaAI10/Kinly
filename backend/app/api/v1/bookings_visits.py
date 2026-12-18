"""Bookings lifecycle, visit logging, chronological care history timeline, and post-case ratings."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import APIRouter, Query, Request, status
from sqlalchemy import func, select, update

from app.api.deps import CurrentUser, DBSession, FamilyUser
from app.core.exceptions import AppError
from app.core.i18n import RED_FLAG_DISCLAIMER
from app.db.models.care_file import CareFileAccessGrant, Medication
from app.db.models.care_history import HandoffSummary, Rating, VisitNote
from app.db.models.caregiver import CaregiverProfile
from app.db.models.marketplace import Booking
from app.schemas.care_history import (
    CareHistoryResponse,
    CareHistoryTimelineItem,
    RatingCreate,
    RatingOut,
    VisitNoteCreate,
    VisitNoteOut,
)
from app.schemas.marketplace import BookingCancelRequest, BookingOut
from app.services.access_service import assert_care_file_access
from app.services.audit_service import record_audit
from app.services.notification_service import notify_user
from app.services.red_flag_service import detect_visit_red_flags

router = APIRouter(tags=["Bookings, Visits & Care History"])


async def _get_accessible_booking(
    db: DBSession,
    *,
    booking_id: uuid.UUID,
    current_user: CurrentUser,
) -> tuple[Booking, CaregiverProfile | None]:
    booking = await db.get(Booking, booking_id)
    if booking is None:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="booking_not_found",
            message="Booking not found.",
            message_ar="الحجز غير موجود.",
        )

    if current_user.role == "family":
        if booking.family_id != current_user.id:
            raise AppError(status_code=status.HTTP_403_FORBIDDEN, code="forbidden", message="Not your booking.")
        return booking, None

    if current_user.role == "caregiver":
        cg = (
            await db.execute(select(CaregiverProfile).where(CaregiverProfile.user_id == current_user.id))
        ).scalar_one_or_none()
        if cg is None or booking.caregiver_id != cg.id:
            raise AppError(status_code=status.HTTP_403_FORBIDDEN, code="forbidden", message="Not your booking.")
        return booking, cg

    return booking, None


@router.get("/bookings", response_model=list[BookingOut], summary="List bookings for the authenticated user")
async def list_bookings(
    current_user: CurrentUser,
    db: DBSession,
    status_filter: str | None = Query(default=None, alias="status"),
) -> list[BookingOut]:
    stmt = select(Booking)
    if current_user.role == "family":
        stmt = stmt.where(Booking.family_id == current_user.id)
    elif current_user.role == "caregiver":
        cg = (
            await db.execute(select(CaregiverProfile).where(CaregiverProfile.user_id == current_user.id))
        ).scalar_one_or_none()
        if cg is None:
            return []
        stmt = stmt.where(Booking.caregiver_id == cg.id)

    if status_filter:
        stmt = stmt.where(Booking.status == status_filter)

    rows = list((await db.execute(stmt.order_by(Booking.created_at.desc()))).scalars().all())
    return [BookingOut.model_validate(b) for b in rows]


@router.get("/bookings/{booking_id}", response_model=BookingOut, summary="Get booking details")
async def get_booking(
    booking_id: uuid.UUID,
    current_user: CurrentUser,
    db: DBSession,
) -> BookingOut:
    booking, _ = await _get_accessible_booking(db, booking_id=booking_id, current_user=current_user)
    return BookingOut.model_validate(booking)


@router.post("/bookings/{booking_id}/start", response_model=BookingOut, summary="Mark booking in_progress")
async def start_booking(
    booking_id: uuid.UUID,
    current_user: CurrentUser,
    db: DBSession,
) -> BookingOut:
    booking, _ = await _get_accessible_booking(db, booking_id=booking_id, current_user=current_user)
    if booking.status != "confirmed":
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="invalid_booking_transition",
            message="Only confirmed bookings can be started.",
            message_ar="يمكن بدء الحجوزات المؤكدة فقط.",
        )
    booking.status = "in_progress"
    await db.commit()
    await db.refresh(booking)
    return BookingOut.model_validate(booking)


@router.post(
    "/bookings/{booking_id}/complete",
    response_model=BookingOut,
    summary="Complete booking and automatically expire caregiver care-file access (Section 9.4 #4)",
)
async def complete_booking(
    booking_id: uuid.UUID,
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
) -> BookingOut:
    booking, _ = await _get_accessible_booking(db, booking_id=booking_id, current_user=current_user)
    if booking.status not in ("confirmed", "in_progress"):
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="invalid_booking_transition",
            message="Booking cannot be completed from its current status.",
            message_ar="لا يمكن إتمام الحجز من حالته الحالية.",
        )

    now = datetime.now(UTC)
    booking.status = "completed"
    booking.completed_at = now

    # Section 9.4 #4: When the booking ends, caregiver access expires automatically!
    await db.execute(
        update(CareFileAccessGrant)
        .where(
            CareFileAccessGrant.booking_id == booking.id,
            CareFileAccessGrant.revoked_at.is_(None),
        )
        .values(
            expires_at=now,
            revoked_at=now,
            revoked_by_user_id=current_user.id,
            revoke_reason="booking_completed_auto_expiry",
        )
    )

    cg = await db.get(CaregiverProfile, booking.caregiver_id)
    if cg is not None:
        cg.past_case_count += 1

    await notify_user(
        db,
        user_id=booking.family_id,
        notification_type="booking_completed",
        title_en="Booking Completed — Rate Your Caregiver",
        title_ar="اكتمل الحجز — قيّم مقدم الرعاية",
        body_en="The booking has been marked completed and caregiver care-file access has expired. You can now submit a review.",
        body_ar="تم إتمام الحجز وانتهت صلاحية وصول مقدم الرعاية لملف الرعاية تلقائيًا. يمكنك الآن إضافة تقييم.",
        entity_type="booking",
        entity_id=booking.id,
    )
    await record_audit(
        db,
        action="booking.complete_and_expire_access",
        resource_type="booking",
        resource_id=booking.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role,
        request=request,
        metadata={"care_file_id": str(booking.care_file_id)},
    )
    await db.commit()
    await db.refresh(booking)
    return BookingOut.model_validate(booking)


@router.post(
    "/bookings/{booking_id}/cancel",
    response_model=BookingOut,
    summary="Cancel booking and immediately revoke caregiver care-file access",
)
async def cancel_booking(
    booking_id: uuid.UUID,
    payload: BookingCancelRequest,
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
) -> BookingOut:
    booking, _ = await _get_accessible_booking(db, booking_id=booking_id, current_user=current_user)
    if booking.status not in ("confirmed", "in_progress"):
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="invalid_booking_transition",
            message="Booking cannot be cancelled from its current status.",
            message_ar="لا يمكن إلغاء الحجز من حالته الحالية.",
        )

    now = datetime.now(UTC)
    booking.status = "cancelled"
    booking.cancelled_at = now
    booking.cancellation_reason = payload.reason

    await db.execute(
        update(CareFileAccessGrant)
        .where(
            CareFileAccessGrant.booking_id == booking.id,
            CareFileAccessGrant.revoked_at.is_(None),
        )
        .values(
            revoked_at=now,
            revoked_by_user_id=current_user.id,
            revoke_reason="booking_cancelled",
        )
    )
    await record_audit(
        db,
        action="booking.cancel_and_revoke_access",
        resource_type="booking",
        resource_id=booking.id,
        actor_user_id=current_user.id,
        actor_role=current_user.role,
        request=request,
    )
    await db.commit()
    await db.refresh(booking)
    return BookingOut.model_validate(booking)


# --- Visit Logging (Section 4.2, 4.5, 9.4) ---
@router.post(
    "/bookings/{booking_id}/visits",
    response_model=VisitNoteOut,
    status_code=status.HTTP_201_CREATED,
    summary="Log a visit update (authorised assigned caregiver only; updates care history timeline)",
)
async def log_visit(
    booking_id: uuid.UUID,
    payload: VisitNoteCreate,
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
) -> VisitNoteOut:
    booking = await db.get(Booking, booking_id)
    if booking is None:
        raise AppError(status_code=status.HTTP_404_NOT_FOUND, code="booking_not_found", message="Booking not found.")

    # Enforce strict RBAC + active time-limited grant check (Admin & unauthorized caregivers -> 403!)
    care_file, caregiver = await assert_care_file_access(
        db,
        user=current_user,
        care_file_id=booking.care_file_id,
        mode="write_visit",
        request=request,
        audit_action="visit_note.create",
    )
    assert caregiver is not None

    if booking.caregiver_id != caregiver.id:
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="not_assigned_caregiver",
            message="You are not the caregiver assigned to this booking.",
            message_ar="أنت لست مقدم الرعاية المعيّن لهذا الحجز.",
        )

    if booking.status not in ("confirmed", "in_progress"):
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="booking_not_active",
            message="Visits can only be logged for confirmed or in-progress bookings.",
            message_ar="يمكن تسجيل الزيارات للحجوزات النشطة فقط.",
        )

    vitals_dict = payload.vitals.model_dump(exclude_none=True) if payload.vitals else None
    meds_given_list = [m.model_dump(mode="json") for m in payload.medications_given]
    red_flags, urgency = detect_visit_red_flags(payload.free_text, vitals=vitals_dict)

    visit = VisitNote(
        care_file_id=care_file.id,
        booking_id=booking.id,
        caregiver_id=caregiver.id,
        visited_at=payload.visited_at or datetime.now(UTC),
        event_type=payload.event_type,
        status_tag=payload.status_tag,
        language=payload.language,
        free_text=payload.free_text.strip(),
        tasks_completed=payload.tasks_completed,
        medications_given=meds_given_list,
        vitals=vitals_dict,
        red_flags=red_flags,
        urgency_level=urgency,
    )
    db.add(visit)
    await db.flush()

    if booking.status == "confirmed":
        booking.status = "in_progress"

    await notify_user(
        db,
        user_id=booking.family_id,
        notification_type="visit_logged" if not red_flags else "visit_logged_attention",
        title_en="New Visit Update Logged" if not red_flags else "Visit Logged — Notable Item Flagged",
        title_ar="تم تسجيل تحديث زيارة جديدة" if not red_flags else "تم تسجيل زيارة — ملاحظة تستدعي الانتباه",
        body_en="Your caregiver logged a new visit entry in the shared care history.",
        body_ar="قام مقدم الرعاية بتسجيل تحديث زيارة جديد في سجل الرعاية المشترك.",
        entity_type="visit_note",
        entity_id=visit.id,
    )

    await db.commit()
    await db.refresh(visit)
    out = VisitNoteOut.model_validate(visit)
    if red_flags:
        out.red_flag_disclaimer = RED_FLAG_DISCLAIMER[payload.language]
    return out


# --- Chronological Care History Timeline (Section 5.1 #5 & Section 10) ---
@router.get(
    "/care-files/{care_file_id}/history",
    response_model=CareHistoryResponse,
    summary="Retrieve chronological care-history timeline (family owner or authorised caregiver only)",
)
async def get_care_file_history(
    care_file_id: uuid.UUID,
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
    include_handoffs: bool = Query(default=True),
    limit: int = Query(default=50, ge=1, le=200),
) -> CareHistoryResponse:
    care_file, _ = await assert_care_file_access(
        db,
        user=current_user,
        care_file_id=care_file_id,
        mode="read",
        request=request,
        audit_action="care_file.history.read",
    )

    visits = list(
        (
            await db.execute(
                select(VisitNote)
                .where(VisitNote.care_file_id == care_file_id)
                .order_by(VisitNote.visited_at.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    meds = list(
        (
            await db.execute(
                select(Medication)
                .where(Medication.care_file_id == care_file_id)
                .order_by(Medication.updated_at.desc())
            )
        )
        .scalars()
        .all()
    )

    timeline: list[CareHistoryTimelineItem] = []
    for v in visits:
        timeline.append(
            CareHistoryTimelineItem(
                item_type="visit_note",
                item_id=v.id,
                external_ref=v.external_ref,
                occurred_at=v.visited_at,
                summary=v.free_text,
                details={
                    "booking_id": str(v.booking_id) if v.booking_id else None,
                    "caregiver_id": str(v.caregiver_id) if v.caregiver_id else None,
                    "event_type": v.event_type,
                    "status_tag": v.status_tag,
                    "language": v.language,
                    "tasks_completed": v.tasks_completed,
                    "medications_given": v.medications_given,
                    "vitals": v.vitals,
                    "red_flags": v.red_flags,
                    "urgency_level": v.urgency_level,
                },
            )
        )

    for m in meds:
        timeline.append(
            CareHistoryTimelineItem(
                item_type="medication",
                item_id=m.id,
                external_ref=m.external_ref,
                occurred_at=m.updated_at,
                summary=f"{m.name} ({m.dose}) — {m.schedule} [{m.status}]",
                details={
                    "name": m.name,
                    "dose": m.dose,
                    "schedule": m.schedule,
                    "status": m.status,
                    "notes": m.notes,
                },
            )
        )

    if include_handoffs:
        handoffs = list(
            (
                await db.execute(
                    select(HandoffSummary)
                    .where(HandoffSummary.care_file_id == care_file_id)
                    .order_by(HandoffSummary.created_at.desc())
                    .limit(10)
                )
            )
            .scalars()
            .all()
        )
        for h in handoffs:
            timeline.append(
                CareHistoryTimelineItem(
                    item_type="handoff_summary",
                    item_id=h.id,
                    occurred_at=h.created_at,
                    summary=f"Handoff summary ({h.language}, {len(h.source_note_ids)} sources)",
                    details={
                        "language": h.language,
                        "model_version": h.model_version,
                        "source_note_ids": h.source_note_ids,
                        "disclaimer": h.disclaimer,
                    },
                )
            )

    timeline.sort(key=lambda item: item.occurred_at, reverse=True)
    await db.commit()

    return CareHistoryResponse(
        care_file_id=care_file.id,
        patient_pseudonym=care_file.patient_pseudonym,
        total_visits=len(visits),
        total_items=len(timeline),
        timeline=timeline[:limit],
    )


# --- Ratings & Reviews (Section 5.1 #7 & 9.6) ---
@router.post(
    "/bookings/{booking_id}/rating",
    response_model=RatingOut,
    status_code=status.HTTP_201_CREATED,
    summary="Rate caregiver after a completed booking (family owner only, once per booking)",
)
async def create_booking_rating(
    booking_id: uuid.UUID,
    payload: RatingCreate,
    family_user: FamilyUser,
    db: DBSession,
) -> RatingOut:
    booking = await db.get(Booking, booking_id)
    if booking is None or booking.family_id != family_user.id:
        raise AppError(status_code=status.HTTP_404_NOT_FOUND, code="booking_not_found", message="Booking not found.")
    if booking.status != "completed":
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="booking_not_completed",
            message="Ratings can only be submitted after a booking is completed.",
            message_ar="يمكن إضافة التقييم فقط بعد إتمام الحجز.",
        )

    existing = (
        await db.execute(select(Rating).where(Rating.booking_id == booking_id))
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="booking_already_rated",
            message="This booking has already been rated.",
            message_ar="تم تقييم هذا الحجز مسبقًا.",
        )

    rating = Rating(
        booking_id=booking.id,
        family_id=family_user.id,
        caregiver_id=booking.caregiver_id,
        score=payload.score,
        comment=payload.comment,
    )
    db.add(rating)
    await db.flush()

    # Atomically recompute caregiver average rating & count
    stats = (
        await db.execute(
            select(func.avg(Rating.score), func.count(Rating.id)).where(
                Rating.caregiver_id == booking.caregiver_id
            )
        )
    ).one()
    cg = await db.get(CaregiverProfile, booking.caregiver_id)
    if cg is not None:
        cg.rating_avg = Decimal(str(round(float(stats[0] or 0.0), 2)))
        cg.rating_count = int(stats[1] or 0)
        await notify_user(
            db,
            user_id=cg.user_id,
            notification_type="rating_received",
            title_en=f"New {payload.score}/5 Review Received",
            title_ar=f"تم استلام تقييم جديد ({payload.score}/5)",
            body_en="A family rated your completed care booking.",
            body_ar="قامت الأسرة بتقييم حجز الرعاية المكتمل الخاص بك.",
            entity_type="rating",
            entity_id=rating.id,
        )

    await db.commit()
    await db.refresh(rating)
    return RatingOut.model_validate(rating)
