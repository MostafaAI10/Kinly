"""Care file, medication schedule, and time-limited access grant schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel


class CareFileCreate(BaseModel):
    patient_pseudonym: str = Field(..., min_length=2, max_length=120)
    patient_age_band: Literal["under-60", "60-69", "70-79", "80-89", "90+"]
    conditions: list[str] = Field(default_factory=list, max_length=25)
    mobility_level: Literal["independent", "needs_some_support", "needs_substantial_support"]
    care_complexity: Literal["low", "medium", "high"] = "medium"
    preferred_language: str = Field(default="Arabic", max_length=32)
    area: str = Field(..., min_length=2, max_length=80)
    governorate: str | None = Field(default=None, max_length=80)
    allergies: str | None = Field(default=None, max_length=1000)
    dietary_notes: str | None = Field(default=None, max_length=1000)
    routine_notes: str | None = Field(default=None, max_length=1500)
    comfort_notes: str | None = Field(default=None, max_length=1500)
    special_instructions: str | None = Field(default=None, max_length=2000)
    consent_flag: bool = Field(
        ...,
        description="Must be true: records explicit family authorization to share care information per Section 4.3 & 11.1.",
    )

    @field_validator("consent_flag")
    @classmethod
    def _require_consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Explicit family consent (consent_flag=true) is required before creating a care file.")
        return v


class CareFileUpdate(BaseModel):
    patient_pseudonym: str | None = Field(default=None, min_length=2, max_length=120)
    patient_age_band: Literal["under-60", "60-69", "70-79", "80-89", "90+"] | None = None
    conditions: list[str] | None = Field(default=None, max_length=25)
    mobility_level: Literal["independent", "needs_some_support", "needs_substantial_support"] | None = None
    care_complexity: Literal["low", "medium", "high"] | None = None
    preferred_language: str | None = Field(default=None, max_length=32)
    area: str | None = Field(default=None, min_length=2, max_length=80)
    governorate: str | None = Field(default=None, max_length=80)
    allergies: str | None = Field(default=None, max_length=1000)
    dietary_notes: str | None = Field(default=None, max_length=1000)
    routine_notes: str | None = Field(default=None, max_length=1500)
    comfort_notes: str | None = Field(default=None, max_length=1500)
    special_instructions: str | None = Field(default=None, max_length=2000)


class MedicationCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    dose: str = Field(..., min_length=1, max_length=120)
    schedule: str = Field(..., min_length=1, max_length=160)
    status: Literal["active", "changed", "discontinued"] = "active"
    effective_date: date | None = None
    notes: str | None = Field(default=None, max_length=1000)
    source_note_id: uuid.UUID | None = None


class MedicationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    dose: str | None = Field(default=None, min_length=1, max_length=120)
    schedule: str | None = Field(default=None, min_length=1, max_length=160)
    status: Literal["active", "changed", "discontinued"] | None = None
    effective_date: date | None = None
    notes: str | None = Field(default=None, max_length=1000)


class MedicationOut(ORMModel):
    id: uuid.UUID
    external_ref: str | None = None
    care_file_id: uuid.UUID
    name: str
    dose: str
    schedule: str
    status: str
    effective_date: date | None
    notes: str | None
    source_note_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class CareFileOut(ORMModel):
    id: uuid.UUID
    external_ref: str | None = None
    family_id: uuid.UUID
    patient_pseudonym: str
    patient_age_band: str
    conditions: list[str]
    mobility_level: str
    care_complexity: str
    preferred_language: str
    area: str
    governorate: str
    allergies: str | None
    dietary_notes: str | None
    routine_notes: str | None
    comfort_notes: str | None
    special_instructions: str | None
    consent_flag: bool
    consent_recorded_at: datetime
    consent_version: str
    medications: list[MedicationOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class AccessGrantCreate(BaseModel):
    caregiver_id: uuid.UUID
    starts_at: datetime | None = None
    expires_at: datetime


class AccessRevokeRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class AccessGrantOut(ORMModel):
    id: uuid.UUID
    care_file_id: uuid.UUID
    caregiver_id: uuid.UUID
    booking_id: uuid.UUID | None
    granted_by_user_id: uuid.UUID
    starts_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    revoke_reason: str | None
    is_currently_active: bool = False
    created_at: datetime
