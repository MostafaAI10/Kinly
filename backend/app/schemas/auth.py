"""Authentication, JWT token, and user account schemas."""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.common import ORMModel

_PHONE_RE = re.compile(r"^\+?[0-9\s\-]{8,20}$")


class RegisterRequest(BaseModel):
    role: Literal["family", "caregiver"]
    full_name: str = Field(..., min_length=2, max_length=160)
    phone: str = Field(..., min_length=8, max_length=24)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    language: Literal["ar", "en"] = "ar"

    @field_validator("phone")
    @classmethod
    def _validate_phone(cls, v: str) -> str:
        cleaned = re.sub(r"[\s\-]", "", v.strip())
        if not _PHONE_RE.match(cleaned):
            raise ValueError("Phone number must contain 8-20 digits and optional leading '+'")
        return cleaned

    @field_validator("password")
    @classmethod
    def _validate_password_strength(cls, v: str) -> str:
        if not any(ch.isalpha() for ch in v) or not any(ch.isdigit() for ch in v):
            raise ValueError("Password must contain at least one letter and one digit")
        return v


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=3, max_length=255, description="Email or phone number")
    password: str = Field(..., min_length=1, max_length=128)


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(..., min_length=20)


class LogoutRequest(BaseModel):
    refresh_token: str | None = None


class VerifyContactRequest(BaseModel):
    channel: Literal["email", "phone"] = "email"
    code: str = Field(..., min_length=6, max_length=6)


class UserMeUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    language: Literal["ar", "en"] | None = None


class UserOut(ORMModel):
    id: uuid.UUID
    role: str
    full_name: str
    phone: str
    email: str
    language: str
    email_verified: bool
    phone_verified: bool
    is_active: bool
    is_suspended: bool
    created_at: datetime


class AuthTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_in: int
    user: UserOut
    # Returned ONLY in non-production environments to simplify testing & demo onboarding
    dev_verification_code: str | None = None
