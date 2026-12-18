"""AI/ML Integration Endpoints: Caregiver Matching, Fee Recommendation, and Grounded Handoff Summary."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DBSession, FamilyUser, rate_limit_dependency
from app.core.exceptions import AppError
from app.db.models.care_history import HandoffSummary
from app.db.models.caregiver import CaregiverProfile
from app.db.models.governance import MatchFeedback
from app.db.models.marketplace import CareRequest
from app.schemas.ml import (
    HandoffRequest,
    HandoffResponse,
    HandoffSummaryListItem,
    MatchFeedbackCreate,
    MatchFeedbackOut,
    MatchRequest,
    MatchResponse,
    PriceRequest,
    PriceResponse,
)
from app.services.access_service import assert_care_file_access
from app.services.ml_fee_service import estimate_fee_recommendation
from app.services.ml_handoff_service import generate_handoff_summary
from app.services.ml_matching_service import rank_caregivers_for_request

router = APIRouter(tags=["AI & ML Gateway"])
_ai_rate_limit = Depends(rate_limit_dependency("ai", "rate_limit_ai_per_minute"))


@router.post(
    "/match",
    response_model=MatchResponse,
    dependencies=[_ai_rate_limit],
    summary="Rank verified eligible caregivers for a care request with explainable reasons (Section 6.1)",
)
async def match_caregivers(
    payload: MatchRequest,
    family_user: FamilyUser,
    db: DBSession,
) -> MatchResponse:
    care_req = await db.get(CareRequest, payload.care_request_id)
    if care_req is None or care_req.family_id != family_user.id:
        raise AppError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="care_request_not_found",
            message="Care request not found or not owned by your account.",
            message_ar="طلب الرعاية غير موجود أو غير مملوك لحسابك.",
        )

    response = await rank_caregivers_for_request(
        db,
        care_request=care_req,
        payload=payload,
        actor_user_id=family_user.id,
    )
    await db.commit()
    return response


@router.post(
    "/match/feedback",
    response_model=MatchFeedbackOut,
    status_code=status.HTTP_201_CREATED,
    summary="Record explicit user interaction (viewed/invited/accepted/declined) for ranker retraining",
)
async def record_match_feedback(
    payload: MatchFeedbackCreate,
    family_user: FamilyUser,
    db: DBSession,
) -> MatchFeedbackOut:
    care_req = await db.get(CareRequest, payload.request_id)
    if care_req is None or care_req.family_id != family_user.id:
        raise AppError(status_code=status.HTTP_404_NOT_FOUND, code="care_request_not_found", message="Care request not found.")
    cg = await db.get(CaregiverProfile, payload.caregiver_id)
    if cg is None:
        raise AppError(status_code=status.HTTP_404_NOT_FOUND, code="caregiver_not_found", message="Caregiver not found.")

    fb = MatchFeedback(
        request_id=payload.request_id,
        caregiver_id=payload.caregiver_id,
        actor_user_id=family_user.id,
        shown_rank=payload.shown_rank,
        predicted_score=payload.predicted_score,
        model_version=payload.model_version,
        action=payload.action,
    )
    db.add(fb)
    await db.commit()
    await db.refresh(fb)
    return MatchFeedbackOut.model_validate(fb)


@router.post(
    "/price",
    response_model=PriceResponse,
    dependencies=[_ai_rate_limit],
    summary="Predict low/median/high EGP fee range and below/within/above pricing signal (Section 6.3)",
)
async def recommend_fee(
    payload: PriceRequest,
    current_user: CurrentUser,
    db: DBSession,
) -> PriceResponse:
    care_req: CareRequest | None = None
    if payload.care_request_id is not None:
        care_req = await db.get(CareRequest, payload.care_request_id)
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
            cg = (
                await db.execute(select(CaregiverProfile).where(CaregiverProfile.user_id == current_user.id))
            ).scalar_one_or_none()
            if cg is None or cg.verification_status != "verified":
                raise AppError(
                    status_code=status.HTTP_403_FORBIDDEN,
                    code="caregiver_verification_required",
                    message="Only verified caregivers can request fee guidance for a care request.",
                )

    result = await estimate_fee_recommendation(
        db,
        payload=payload,
        actor_user_id=current_user.id,
        care_request=care_req,
    )
    await db.commit()
    return result


@router.post(
    "/handoff/{care_file_id}",
    response_model=HandoffResponse,
    dependencies=[_ai_rate_limit],
    summary="Generate grounded, PII-redacted care-history handoff summary (Section 6.2 & 11.3)",
)
async def create_handoff_summary(
    care_file_id: uuid.UUID,
    payload: HandoffRequest,
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
) -> HandoffResponse:
    # Section 4.5: Family owner can read/trigger; authorised caregiver can generate & read; Admin -> 403!
    care_file, _ = await assert_care_file_access(
        db,
        user=current_user,
        care_file_id=care_file_id,
        mode="handoff_generate",
        request=request,
        audit_action="handoff.generate",
    )

    result = await generate_handoff_summary(
        db,
        care_file=care_file,
        payload=payload,
        actor_user=current_user,
    )
    await db.commit()
    return result


@router.get(
    "/care-files/{care_file_id}/handoffs",
    response_model=list[HandoffSummaryListItem],
    summary="List previously generated handoff summaries for an authorised care file",
)
async def list_handoff_summaries(
    care_file_id: uuid.UUID,
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
) -> list[HandoffSummaryListItem]:
    await assert_care_file_access(
        db,
        user=current_user,
        care_file_id=care_file_id,
        mode="handoff_read",
        request=request,
        audit_action="handoff.list",
    )
    rows = list(
        (
            await db.execute(
                select(HandoffSummary)
                .where(HandoffSummary.care_file_id == care_file_id)
                .order_by(HandoffSummary.created_at.desc())
                .limit(25)
            )
        )
        .scalars()
        .all()
    )
    await db.commit()
    return [HandoffSummaryListItem.model_validate(h) for h in rows]
