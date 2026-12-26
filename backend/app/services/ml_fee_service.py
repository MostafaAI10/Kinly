"""Fee Recommendation Gateway & Calibrated Baseline Engine (Section 6.3 — Omar Nasr integration)."""

from __future__ import annotations

import re
import time
import uuid
from decimal import Decimal

import httpx
import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.i18n import FEE_DISCLAIMER, Language
from app.core.vocabularies import resolve_area_metadata
from app.db.models.care_file import CareFile, Medication
from app.db.models.governance import AreaPricingBaseline, MLInvocationLog
from app.db.models.marketplace import CareRequest
from app.schemas.ml import PriceDriver, PriceRequest, PriceResponse

logger = structlog.get_logger(__name__)

FEE_BASELINE_VERSION = "fee-baseline-v1.0.0"

_SPECIALIZED_SKILLS = {
    "dementia_care",
    "postoperative_support",
    "wound_dressing_basic",
    "vital_sign_recording",
}


_SHAP_SENTENCE_RE = re.compile(
    r"^(?P<label>.+?)\s+\(.*?\)\s+(?P<dir>raises|lowers)\s+the fee by about\s+(?P<amt>\d+(?:\.\d+)?)\s+EGP",
    re.IGNORECASE,
)


def _parse_external_driver(entry: object) -> PriceDriver:
    if isinstance(entry, dict):
        return PriceDriver(
            factor=str(entry.get("factor", "shap_driver")),
            impact_egp=float(entry.get("impact_egp", 0.0)),
            description=str(entry.get("description", "")),
        )
    text = str(entry)
    m = _SHAP_SENTENCE_RE.search(text)
    if m:
        raw_amt = float(m.group("amt"))
        signed = raw_amt if m.group("dir").lower() == "raises" else -raw_amt
        factor = re.sub(r"[^a-z0-9]+", "_", m.group("label").strip().lower()).strip("_")
        return PriceDriver(factor=factor or "shap_driver", impact_egp=signed, description=text)
    return PriceDriver(factor="shap_driver", impact_egp=0.0, description=text)


def compute_fee_signal(amount_egp: float, low: float, high: float) -> str:
    if amount_egp < low:
        return "below"
    if amount_egp > high:
        return "above"
    return "within"


async def _lookup_area_baseline(db: AsyncSession, area: str) -> float | None:
    stmt = (
        select(func.avg(AreaPricingBaseline.median_fee_egp))
        .where(func.lower(AreaPricingBaseline.area) == area.strip().lower())
    )
    avg_val = (await db.execute(stmt)).scalar_one_or_none()
    return round(float(avg_val), 2) if avg_val is not None else None


async def estimate_fee_recommendation(
    db: AsyncSession,
    *,
    payload: PriceRequest,
    actor_user_id: uuid.UUID | None = None,
    care_request: CareRequest | None = None,
    care_file: CareFile | None = None,
    medication_count: int | None = None,
    log_invocation: bool = True,
) -> PriceResponse:
    """Predict low/median/high EGP fee range and below/within/above signal."""
    t0 = time.perf_counter()
    settings = get_settings()
    lang: Language = payload.language

    # Resolve features from CareRequest + CareFile OR ad-hoc payload
    if care_request is not None:
        if care_file is None:
            care_file = await db.get(CareFile, care_request.care_file_id)
        if medication_count is None:
            medication_count = int(
                (
                    await db.execute(
                        select(func.count(Medication.id)).where(
                            Medication.care_file_id == care_request.care_file_id,
                            Medication.status == "active",
                        )
                    )
                ).scalar_one()
            )
        area = care_request.area
        governorate = care_request.governorate
        area_tier = care_request.area_tier
        hours = care_request.hours_per_shift
        shift_type = care_request.requested_shift_type
        care_complexity = care_file.care_complexity if care_file else "medium"
        specialized = bool(set(care_request.required_skills) & _SPECIALIZED_SKILLS)
        urgency = care_request.urgency
        compared_amount = (
            float(payload.offer_rate_egp)
            if payload.offer_rate_egp is not None
            else float(care_request.budget_egp)
        )
    else:
        area_raw = payload.area or "Nasr City"
        area, governorate, area_tier = resolve_area_metadata(area_raw, payload.governorate)
        hours = payload.hours_per_shift or 8
        shift_type = payload.shift_type or "day"
        care_complexity = payload.care_complexity or "medium"
        medication_count = payload.medication_count if payload.medication_count is not None else 2
        specialized = bool(payload.specialized_skill_required)
        urgency = payload.urgency or "standard"
        compared_amount = float(payload.offer_rate_egp) if payload.offer_rate_egp is not None else None

    experience_years = payload.caregiver_experience_years if payload.caregiver_experience_years is not None else 5
    certification_count = payload.certification_count if payload.certification_count is not None else 1
    area_median = await _lookup_area_baseline(db, area)

    # Explicit field mapping to ai-services/fee-recommendation contract (Step 4):
    # - compared_amount_egp -> proposed_rate
    # - pass caregiver_experience_years & certification_count as None when omitted so the
    #   fee model applies its own training defaults and returns explicit assumption notes
    external_payload = {
        "care_request_id": str(care_request.id) if care_request else None,
        "hours_per_shift": float(hours),
        "shift_type": shift_type,
        "care_complexity_score": {"low": 1, "medium": 2, "high": 3}[care_complexity],
        "medication_count": min(int(medication_count), 30),
        "specialized_skill_required": int(specialized),
        "urgency": urgency,
        "area_tier": area_tier,
        "caregiver_experience_years": (
            float(payload.caregiver_experience_years)
            if payload.caregiver_experience_years is not None
            else None
        ),
        "certification_count": (
            int(payload.certification_count)
            if payload.certification_count is not None
            else None
        ),
        "proposed_rate": compared_amount,
    }

    # Try external Fee Recommendation microservice (Omar Nasr) if configured
    fallback_reason: str | None = None
    if settings.fee_service_url:
        try:
            async with httpx.AsyncClient(timeout=settings.fee_service_timeout_seconds) as client:
                resp = await client.post(
                    f"{settings.fee_service_url.rstrip('/')}/price",
                    json=external_payload,
                    headers={"X-Internal-API-Key": settings.ml_internal_api_key},
                )
                resp.raise_for_status()
                ext = resp.json()
                low = round(float(ext["low"]), 2)
                median = round(float(ext["median"]), 2)
                high = round(float(ext["high"]), 2)
                signal = ext.get("signal") or (
                    compute_fee_signal(compared_amount, low, high) if compared_amount is not None else "within"
                )
                drivers = [_parse_external_driver(d) for d in ext.get("drivers", [])]
                notes = [str(n) for n in ext.get("notes", []) if str(n).strip()]
                resolved_mode = (
                    "external_service"
                    if ext.get("source_mode", "learned_model") == "learned_model"
                    else "external_rule_fallback"
                )
                result = PriceResponse(
                    low=low,
                    median=median,
                    high=high,
                    currency="EGP",
                    signal=signal,
                    compared_amount_egp=compared_amount,
                    area_median_baseline_egp=area_median,
                    drivers=drivers,
                    notes=notes,
                    model_version=str(ext.get("model_version", "external-fee-model")),
                    source_mode=resolved_mode,  # type: ignore[arg-type]
                    fallback_reason=None,
                    disclaimer=FEE_DISCLAIMER[lang],
                )
                await _log_fee_invocation(
                    db,
                    enabled=log_invocation,
                    model_version=result.model_version,
                    source_mode=resolved_mode,
                    actor_user_id=actor_user_id,
                    entity_id=str(care_request.id) if care_request else None,
                    latency_ms=(time.perf_counter() - t0) * 1000,
                    success=True,
                    summary={
                        "low": low,
                        "median": median,
                        "high": high,
                        "signal": signal,
                        "notes_count": len(notes),
                    },
                )
                return result
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text[:240]
            fallback_reason = f"External fee HTTP {exc.response.status_code}: {detail}"
            logger.warning(
                "external_fee_service_http_error",
                status_code=exc.response.status_code,
                detail=detail,
            )
        except Exception as exc:
            fallback_reason = f"External fee unreachable ({type(exc).__name__}): {exc}"
            logger.warning("external_fee_service_fallback", error=str(exc))

    # Calibrated baseline matching the Datasets synthetic pricing function (Section 6.3)
    comp_score = {"low": 1, "medium": 2, "high": 3}[care_complexity]
    tier_add = 12.0 if area_tier == "A" else (5.0 if area_tier == "B" else 0.0)
    shift_mult = {"day": 1.0, "flexible": 1.05, "night": 1.12, "overnight": 1.25}[shift_type]
    urgency_add = {"standard": 0.0, "soon": 35.0, "urgent": 75.0}[urgency]

    base_rate = 38.0
    comp_add = comp_score * 7.0
    meds_add = min(medication_count, 10) * 1.5
    spec_add = 8.0 if specialized else 0.0
    exp_add = min(experience_years, 15) * 0.7
    cert_add = min(certification_count, 5) * 2.5

    hourly_total = base_rate + tier_add + comp_add + meds_add + spec_add + exp_add + cert_add
    raw_total = hourly_total * hours * shift_mult + urgency_add
    median = round(min(max(raw_total, 250.0), 4500.0), 2)
    low = round(median * 0.88, 2)
    high = round(median * 1.14, 2)
    signal = compute_fee_signal(compared_amount, low, high) if compared_amount is not None else "within"

    # Explainable additive SHAP-style pricing drivers
    drivers_raw: list[tuple[str, float, str, str]] = [
        (
            "hours_per_shift",
            round(base_rate * hours, 2),
            f"{hours}h base shift duration",
            f"مدة الوردية الأساسية ({hours} ساعات)",
        ),
        (
            "care_complexity",
            round(comp_add * hours * shift_mult, 2),
            f"Care complexity level: {care_complexity}",
            f"مستوى تعقيد الرعاية: {care_complexity}",
        ),
        (
            "area_tier",
            round(tier_add * hours * shift_mult, 2),
            f"Area {area} (Tier {area_tier})",
            f"المنطقة {area} (الفئة {area_tier})",
        ),
        (
            "shift_type",
            round(hourly_total * hours * (shift_mult - 1.0), 2),
            f"Shift type multiplier: {shift_type}",
            f"معامل نوع الوردية: {shift_type}",
        ),
        (
            "specialized_skills",
            round(spec_add * hours * shift_mult, 2),
            "Specialized clinical support skills required",
            "يتطلب مهارات رعاية متخصصة",
        ),
        (
            "experience_and_certs",
            round((exp_add + cert_add) * hours * shift_mult, 2),
            f"Caregiver experience ({experience_years} yrs) & certifications ({certification_count})",
            f"خبرة مقدم الرعاية ({experience_years} سنوات) والشهادات ({certification_count})",
        ),
        (
            "medications",
            round(meds_add * hours * shift_mult, 2),
            f"Active medication schedule ({medication_count} medications)",
            f"جدول الأدوية النشط ({medication_count} أدوية)",
        ),
        (
            "urgency",
            round(urgency_add, 2),
            f"Booking urgency: {urgency}",
            f"استعجال الطلب: {urgency}",
        ),
    ]
    drivers = [
        PriceDriver(
            factor=factor,
            impact_egp=impact,
            description=desc_ar if lang == "ar" else desc_en,
        )
        for factor, impact, desc_en, desc_ar in sorted(
            drivers_raw,
            key=lambda x: abs(x[1]),
            reverse=True,
        )
        if abs(impact) > 0
    ][:5]

    baseline_notes: list[str] = []
    if payload.caregiver_experience_years is None:
        baseline_notes.append(f"Caregiver experience not provided: baseline assumed {experience_years} years.")
    if payload.certification_count is None:
        baseline_notes.append(f"Certifications not provided: baseline assumed {certification_count}.")
    if fallback_reason:
        baseline_notes.append("External fee model unavailable; returned calibrated local baseline estimate.")

    result = PriceResponse(
        low=low,
        median=median,
        high=high,
        currency="EGP",
        signal=signal,
        compared_amount_egp=compared_amount,
        area_median_baseline_egp=area_median,
        drivers=drivers,
        notes=baseline_notes,
        model_version=FEE_BASELINE_VERSION,
        source_mode="baseline_fallback",
        fallback_reason=fallback_reason,
        disclaimer=FEE_DISCLAIMER[lang],
    )

    await _log_fee_invocation(
        db,
        enabled=log_invocation,
        model_version=result.model_version,
        source_mode="baseline_fallback",
        actor_user_id=actor_user_id,
        entity_id=str(care_request.id) if care_request else None,
        latency_ms=(time.perf_counter() - t0) * 1000,
        success=fallback_reason is None,
        summary={"low": low, "median": median, "high": high, "signal": signal},
        error_message=fallback_reason,
    )
    return result


async def _log_fee_invocation(
    db: AsyncSession,
    *,
    enabled: bool,
    model_version: str,
    source_mode: str,
    actor_user_id: uuid.UUID | None,
    entity_id: str | None,
    latency_ms: float,
    success: bool,
    summary: dict,
    error_message: str | None = None,
) -> None:
    if not enabled:
        return
    db.add(
        MLInvocationLog(
            feature="fee",
            model_version=model_version,
            source_mode=source_mode,
            actor_user_id=actor_user_id,
            entity_id=entity_id,
            latency_ms=round(latency_ms, 2),
            success=success,
            validation_failed=False,
            score_summary_json=summary,
            error_message=error_message,
        )
    )


async def evaluate_offer_signal(
    db: AsyncSession,
    *,
    care_request: CareRequest,
    offer_rate_egp: Decimal,
    caregiver_experience_years: int = 5,
    certification_count: int = 1,
) -> str:
    """Lightweight helper used when caregivers submit offers (Section 9.3)."""
    res = await estimate_fee_recommendation(
        db,
        payload=PriceRequest(
            care_request_id=care_request.id,
            offer_rate_egp=offer_rate_egp,
            caregiver_experience_years=caregiver_experience_years,
            certification_count=certification_count,
        ),
        care_request=care_request,
        log_invocation=False,
    )
    return res.signal
