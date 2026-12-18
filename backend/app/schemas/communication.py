"""In-app messaging, notifications, moderation reports, and admin governance schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class ConversationCreate(BaseModel):
    caregiver_id: uuid.UUID | None = None
    family_id: uuid.UUID | None = None
    request_id: uuid.UUID | None = None
    booking_id: uuid.UUID | None = None


class ConversationOut(ORMModel):
    id: uuid.UUID
    family_id: uuid.UUID
    caregiver_id: uuid.UUID
    request_id: uuid.UUID | None
    booking_id: uuid.UUID | None
    last_message_at: datetime | None
    created_at: datetime


class MessageCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=3000)


class MessageOut(ORMModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    sender_id: uuid.UUID
    content: str
    read_at: datetime | None
    created_at: datetime


class NotificationOut(ORMModel):
    id: uuid.UUID
    user_id: uuid.UUID
    notification_type: str
    title_en: str
    title_ar: str
    body_en: str
    body_ar: str
    entity_type: str | None
    entity_id: str | None
    is_read: bool
    read_at: datetime | None
    created_at: datetime


class ModerationReportCreate(BaseModel):
    target_user_id: uuid.UUID
    booking_id: uuid.UUID | None = None
    category: Literal[
        "identity_concern",
        "no_show",
        "unprofessional_conduct",
        "privacy_breach",
        "billing_dispute",
        "other",
    ]
    description: str = Field(..., min_length=10, max_length=2500)


class ModerationReportUpdate(BaseModel):
    status: Literal["investigating", "resolved", "dismissed"]
    resolution_notes: str | None = Field(default=None, max_length=2000)


class ModerationReportOut(ORMModel):
    id: uuid.UUID
    reporter_user_id: uuid.UUID
    target_user_id: uuid.UUID
    booking_id: uuid.UUID | None
    category: str
    description: str
    status: str
    resolution_notes: str | None
    resolved_by_user_id: uuid.UUID | None
    resolved_at: datetime | None
    created_at: datetime


class UserSuspensionRequest(BaseModel):
    reason: str = Field(..., min_length=5, max_length=1000)


class AuditLogOut(ORMModel):
    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    actor_role: str | None
    action: str
    resource_type: str
    resource_id: str | None
    outcome: str
    ip_address: str | None
    request_id: str | None
    metadata_json: dict[str, Any]
    created_at: datetime
