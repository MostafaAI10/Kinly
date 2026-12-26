"""Care requests, caregiver invitations, offers, and atomic offer acceptance into bookings."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, time, timedelta

from fastapi import APIRouter, Query, Request, status
from sqlalchemy import and_, func, or_, select, update

from app.api.deps import CurrentUser, DBSession, FamilyUser, VerifiedCaregiver
from app.core.exceptions import AppError
from app.core.vocabularies import resolve_area_metadata
from app.db.models.care_file import CareFile, CareFileAccessGrant
from app.db.models.caregiver import CaregiverProfile
from app.db.models.communication import Conversation
from app.db.models.governance import MatchFeedback
from app.db.models.marketplace import Booking, CareRequest, CareRequestInvitation, Offer
from app.schemas.common import PaginatedResponse
from app.schemas.marketplace import (
    BookingAcceptResponse,
    BookingOut,
    CareRequestCreate,
    CareRequestOut,
    CareRequestUpdate,
    InvitationCreate,
    InvitationOut,
    OfferCreate,
    OfferOut,
)
from app.services.audit_service import record_audit
from app.services.ml_fee_service import evaluate_offer_signal
from app.services.notification_service import notify_user

router = APIRouter(tags=["Requests, Invitations & Offers"])


@router.post(
    "/requests",
    response_model=CareRequestOut,
    status_code=status.HTTP_201_CREATED,
    summary="Publish a care request for one of the family's care files",
)
async def create_care_request(
    payload: CareRequestCreate,
    request: Request,
    family_user: FamilyUser,
    db: DBSession,
) -> CareRequestOut:
    care_file = await db.get(CareFile, payload.care_file_id)
    if care_file is None or care_file.is_archived or care_file.family_id != family_user.id:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="care_file_not_found",
            message="Care file not found or not owned by your account.",
            message_ar="ملف الرعاية غير موجود أو غير مملوك لحسابك.",
        )

    area_raw = payload.area or care_file.area
    gov_raw = payload.governorate or care_file.governorate
    canonical_area, canonical_gov, tier = resolve_area_metadata(area_raw, gov_raw)

    care_req = CareRequest(
        care_file_id=care_file.id,
        family_id=family_user.id,
        area=canonical_area,
        governorate=canonical_gov,
        area_tier=tier,
        start_date=payload.start_date,
        end_date=payload.end_date,
        requested_days=list(dict.fromkeys(payload.requested_days)),
        requested_shift_type=payload.requested_shift_type,
        hours_per_shift=payload.hours_per_shift,
        required_skills=list(dict.fromkeys(payload.required_skills)),
        max_distance_km=payload.max_distance_km,
        budget_egp=payload.budget_egp,
        urgency=payload.urgency,
        notes=payload.notes,
        status="open",
    )
    db.add(care_req)
    await db.flush()

    await record_audit(
        db,
        action="care_request.create",
        resource_type="care_request",
        resource_id=care_req.id,
        actor_user_id=family_user.id,
        actor_role=family_user.role,
        request=request,
    )
    await db.commit()
    await db.refresh(care_req)
    return CareRequestOut.model_validate(care_req)


@router.get(
    "/requests",
    response_model=PaginatedResponse[CareRequestOut],
    summary="List care requests (family: own; verified caregiver: open or invited; admin: moderation)",
)
async def list_care_requests(
    current_user: CurrentUser,
    db: DBSession,
    status_filter: str | None = Query(default=None, alias="status"),
    area: str | None = Query(default=None),
    skill: str | None = Query(default=None),
    shift_type: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> PaginatedResponse[CareRequestOut]:
    filters = []

    if current_user.role == "family":
        filters.append(CareRequest.family_id == current_user.id)
        if status_filter:
            filters.append(CareRequest.status == status_filter)
    elif current_user.role == "caregiver":
        profile = (
            await db.execute(
                select(CaregiverProfile).where(CaregiverProfile.user_id == current_user.id)
            )
        ).scalar_one_or_none()
        if profile is None or profile.verification_status != "verified":
            raise AppError(
                status_code=status.HTTP_403_FORBIDDEN,
                code="caregiver_verification_required",
                message="Only admin-verified caregivers can browse care requests.",
                message_ar="فقط مقدمو الرعاية الموثقون يمكنهم تصفح طلبات الرعاية.",
            )
        invited_ids_subq = select(CareRequestInvitation.request_id).where(
            CareRequestInvitation.caregiver_id == profile.id
        )
        filters.append(or_(CareRequest.status == "open", CareRequest.id.in_(invited_ids_subq)))
    else:  # admin moderation
        if status_filter:
            filters.append(CareRequest.status == status_filter)

    if area:
        filters.append(func.lower(CareRequest.area) == area.strip().lower())
    if skill:
        filters.append(CareRequest.required_skills.any(skill.strip()))
    if shift_type:
        filters.append(CareRequest.requested_shift_type == shift_type)

    where_clause = and_(*filters) if filters else True
    total = int(
        (await db.execute(select(func.count(CareRequest.id)).where(where_clause))).scalar_one()
    )
    rows = list(
        (
            await db.execute(
                select(CareRequest)
                .where(where_clause)
                .order_by(CareRequest.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )
    return PaginatedResponse(
        items=[CareRequestOut.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/requests/{request_id}", response_model=CareRequestOut, summary="Get a single care request")
async def get_care_request(
    request_id: uuid.UUID,
    current_user: CurrentUser,
    db: DBSession,
) -> CareRequestOut:
    care_req = await db.get(CareRequest, request_id)
    if care_req is None:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="care_request_not_found",
            message="Care request not found.",
            message_ar="طلب الرعاية غير موجود.",
        )

    if current_user.role == "family" and care_req.family_id != current_user.id:
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="forbidden",
            message="You can only view your own care requests.",
            message_ar="يمكنك عرض طلبات الرعاية الخاصة بك فقط.",
        )
    if current_user.role == "caregiver":
        profile = (
            await db.execute(
                select(CaregiverProfile).where(CaregiverProfile.user_id == current_user.id)
            )
        ).scalar_one_or_none()
        if profile is None or profile.verification_status != "verified":
            raise AppError(
                status_code=status.HTTP_403_FORBIDDEN,
                code="caregiver_verification_required",
                message="Only verified caregivers can view care requests.",
                message_ar="فقط مقدمو الرعاية الموثقون يمكنهم عرض طلبات الرعاية.",
            )
        if care_req.status != "open":
            invited = (
                await db.execute(
                    select(CareRequestInvitation).where(
                        CareRequestInvitation.request_id == request_id,
                        CareRequestInvitation.caregiver_id == profile.id,
                    )
                )
            ).scalar_one_or_none()
            offered = (
                await db.execute(
                    select(Offer).where(
                        Offer.request_id == request_id,
                        Offer.caregiver_id == profile.id,
                    )
                )
            ).scalar_one_or_none()
            if invited is None and offered is None:
                raise AppError(
                    status_code=status.HTTP_403_FORBIDDEN,
                    code="care_request_not_accessible",
                    message="This care request is no longer open.",
                    message_ar="طلب الرعاية هذا لم يعد مفتوحًا.",
                )

    return CareRequestOut.model_validate(care_req)


@router.patch("/requests/{request_id}", response_model=CareRequestOut, summary="Update or cancel a care request")
async def update_care_request(
    request_id: uuid.UUID,
    payload: CareRequestUpdate,
    current_user: CurrentUser,
    db: DBSession,
) -> CareRequestOut:
    care_req = await db.get(CareRequest, request_id)
    if care_req is None:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="care_request_not_found",
            message="Care request not found.",
            message_ar="طلب الرعاية غير موجود.",
        )
    if current_user.role == "family" and care_req.family_id != current_user.id:
        raise AppError(status_code=status.HTTP_403_FORBIDDEN, code="forbidden", message="Not your care request.")
    if current_user.role == "caregiver":
        raise AppError(status_code=status.HTTP_403_FORBIDDEN, code="forbidden", message="Caregivers cannot edit requests.")

    if care_req.status == "matched" and payload.status in ("open", "cancelled"):
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="request_already_matched",
            message="Matched requests cannot be reopened or cancelled directly; cancel the booking instead.",
            message_ar="لا يمكن تعديل طلب مرتبط بحجز بالفعل؛ يُرجى إلغاء الحجز بدلًا من ذلك.",
        )

    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(care_req, k, v)
    await db.commit()
    await db.refresh(care_req)
    return CareRequestOut.model_validate(care_req)


# --- Invitations ---
@router.post(
    "/requests/{request_id}/invitations",
    response_model=InvitationOut,
    status_code=status.HTTP_201_CREATED,
    summary="Invite a verified caregiver to a care request (also records MatchFeedback)",
)
async def invite_caregiver(
    request_id: uuid.UUID,
    payload: InvitationCreate,
    family_user: FamilyUser,
    db: DBSession,
) -> InvitationOut:
    care_req = await db.get(CareRequest, request_id)
    if care_req is None or care_req.family_id != family_user.id:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="care_request_not_found",
            message="Care request not found.",
            message_ar="طلب الرعاية غير موجود.",
        )
    if care_req.status != "open":
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="request_not_open",
            message="Cannot invite caregivers to a non-open care request.",
            message_ar="لا يمكن دعوة مقدمي رعاية لطلب غير مفتوح.",
        )

    cg = await db.get(CaregiverProfile, payload.caregiver_id)
    if cg is None or cg.verification_status != "verified":
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="caregiver_not_verified",
            message="Only admin-verified caregivers can be invited.",
            message_ar="يمكن دعوة مقدمي الرعاية الموثقين فقط.",
        )

    existing = (
        await db.execute(
            select(CareRequestInvitation).where(
                CareRequestInvitation.request_id == request_id,
                CareRequestInvitation.caregiver_id == cg.id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="already_invited",
            message="Caregiver has already been invited to this request.",
            message_ar="تمت دعوة مقدم الرعاية لهذا الطلب مسبقًا.",
        )

    invitation = CareRequestInvitation(
        request_id=request_id,
        caregiver_id=cg.id,
        invited_by_user_id=family_user.id,
        message=payload.message,
        status="pending",
    )
    db.add(invitation)
    db.add(
        MatchFeedback(
            request_id=request_id,
            caregiver_id=cg.id,
            actor_user_id=family_user.id,
            shown_rank=payload.shown_rank,
            action="invited",
        )
    )
    await notify_user(
        db,
        user_id=cg.user_id,
        notification_type="care_request_invitation",
        title_en="New Care Request Invitation",
        title_ar="دعوة جديدة لطلب رعاية",
        body_en=f"A family in {care_req.area} invited you to submit an offer.",
        body_ar=f"دعتك أسرة في {care_req.area} لتقديم عرض على طلب رعاية.",
        entity_type="care_request",
        entity_id=request_id,
    )
    await db.commit()
    await db.refresh(invitation)
    return InvitationOut.model_validate(invitation)


@router.get("/invitations", response_model=list[InvitationOut], summary="List invitations for verified caregiver")
async def list_my_invitations(caregiver: VerifiedCaregiver, db: DBSession) -> list[InvitationOut]:
    rows = list(
        (
            await db.execute(
                select(CareRequestInvitation)
                .where(CareRequestInvitation.caregiver_id == caregiver.id)
                .order_by(CareRequestInvitation.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [InvitationOut.model_validate(inv) for inv in rows]


# --- Offers ---
@router.post(
    "/requests/{request_id}/offers",
    response_model=OfferOut,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a caregiver offer on an open care request (includes fee guidance signal)",
)
async def submit_offer(
    request_id: uuid.UUID,
    payload: OfferCreate,
    caregiver: VerifiedCaregiver,
    db: DBSession,
) -> OfferOut:
    care_req = await db.get(CareRequest, request_id)
    if care_req is None:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="care_request_not_found",
            message="Care request not found.",
            message_ar="طلب الرعاية غير موجود.",
        )
    if care_req.status != "open":
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="request_not_open",
            message="Offers can only be submitted to open requests.",
            message_ar="يمكن تقديم العروض على الطلبات المفتوحة فقط.",
        )

    existing = (
        await db.execute(
            select(Offer).where(Offer.request_id == request_id, Offer.caregiver_id == caregiver.id)
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="offer_already_submitted",
            message="You have already submitted an offer for this care request.",
            message_ar="لقد قدمت عرضًا مسبقًا لهذا الطلب.",
        )

    signal = await evaluate_offer_signal(
        db,
        care_request=care_req,
        offer_rate_egp=payload.rate_egp,
        caregiver_experience_years=caregiver.experience_years,
        certification_count=len(caregiver.certifications),
    )

    offer = Offer(
        request_id=request_id,
        caregiver_id=caregiver.id,
        rate_egp=payload.rate_egp,
        proposed_schedule=payload.proposed_schedule,
        message=payload.message,
        fee_signal=signal,
        status="pending",
    )
    db.add(offer)
    await db.flush()

    await notify_user(
        db,
        user_id=care_req.family_id,
        notification_type="offer_received",
        title_en="New Caregiver Offer Received",
        title_ar="تم استلام عرض جديد من مقدم رعاية",
        body_en=f"A verified caregiver submitted an offer of {payload.rate_egp} EGP ({signal} guidance range).",
        body_ar=f"قدم مقدم رعاية موثق عرضًا بقيمة {payload.rate_egp} جنيه مصري.",
        entity_type="offer",
        entity_id=offer.id,
    )
    await db.commit()
    await db.refresh(offer)
    return OfferOut.model_validate(offer)


@router.get(
    "/requests/{request_id}/offers",
    response_model=list[OfferOut],
    summary="List offers on a care request (family sees all; caregiver sees own)",
)
async def list_request_offers(
    request_id: uuid.UUID,
    current_user: CurrentUser,
    db: DBSession,
) -> list[OfferOut]:
    care_req = await db.get(CareRequest, request_id)
    if care_req is None:
        raise AppError(status_code=status.HTTP_404_NOT_FOUND, code="care_request_not_found", message="Request not found.")

    if current_user.role == "family":
        if care_req.family_id != current_user.id:
            raise AppError(status_code=status.HTTP_403_FORBIDDEN, code="forbidden", message="Not your care request.")
        rows = list(
            (
                await db.execute(
                    select(Offer).where(Offer.request_id == request_id).order_by(Offer.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [OfferOut.model_validate(o) for o in rows]

    if current_user.role == "caregiver":
        cg = (
            await db.execute(select(CaregiverProfile).where(CaregiverProfile.user_id == current_user.id))
        ).scalar_one_or_none()
        if cg is None:
            return []
        rows = list(
            (
                await db.execute(
                    select(Offer).where(Offer.request_id == request_id, Offer.caregiver_id == cg.id)
                )
            )
            .scalars()
            .all()
        )
        return [OfferOut.model_validate(o) for o in rows]

    # Admin moderation
    rows = list((await db.execute(select(Offer).where(Offer.request_id == request_id))).scalars().all())
    return [OfferOut.model_validate(o) for o in rows]


@router.post(
    "/offers/{offer_id}/accept",
    response_model=BookingAcceptResponse,
    summary="Atomically accept an offer, create booking, grant time-limited care-file access, and open chat",
)
async def accept_offer(
    offer_id: uuid.UUID,
    request: Request,
    family_user: FamilyUser,
    db: DBSession,
) -> BookingAcceptResponse:
    offer = await db.get(Offer, offer_id)
    if offer is None:
        raise AppError(status_code=status.HTTP_404_NOT_FOUND, code="offer_not_found", message="Offer not found.")

    # Row-level lock on CareRequest prevents concurrent double-booking race conditions!
    care_req = (
        await db.execute(
            select(CareRequest).where(CareRequest.id == offer.request_id).with_for_update()
        )
    ).scalar_one_or_none()
    if care_req is None or care_req.family_id != family_user.id:
        raise AppError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="forbidden",
            message="You can only accept offers on your own care requests.",
            message_ar="يمكنك قبول العروض على طلبات الرعاية الخاصة بك فقط.",
        )

    if care_req.status != "open":
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="request_already_matched",
            message="This care request has already been matched or closed.",
            message_ar="تمت مطابقة أو إغلاق طلب الرعاية هذا بالفعل.",
        )

    # Re-fetch locked offer status
    offer = (
        await db.execute(select(Offer).where(Offer.id == offer_id).with_for_update())
    ).scalar_one()
    if offer.status != "pending":
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="offer_not_pending",
            message="Only pending offers can be accepted.",
            message_ar="يمكن قبول العروض المعلقة فقط.",
        )

    # Lock caregiver profile row to prevent cross-request overlapping double-bookings (Step 8)
    winning_cg = (
        await db.execute(
            select(CaregiverProfile).where(CaregiverProfile.id == offer.caregiver_id).with_for_update()
        )
    ).scalar_one_or_none()
    if winning_cg is None or winning_cg.verification_status != "verified":
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="caregiver_unavailable",
            message="Selected caregiver is no longer verified or available.",
            message_ar="مقدم الرعاية المختار لم يعد موثقًا أو متاحًا.",
        )

    now = datetime.now(UTC)

    # Compute exact booking & time-limited care-file access window (Step 8):
    # Future-dated requests MUST NOT grant immediate care-file access before start_date!
    req_start = datetime.combine(care_req.start_date, time.min, tzinfo=UTC)
    req_end = datetime.combine(care_req.end_date, time(23, 59, 59), tzinfo=UTC)
    if care_req.start_date > now.date():
        start_at = req_start
        end_at = req_end
    else:
        start_at = now
        end_at = max(req_end, now + timedelta(hours=max(1, care_req.hours_per_shift)))

    # Block overlapping active bookings for this caregiver across ANY care request (Step 8)
    overlap = (
        await db.execute(
            select(Booking).where(
                Booking.caregiver_id == offer.caregiver_id,
                Booking.status.in_(("confirmed", "in_progress")),
                Booking.start_at < end_at,
                Booking.end_at > start_at,
            )
        )
    ).scalar_one_or_none()
    if overlap is not None:
        raise AppError(
            status_code=status.HTTP_409_CONFLICT,
            code="caregiver_schedule_conflict",
            message="This caregiver already has an overlapping confirmed or active booking in the requested period.",
            message_ar="لدى مقدم الرعاية هذا حجز مؤكد أو نشط يتعارض مع الفترة المطلوبة.",
            details={
                "conflicting_booking_id": str(overlap.id),
                "conflict_start_at": overlap.start_at.isoformat(),
                "conflict_end_at": overlap.end_at.isoformat(),
            },
        )

    # Preserve caregiver's proposed_schedule on the confirmed booking (Step 8)
    agreed_schedule = (
        offer.proposed_schedule.strip()
        if offer.proposed_schedule and offer.proposed_schedule.strip()
        else f"{', '.join(care_req.requested_days)} · {care_req.requested_shift_type} ({care_req.hours_per_shift}h/shift)"
    )

    offer.status = "accepted"
    offer.responded_at = now
    care_req.status = "matched"

    # Decline competing pending offers cleanly
    other_offers = list(
        (
            await db.execute(
                select(Offer).where(
                    Offer.request_id == care_req.id,
                    Offer.id != offer.id,
                    Offer.status == "pending",
                )
            )
        )
        .scalars()
        .all()
    )
    for other in other_offers:
        other.status = "declined"
        other.responded_at = now

    booking = Booking(
        request_id=care_req.id,
        offer_id=offer.id,
        care_file_id=care_req.care_file_id,
        family_id=family_user.id,
        caregiver_id=offer.caregiver_id,
        start_at=start_at,
        end_at=end_at,
        agreed_rate_egp=offer.rate_egp,
        agreed_schedule=agreed_schedule,
        status="confirmed",
    )
    db.add(booking)
    await db.flush()

    # Grant time-limited case-based access strictly for [start_at, end_at] (Section 9.3 #3 & Step 8)
    grant = CareFileAccessGrant(
        care_file_id=care_req.care_file_id,
        caregiver_id=offer.caregiver_id,
        booking_id=booking.id,
        granted_by_user_id=family_user.id,
        starts_at=start_at,
        expires_at=end_at,
    )
    db.add(grant)
    await db.flush()

    # Ensure conversation exists for family & caregiver
    conv = (
        await db.execute(
            select(Conversation).where(
                Conversation.family_id == family_user.id,
                Conversation.caregiver_id == offer.caregiver_id,
                Conversation.request_id == care_req.id,
            )
        )
    ).scalar_one_or_none()
    if conv is None:
        conv = Conversation(
            family_id=family_user.id,
            caregiver_id=offer.caregiver_id,
            request_id=care_req.id,
            booking_id=booking.id,
        )
        db.add(conv)
        await db.flush()
    else:
        conv.booking_id = booking.id

    # Mark invitation accepted if one existed
    await db.execute(
        update(CareRequestInvitation)
        .where(
            CareRequestInvitation.request_id == care_req.id,
            CareRequestInvitation.caregiver_id == offer.caregiver_id,
        )
        .values(status="accepted")
    )

    # Record MatchFeedback (Section 9.6)
    db.add(
        MatchFeedback(
            request_id=care_req.id,
            caregiver_id=offer.caregiver_id,
            actor_user_id=family_user.id,
            action="accepted",
        )
    )

    await notify_user(
        db,
        user_id=winning_cg.user_id,
        notification_type="offer_accepted",
        title_en="Offer Accepted — Booking Confirmed",
        title_ar="تم قبول عرضك وتأكيد الحجز",
        body_en=(
            "Your offer was accepted. Care-file access is scheduled for the confirmed booking window."
            if care_req.start_date > now.date()
            else "Your offer was accepted. You now have time-limited access to the care file and can generate a handoff summary."
        ),
        body_ar=(
            "تم قبول عرضك. ستُفعل صلاحية الوصول إلى ملف الرعاية تلقائيًا عند بدء موعد الحجز."
            if care_req.start_date > now.date()
            else "تم قبول عرضك. لديك الآن صلاحية محددة المدة للوصول إلى ملف الرعاية وإنشاء ملخص التسليم."
        ),
        entity_type="booking",
        entity_id=booking.id,
    )

    for other in other_offers:
        other_cg = await db.get(CaregiverProfile, other.caregiver_id)
        if other_cg is not None:
            await notify_user(
                db,
                user_id=other_cg.user_id,
                notification_type="offer_declined",
                title_en="Care Request Filled",
                title_ar="تم إغلاق طلب الرعاية",
                body_en="The family selected another caregiver for this care request.",
                body_ar="اختارت الأسرة مقدم رعاية آخر لهذا الطلب.",
                entity_type="offer",
                entity_id=other.id,
            )

    await record_audit(
        db,
        action="offer.accept_and_grant_access",
        resource_type="booking",
        resource_id=booking.id,
        actor_user_id=family_user.id,
        actor_role=family_user.role,
        request=request,
        metadata={
            "care_file_id": str(care_req.care_file_id),
            "caregiver_id": str(offer.caregiver_id),
            "access_grant_id": str(grant.id),
            "access_expires_at": end_at.isoformat(),
        },
    )
    await db.commit()
    await db.refresh(booking)
    await db.refresh(offer)

    return BookingAcceptResponse(
        booking=BookingOut.model_validate(booking),
        offer=OfferOut.model_validate(offer),
        access_grant_id=grant.id,
        access_starts_at=start_at,
        access_expires_at=end_at,
        conversation_id=conv.id,
    )


@router.post("/offers/{offer_id}/decline", response_model=OfferOut, summary="Family declines a pending offer")
async def decline_offer(
    offer_id: uuid.UUID,
    family_user: FamilyUser,
    db: DBSession,
) -> OfferOut:
    offer = await db.get(Offer, offer_id)
    if offer is None:
        raise AppError(status_code=status.HTTP_404_NOT_FOUND, code="offer_not_found", message="Offer not found.")
    care_req = await db.get(CareRequest, offer.request_id)
    if care_req is None or care_req.family_id != family_user.id:
        raise AppError(status_code=status.HTTP_403_FORBIDDEN, code="forbidden", message="Not your care request.")
    if offer.status != "pending":
        raise AppError(status_code=status.HTTP_409_CONFLICT, code="offer_not_pending", message="Offer is not pending.")

    offer.status = "declined"
    offer.responded_at = datetime.now(UTC)
    db.add(
        MatchFeedback(
            request_id=care_req.id,
            caregiver_id=offer.caregiver_id,
            actor_user_id=family_user.id,
            action="declined",
        )
    )
    cg = await db.get(CaregiverProfile, offer.caregiver_id)
    if cg is not None:
        await notify_user(
            db,
            user_id=cg.user_id,
            notification_type="offer_declined",
            title_en="Offer Declined",
            title_ar="تم رفض العرض",
            body_en="The family declined your offer on the care request.",
            body_ar="قامت الأسرة برفض عرضك على طلب الرعاية.",
            entity_type="offer",
            entity_id=offer.id,
        )
    await db.commit()
    await db.refresh(offer)
    return OfferOut.model_validate(offer)


@router.post("/offers/{offer_id}/withdraw", response_model=OfferOut, summary="Caregiver withdraws own pending offer")
async def withdraw_offer(
    offer_id: uuid.UUID,
    caregiver: VerifiedCaregiver,
    db: DBSession,
) -> OfferOut:
    offer = await db.get(Offer, offer_id)
    if offer is None or offer.caregiver_id != caregiver.id:
        raise AppError(status_code=status.HTTP_404_NOT_FOUND, code="offer_not_found", message="Offer not found.")
    if offer.status != "pending":
        raise AppError(status_code=status.HTTP_409_CONFLICT, code="offer_not_pending", message="Offer cannot be withdrawn.")
    offer.status = "withdrawn"
    offer.responded_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(offer)
    return OfferOut.model_validate(offer)
