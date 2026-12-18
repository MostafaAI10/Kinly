"""Caregiver profile and private identity verification schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class CaregiverProfileUpdate(BaseModel):
    area: str | None = Field(default=None, min_length=2, max_length=80)
    governorate: str | None = Field(default=None, min_length=2, max_length=80)
    experience_years: int | None = Field(default=None, ge=0, le=60)
    specialties: list[str] | None = Field(default=None, max_length=20)
    certifications: list[str] | None = Field(default=None, max_length=20)
    available_days: list[Literal["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]] | None = None
    available_shift_types: list[Literal["day", "night", "overnight", "flexible"]] | None = None
    languages: list[str] | None = Field(default=None, min_length=1, max_length=5)
    hourly_fee_egp: Decimal | None = Field(default=None, ge=0, le=10000)
    bio: str | None = Field(default=None, max_length=2000)
    past_cases_summary: str | None = Field(default=None, max_length=2000)


class CaregiverPublicOut(ORMModel):
    """Caregiver profile view returned to families (NEVER includes verification documents)."""

    id: uuid.UUID
    user_id: uuid.UUID
    external_ref: str | None = None
    full_name: str | None = None
    area: str
    governorate: str
    area_tier: str
    experience_years: int
    specialties: list[str]
    certifications: list[str]
    available_days: list[str]
    available_shift_types: list[str]
    languages: list[str]
    hourly_fee_egp: Decimal
    bio: str | None
    past_cases_summary: str | None
    verification_status: str
    is_verified: bool = False
    verified_at: datetime | None = None
    rating_avg: Decimal
    rating_count: int
    response_rate: Decimal
    past_case_count: int


class CaregiverMeOut(CaregiverPublicOut):
    verification_rejection_reason: str | None = None
    updated_at: datetime


class VerificationDocumentOut(ORMModel):
    id: uuid.UUID
    caregiver_id: uuid.UUID
    document_type: str
    original_filename: str
    content_type: str
    file_size_bytes: int
    sha256_checksum: str
    status: str
    reviewer_id: uuid.UUID | None = None
    review_reason: str | None = None
    reviewed_at: datetime | None = None
    purged_at: datetime | None = None
    created_at: datetime


class AdminVerificationSubmissionOut(BaseModel):
    caregiver_id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    email: str
    area: str
    governorate: str
    experience_years: int
    verification_status: str
    verification_rejection_reason: str | None = None
    documents: list[VerificationDocumentOut]


class AdminVerificationDecisionRequest(BaseModel):
    decision: Literal["approve", "reject", "resubmit"]
    reason: str | None = Field(default=None, max_length=1000)


class AdminSignedUrlResponse(BaseModel):
    document_id: uuid.UUID
    document_type: str
    signed_url: str
    expires_in_seconds: int
    warning: str = "Restricted admin preview URL. Do not share or store publicly."
