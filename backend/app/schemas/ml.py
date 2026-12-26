"""AI/ML integration contracts aligned with Kinly Report Section 6 & README Section 5."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


# --- 6.1 Caregiver Matching & Ranking ---
class MatchRequest(BaseModel):
    care_request_id: uuid.UUID
    top_n: int = Field(default=10, ge=1, le=50)
    language: Literal["ar", "en"] = "en"
    record_impressions: bool = True


class MatchCandidateResult(BaseModel):
    caregiver_id: uuid.UUID
    external_ref: str | None = None
    full_name: str | None = None
    area: str
    hourly_fee_egp: Decimal
    rating_avg: Decimal
    score: float = Field(..., ge=0.0, le=1.0)
    rank: int = Field(..., ge=1)
    reasons: list[str]
    feature_snapshot: dict[str, float | int | str] = Field(default_factory=dict)


class MatchResponse(BaseModel):
    care_request_id: uuid.UUID
    model_version: str
    source_mode: Literal["external_service", "external_rule_fallback", "baseline_fallback"]
    eligible_count: int
    total_verified_evaluated: int
    disclaimer: str
    fallback_reason: str | None = None
    results: list[MatchCandidateResult]


class MatchFeedbackCreate(BaseModel):
    request_id: uuid.UUID
    caregiver_id: uuid.UUID
    shown_rank: int | None = Field(default=None, ge=1, le=100)
    predicted_score: Decimal | None = Field(default=None, ge=0, le=1)
    model_version: str | None = Field(default=None, max_length=64)
    action: Literal["viewed", "invited", "accepted", "declined"]


class MatchFeedbackOut(ORMModel):
    id: uuid.UUID
    request_id: uuid.UUID
    caregiver_id: uuid.UUID
    actor_user_id: uuid.UUID
    shown_rank: int | None
    predicted_score: Decimal | None
    model_version: str | None
    action: str
    created_at: datetime


# --- 6.2 Care-History Handoff Summary ---
class HandoffRequest(BaseModel):
    language: Literal["ar", "en"] = "ar"
    window: int = Field(default=10, ge=1, le=50)


class HandoffStatement(BaseModel):
    text: str
    source_note_ids: list[str] = Field(default_factory=list)


class HandoffResponse(BaseModel):
    handoff_id: uuid.UUID
    care_file_id: uuid.UUID
    language: Literal["ar", "en"]
    window: int
    current_status: list[HandoffStatement]
    medication_changes: list[HandoffStatement]
    watch_items: list[HandoffStatement]
    changes_since_last_visit: list[HandoffStatement]
    open_questions: list[HandoffStatement]
    sources: list[str]
    valid_source_reference_rate: float
    pii_redactions_count: int
    model_version: str
    source_mode: Literal["external_service", "external_llm", "baseline_fallback"]
    disclaimer: str
    created_at: datetime


class HandoffSummaryListItem(ORMModel):
    id: uuid.UUID
    care_file_id: uuid.UUID
    language: str
    window_size: int
    source_note_ids: list[str]
    valid_source_reference_rate: Decimal
    model_version: str
    pii_redactions_count: int
    disclaimer: str
    output_json: dict
    created_at: datetime


# --- 6.3 Fee Recommendation ---
class PriceRequest(BaseModel):
    care_request_id: uuid.UUID | None = None
    offer_rate_egp: Decimal | None = Field(default=None, gt=0)
    # Optional ad-hoc fields if predicting before creating a CareRequest
    area: str | None = Field(default=None, max_length=80)
    governorate: str | None = Field(default=None, max_length=80)
    hours_per_shift: int | None = Field(default=None, ge=1, le=24)
    shift_type: Literal["day", "night", "overnight", "flexible"] | None = None
    care_complexity: Literal["low", "medium", "high"] | None = None
    medication_count: int | None = Field(default=None, ge=0, le=50)
    specialized_skill_required: bool | None = None
    caregiver_experience_years: int | None = Field(default=None, ge=0, le=60)
    certification_count: int | None = Field(default=None, ge=0, le=20)
    urgency: Literal["standard", "soon", "urgent"] | None = None
    language: Literal["ar", "en"] = "en"


class PriceDriver(BaseModel):
    factor: str
    impact_egp: float
    description: str


class PriceResponse(BaseModel):
    low: float
    median: float
    high: float
    currency: Literal["EGP"] = "EGP"
    signal: Literal["below", "within", "above"]
    compared_amount_egp: float | None = None
    area_median_baseline_egp: float | None = None
    drivers: list[PriceDriver]
    notes: list[str] = Field(default_factory=list)
    model_version: str
    source_mode: Literal["external_service", "external_rule_fallback", "baseline_fallback"]
    fallback_reason: str | None = None
    disclaimer: str
