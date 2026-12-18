"""Visit logs, vitals, chronological care history timeline, and caregiver rating schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class VitalsInput(BaseModel):
    systolic_bp: int | None = Field(default=None, ge=50, le=260)
    diastolic_bp: int | None = Field(default=None, ge=30, le=180)
    heart_rate_bpm: int | None = Field(default=None, ge=30, le=220)
    temperature_c: float | None = Field(default=None, ge=34.0, le=43.0)
    spo2_pct: int | None = Field(default=None, ge=50, le=100)
    blood_glucose_mgdl: int | None = Field(default=None, ge=20, le=700)


class MedicationGivenItem(BaseModel):
    medication_id: uuid.UUID | None = None
    name: str = Field(..., min_length=1, max_length=160)
    dose: str | None = Field(default=None, max_length=120)
    given: bool = True
    time_given: str | None = Field(default=None, max_length=32)
    notes: str | None = Field(default=None, max_length=500)


class VisitNoteCreate(BaseModel):
    visited_at: datetime | None = None
    event_type: str = Field(default="routine_visit", max_length=48)
    status_tag: Literal["unchanged", "improved", "needs_follow_up", "not_recorded"] = "unchanged"
    language: Literal["ar", "en"] = "ar"
    free_text: str = Field(..., min_length=3, max_length=5000)
    tasks_completed: list[str] = Field(default_factory=list, max_length=30)
    medications_given: list[MedicationGivenItem] = Field(default_factory=list, max_length=30)
    vitals: VitalsInput | None = None


class VisitNoteOut(ORMModel):
    id: uuid.UUID
    external_ref: str | None = None
    care_file_id: uuid.UUID
    booking_id: uuid.UUID | None
    caregiver_id: uuid.UUID | None
    visited_at: datetime
    event_type: str
    status_tag: str
    language: str
    free_text: str
    tasks_completed: list[str]
    medications_given: list[dict[str, Any]]
    vitals: dict[str, Any] | None
    red_flags: list[str]
    urgency_level: str
    red_flag_disclaimer: str | None = None
    created_at: datetime


class CareHistoryTimelineItem(BaseModel):
    item_type: Literal["visit_note", "medication", "handoff_summary"]
    item_id: uuid.UUID
    external_ref: str | None = None
    occurred_at: datetime
    summary: str
    details: dict[str, Any]


class CareHistoryResponse(BaseModel):
    care_file_id: uuid.UUID
    patient_pseudonym: str
    total_visits: int
    total_items: int
    timeline: list[CareHistoryTimelineItem]


class RatingCreate(BaseModel):
    score: int = Field(..., ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1500)


class RatingOut(ORMModel):
    id: uuid.UUID
    booking_id: uuid.UUID
    family_id: uuid.UUID
    caregiver_id: uuid.UUID
    score: int
    comment: str | None
    created_at: datetime
