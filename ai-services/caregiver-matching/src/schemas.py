"""Request / response contract. Matches the payload sent by the platform back end."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

Day = Literal["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
Shift = Literal["day", "night", "overnight", "flexible"]
Text = Field(..., min_length=1, max_length=80)


class CareNeed(BaseModel):
    area: str = Text
    governorate: str = Text
    required_skills: list[str] = Field(default_factory=list, max_length=50)
    requested_days: list[Day] = Field(default_factory=list)
    requested_shift_type: Shift
    hours_per_shift: int = Field(..., ge=1, le=24)
    max_distance_km: float = Field(..., gt=0, le=100)
    budget_egp: float = Field(..., gt=0, le=1_000_000, allow_inf_nan=False, description="Budget for one shift")
    patient_language: str = Field("Arabic", max_length=40)


class Candidate(BaseModel):
    caregiver_id: str = Field(..., min_length=1, max_length=64)
    area: str = Text
    governorate: str = Text
    experience_years: int = Field(..., ge=0, le=60)
    specialties: list[str] = Field(default_factory=list, max_length=50)
    available_days: list[Day] = Field(default_factory=list)
    available_shift_types: list[Shift] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list, max_length=10)
    hourly_fee_egp: float = Field(0, ge=0, le=100_000, allow_inf_nan=False, description="0 = not set")
    rating: float = Field(0, ge=0, le=5, description="0 = not yet rated")
    response_rate: float = Field(1, ge=0, le=1)
    past_case_count: int = Field(0, ge=0)
    verification_status: Optional[str] = Field(None, description="If sent, only 'verified' is ranked")


class MatchRequest(BaseModel):
    model_config = ConfigDict(json_schema_extra={"example": {
        "care_request_id": "550e8400-e29b-41d4-a716-446655440000", "top_n": 5, "language": "en",
        "request": {"area": "Nasr City", "governorate": "Cairo",
                    "required_skills": ["medication_reminders", "mobility_support"],
                    "requested_days": ["Mon", "Wed", "Sat"], "requested_shift_type": "day",
                    "hours_per_shift": 8, "max_distance_km": 15, "budget_egp": 700, "patient_language": "Arabic"},
        "candidates": [{"caregiver_id": "660e8400-e29b-41d4-a716-446655440111", "area": "Nasr City",
                        "governorate": "Cairo", "experience_years": 9,
                        "specialties": ["medication_reminders", "mobility_support"],
                        "available_days": ["Mon", "Tue", "Wed", "Sat"], "available_shift_types": ["day", "flexible"],
                        "languages": ["Arabic", "English"], "hourly_fee_egp": 240, "rating": 4.85,
                        "response_rate": 0.92, "past_case_count": 32}]}})

    care_request_id: str = Field(..., min_length=1, max_length=64)
    top_n: int = Field(10, ge=1, le=50)
    language: Literal["ar", "en"] = "en"
    request: Optional[CareNeed] = None
    candidates: Optional[list[Candidate]] = Field(None, max_length=5000)

    @model_validator(mode="after")
    def check(self):
        if (self.request is None) != (self.candidates is None):
            raise ValueError("send both 'request' and 'candidates', or neither (demo mode)")
        ids = [c.caregiver_id for c in self.candidates or []]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate caregiver_id in candidates")
        return self


class MatchResult(BaseModel):
    caregiver_id: str
    score: float = Field(..., ge=0, le=1)
    reasons: list[str]


class MatchResponse(BaseModel):
    care_request_id: str
    model_version: str
    source_mode: Literal["learned_model", "rule_fallback"]
    eligible_count: int
    disclaimer: str
    results: list[MatchResult]
