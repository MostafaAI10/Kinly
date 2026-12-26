"""Care requests, invitations, caregiver offers, and bookings schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import ORMModel


class CareRequestCreate(BaseModel):
    care_file_id: uuid.UUID
    start_date: date
    end_date: date
    requested_days: list[Literal["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]] = Field(
        ...,
        min_length=1,
    )
    requested_shift_type: Literal["day", "night", "overnight", "flexible"]
    hours_per_shift: int = Field(..., ge=1, le=24)
    required_skills: list[str] = Field(..., min_length=1, max_length=15)
    max_distance_km: int = Field(default=15, ge=1, le=100)
    budget_egp: Decimal = Field(..., gt=0, le=100000)
    urgency: Literal["standard", "soon", "urgent"] = "standard"
    area: str | None = Field(default=None, max_length=80)
    governorate: str | None = Field(default=None, max_length=80)
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _check_dates(self) -> CareRequestCreate:
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        return self


class CareRequestUpdate(BaseModel):
    status: Literal["open", "closed", "cancelled"] | None = None
    budget_egp: Decimal | None = Field(default=None, gt=0, le=100000)
    notes: str | None = Field(default=None, max_length=2000)


class CareRequestOut(ORMModel):
    id: uuid.UUID
    external_ref: str | None = None
    care_file_id: uuid.UUID
    family_id: uuid.UUID
    area: str
    governorate: str
    area_tier: str
    start_date: date
    end_date: date
    requested_days: list[str]
    requested_shift_type: str
    hours_per_shift: int
    required_skills: list[str]
    max_distance_km: int
    budget_egp: Decimal
    urgency: str
    notes: str | None
    status: str
    created_at: datetime
    updated_at: datetime


class InvitationCreate(BaseModel):
    caregiver_id: uuid.UUID
    message: str | None = Field(default=None, max_length=1000)
    shown_rank: int | None = Field(default=None, ge=1, le=100)


class InvitationOut(ORMModel):
    id: uuid.UUID
    request_id: uuid.UUID
    caregiver_id: uuid.UUID
    invited_by_user_id: uuid.UUID
    message: str | None
    status: str
    created_at: datetime


class OfferCreate(BaseModel):
    rate_egp: Decimal = Field(..., gt=0, le=100000)
    proposed_schedule: str | None = Field(default=None, max_length=1000)
    message: str | None = Field(default=None, max_length=1500)


class OfferOut(ORMModel):
    id: uuid.UUID
    request_id: uuid.UUID
    caregiver_id: uuid.UUID
    rate_egp: Decimal
    proposed_schedule: str | None
    message: str | None
    fee_signal: str | None
    status: str
    responded_at: datetime | None
    created_at: datetime
    updated_at: datetime


class BookingOut(ORMModel):
    id: uuid.UUID
    request_id: uuid.UUID
    offer_id: uuid.UUID
    care_file_id: uuid.UUID
    family_id: uuid.UUID
    caregiver_id: uuid.UUID
    start_at: datetime
    end_at: datetime
    agreed_rate_egp: Decimal
    agreed_schedule: str | None = None
    status: str
    completed_at: datetime | None
    cancelled_at: datetime | None
    cancellation_reason: str | None
    created_at: datetime
    updated_at: datetime


class BookingAcceptResponse(BaseModel):
    booking: BookingOut
    offer: OfferOut
    access_grant_id: uuid.UUID
    access_starts_at: datetime
    access_expires_at: datetime
    conversation_id: uuid.UUID


class BookingCancelRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)
