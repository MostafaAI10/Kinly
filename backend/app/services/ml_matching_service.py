"""Caregiver Matching & Ranking Gateway + Two-Stage Baseline (Section 6.1 — Mostafa Abdelhamed)."""

from __future__ import annotations

import time
import uuid
from decimal import Decimal

import httpx
import structlog
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.i18n import MATCHING_DISCLAIMER, Language
from app.core.vocabularies import compute_area_distance_km
from app.db.models.care_file import CareFile
from app.db.models.caregiver import CaregiverProfile
from app.db.models.governance import MatchFeedback, MLInvocationLog
from app.db.models.marketplace import CareRequest
from app.db.models.user import User
from app.schemas.ml import MatchCandidateResult, MatchRequest, MatchResponse

logger = structlog.get_logger(__name__)

MATCHING_BASELINE_VERSION = "matching-rule-baseline-v1.0.0"


def _compute_candidate_features(
    *,
    care_request: CareRequest,
    care_file: CareFile | None,
    caregiver: CaregiverProfile,
) -> tuple[bool, float, dict[str, float | int | str], list[tuple[float, str, str]]]:
    """Evaluate hard filters, weighted rule-based score, and bilingual explainability reasons."""
    # Stage 1: Hard Eligibility Filters (Section 6.1)
    distance_km = compute_area_distance_km(
        care_request.area,
        care_request.governorate,
        caregiver.area,
        caregiver.governorate,
    )
    req_days = set(care_request.requested_days)
    cg_days = set(caregiver.available_days)
    availability_overlap = len(req_days & cg_days) / len(req_days) if req_days else 1.0

    cg_shifts = set(caregiver.available_shift_types)
    shift_match = (
        care_request.requested_shift_type in cg_shifts
        or "flexible" in cg_shifts
        or care_request.requested_shift_type == "flexible"
    )

    hard_eligible = (
        caregiver.verification_status == "verified"
        and distance_km <= float(care_request.max_distance_km)
        and availability_overlap > 0.0
        and shift_match
    )

    # Stage 2: Feature calculation (exact features from Section 6.1)
    req_skills = set(care_request.required_skills)
    cg_skills = set(caregiver.specialties)
    matched_skills = len(req_skills & cg_skills)
    specialty_coverage = matched_skills / len(req_skills) if req_skills else 1.0

    patient_lang_raw = care_file.preferred_language if care_file else "Arabic"
    primary_lang = patient_lang_raw.split(";")[0].strip()
    cg_langs = {lang.strip() for lang in caregiver.languages}
    language_fit = 1.0 if (primary_lang in cg_langs or {"Arabic", "English"}.issubset(cg_langs)) else 0.0

    budget_hourly = max(1.0, float(care_request.budget_egp) / max(1, care_request.hours_per_shift))
    cg_hourly = float(caregiver.hourly_fee_egp) if float(caregiver.hourly_fee_egp) > 0 else budget_hourly
    fee_ratio = round(cg_hourly / budget_hourly, 3)

    exp_norm = min(caregiver.experience_years / 15.0, 1.0)
    rating_val = float(caregiver.rating_avg) if caregiver.rating_count > 0 else 4.0
    rating_norm = max(0.0, min((rating_val - 2.5) / 2.5, 1.0))
    response_rate = float(caregiver.response_rate)
    rating_response = 0.65 * rating_norm + 0.35 * response_rate

    dist_score = max(0.0, 1.0 - distance_km / max(1.0, float(care_request.max_distance_km)))
    past_case_norm = min(caregiver.past_case_count / 40.0, 1.0)
    past_case_similarity = round(0.55 * specialty_coverage + 0.45 * past_case_norm, 3)

    # Transparent weighted rule-based score aligned with Datasets suitability weights
    contributions: list[tuple[float, str, str]] = [
        (
            0.30 * specialty_coverage,
            f"Covers {matched_skills} of {len(req_skills)} required skills",
            f"يغطي {matched_skills} من أصل {len(req_skills)} مهارات مطلوبة",
        ),
        (
            0.18 * availability_overlap,
            f"Available for {int(round(availability_overlap * 100))}% of requested days",
            f"متاح بنسبة {int(round(availability_overlap * 100))}% من الأيام المطلوبة",
        ),
        (
            0.13 * (1.0 if shift_match else 0.0),
            f"Matches {care_request.requested_shift_type} shift schedule",
            f"متوافق مع وردية {care_request.requested_shift_type}",
        ),
        (
            0.12 * dist_score,
            f"Located ~{distance_km:.1f} km from patient area ({caregiver.area})",
            f"يبعد حوالي {distance_km:.1f} كم عن منطقة المريض ({caregiver.area})",
        ),
        (
            0.10 * exp_norm,
            f"{caregiver.experience_years} years of caregiving experience",
            f"خبرة {caregiver.experience_years} سنوات في الرعاية المنزلية",
        ),
        (
            0.07 * rating_response,
            f"Rated {rating_val:.1f}/5 with {int(round(response_rate * 100))}% response rate",
            f"تقييم {rating_val:.1f}/5 ومعدل استجابة {int(round(response_rate * 100))}%",
        ),
        (
            0.05 * language_fit,
            f"Speaks patient's preferred language ({primary_lang})",
            f"يتحدث اللغة المفضلة للمريض ({primary_lang})",
        ),
        (
            0.05 * past_case_similarity,
            f"Relevant track record ({caregiver.past_case_count} past cases)",
            f"سجل حالات مماثلة ({caregiver.past_case_count} حالة سابقة)",
        ),
    ]

    fee_penalty = 0.10 * max(0.0, fee_ratio - 1.0)
    raw_score = sum(c[0] for c in contributions) - fee_penalty
    final_score = round(max(0.0, min(raw_score, 1.0)), 4)

    features: dict[str, float | int | str] = {
        "specialty_coverage": round(specialty_coverage, 3),
        "distance_km_proxy": distance_km,
        "availability_overlap": round(availability_overlap, 3),
        "shift_match": int(shift_match),
        "fee_ratio": fee_ratio,
        "experience_years": caregiver.experience_years,
        "past_case_similarity": past_case_similarity,
        "rating": round(rating_val, 2),
        "response_rate": round(response_rate, 3),
        "language_fit": int(language_fit),
    }

    return hard_eligible, final_score, features, contributions


async def rank_caregivers_for_request(
    db: AsyncSession,
    *,
    care_request: CareRequest,
    payload: MatchRequest,
    actor_user_id: uuid.UUID,
) -> MatchResponse:
    """Execute caregiver matching & ranking via external service or built-in two-stage baseline."""
    t0 = time.perf_counter()
    settings = get_settings()
    lang: Language = payload.language

    care_file = await db.get(CareFile, care_request.care_file_id)

    # Fetch all active, non-suspended, ADMIN-VERIFIED caregivers (hard filter #1)
    cg_stmt = (
        select(CaregiverProfile)
        .join(User, User.id == CaregiverProfile.user_id)
        .options(selectinload(CaregiverProfile.user))
        .where(
            and_(
                CaregiverProfile.verification_status == "verified",
                User.is_active.is_(True),
                User.is_suspended.is_(False),
            )
        )
    )
    verified_caregivers = list((await db.execute(cg_stmt)).scalars().all())
    cg_by_id = {cg.id: cg for cg in verified_caregivers}

    # Try external Matching microservice (Mostafa Abdelhamed) if configured
    fallback_reason: str | None = None
    if settings.matching_service_url:
        try:
            ext_payload = {
                "care_request_id": str(care_request.id),
                "top_n": payload.top_n,
                "language": lang,
                "request": {
                    "area": care_request.area,
                    "governorate": care_request.governorate,
                    "required_skills": care_request.required_skills,
                    "requested_days": care_request.requested_days,
                    "requested_shift_type": care_request.requested_shift_type,
                    "hours_per_shift": care_request.hours_per_shift,
                    "max_distance_km": care_request.max_distance_km,
                    "budget_egp": float(care_request.budget_egp),
                    "patient_language": care_file.preferred_language if care_file else "Arabic",
                },
                "candidates": [
                    {
                        "caregiver_id": str(cg.id),
                        "area": cg.area,
                        "governorate": cg.governorate,
                        "experience_years": cg.experience_years,
                        "specialties": cg.specialties,
                        "available_days": cg.available_days,
                        "available_shift_types": cg.available_shift_types,
                        "languages": cg.languages,
                        "hourly_fee_egp": float(cg.hourly_fee_egp),
                        "rating": float(cg.rating_avg),
                        "response_rate": float(cg.response_rate),
                        "past_case_count": cg.past_case_count,
                        "verification_status": cg.verification_status,
                    }
                    for cg in verified_caregivers
                ],
            }
            async with httpx.AsyncClient(timeout=settings.matching_service_timeout_seconds) as client:
                resp = await client.post(
                    f"{settings.matching_service_url.rstrip('/')}/match",
                    json=ext_payload,
                    headers={"X-Internal-API-Key": settings.ml_internal_api_key},
                )
                resp.raise_for_status()
                ext = resp.json()
                ext_results: list[MatchCandidateResult] = []
                for idx, item in enumerate(ext.get("results", [])[: payload.top_n], start=1):
                    cg_id = uuid.UUID(str(item["caregiver_id"]))
                    cg_obj = cg_by_id.get(cg_id)
                    if cg_obj is None:
                        continue
                    ext_results.append(
                        MatchCandidateResult(
                            caregiver_id=cg_id,
                            external_ref=cg_obj.external_ref,
                            full_name=cg_obj.user.full_name if cg_obj.user else None,
                            area=cg_obj.area,
                            hourly_fee_egp=cg_obj.hourly_fee_egp,
                            rating_avg=cg_obj.rating_avg,
                            score=max(0.0, min(float(item["score"]), 1.0)),
                            rank=idx,
                            reasons=[str(r) for r in item.get("reasons", [])][:4],
                        )
                    )
                model_ver = str(ext.get("model_version", "external-ranker"))
                # Preserve full eligible_count BEFORE top_n truncation (Step 3 contract fix)
                full_eligible_count = int(ext.get("eligible_count", len(ext_results)))
                # Distinguish learned_model vs internal service rule_fallback honestly
                downstream_mode = ext.get("source_mode")
                resolved_mode = (
                    "external_service"
                    if downstream_mode == "learned_model"
                    else "external_rule_fallback"
                )
                await _record_match_telemetry(
                    db,
                    care_request_id=care_request.id,
                    actor_user_id=actor_user_id,
                    model_version=model_ver,
                    source_mode=resolved_mode,
                    results=ext_results,
                    latency_ms=(time.perf_counter() - t0) * 1000,
                    record_impressions=payload.record_impressions,
                )
                return MatchResponse(
                    care_request_id=care_request.id,
                    model_version=model_ver,
                    source_mode=resolved_mode,  # type: ignore[arg-type]
                    eligible_count=full_eligible_count,
                    total_verified_evaluated=len(verified_caregivers),
                    disclaimer=str(ext.get("disclaimer") or MATCHING_DISCLAIMER[lang]),
                    fallback_reason=(
                        "External matching service ran internal rule fallback"
                        if resolved_mode == "external_rule_fallback"
                        else None
                    ),
                    results=ext_results,
                )
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text[:240]
            fallback_reason = f"External matching HTTP {exc.response.status_code}: {detail}"
            logger.warning(
                "external_matching_service_http_error",
                status_code=exc.response.status_code,
                detail=detail,
            )
        except Exception as exc:
            fallback_reason = f"External matching unreachable ({type(exc).__name__}): {exc}"
            logger.warning("external_matching_service_fallback", error=str(exc))

    # Built-in two-stage pipeline (Hard filters -> Rule-based scoring -> Explainable reasons)
    scored_candidates: list[tuple[float, CaregiverProfile, dict, list[str]]] = []
    for cg in verified_caregivers:
        eligible, score, features, contributions = _compute_candidate_features(
            care_request=care_request,
            care_file=care_file,
            caregiver=cg,
        )
        if not eligible:
            continue
        top_reasons = [
            reason_ar if lang == "ar" else reason_en
            for contrib, reason_en, reason_ar in sorted(
                contributions,
                key=lambda item: item[0],
                reverse=True,
            )
            if contrib > 0
        ][:3]
        scored_candidates.append((score, cg, features, top_reasons))

    scored_candidates.sort(key=lambda item: (item[0], float(item[1].rating_avg)), reverse=True)
    top_slice = scored_candidates[: payload.top_n]

    results = [
        MatchCandidateResult(
            caregiver_id=cg.id,
            external_ref=cg.external_ref,
            full_name=cg.user.full_name if cg.user else None,
            area=cg.area,
            hourly_fee_egp=cg.hourly_fee_egp,
            rating_avg=cg.rating_avg,
            score=score,
            rank=rank,
            reasons=reasons,
            feature_snapshot=features,
        )
        for rank, (score, cg, features, reasons) in enumerate(top_slice, start=1)
    ]

    await _record_match_telemetry(
        db,
        care_request_id=care_request.id,
        actor_user_id=actor_user_id,
        model_version=MATCHING_BASELINE_VERSION,
        source_mode="baseline_fallback",
        results=results,
        latency_ms=(time.perf_counter() - t0) * 1000,
        record_impressions=payload.record_impressions,
        error_message=fallback_reason,
    )

    return MatchResponse(
        care_request_id=care_request.id,
        model_version=MATCHING_BASELINE_VERSION,
        source_mode="baseline_fallback",
        eligible_count=len(scored_candidates),
        total_verified_evaluated=len(verified_caregivers),
        disclaimer=MATCHING_DISCLAIMER[lang],
        fallback_reason=fallback_reason,
        results=results,
    )


async def _record_match_telemetry(
    db: AsyncSession,
    *,
    care_request_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    model_version: str,
    source_mode: str,
    results: list[MatchCandidateResult],
    latency_ms: float,
    record_impressions: bool,
    error_message: str | None = None,
) -> None:
    if record_impressions:
        for cand in results:
            db.add(
                MatchFeedback(
                    request_id=care_request_id,
                    caregiver_id=cand.caregiver_id,
                    actor_user_id=actor_user_id,
                    shown_rank=cand.rank,
                    predicted_score=Decimal(str(round(cand.score, 4))),
                    model_version=model_version,
                    action="shown",
                )
            )

    scores = [c.score for c in results]
    summary = {
        "returned_count": len(results),
        "min_score": min(scores) if scores else None,
        "mean_score": round(sum(scores) / len(scores), 4) if scores else None,
        "max_score": max(scores) if scores else None,
    }
    db.add(
        MLInvocationLog(
            feature="matching",
            model_version=model_version,
            source_mode=source_mode,
            actor_user_id=actor_user_id,
            entity_id=str(care_request_id),
            latency_ms=round(latency_ms, 2),
            success=error_message is None,
            validation_failed=False,
            score_summary_json=summary,
            error_message=error_message,
        )
    )
