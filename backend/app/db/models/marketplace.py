"""Care requests, caregiver invitations, offers, and bookings."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class CareRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "care_requests"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="valid_request_dates"),
        CheckConstraint(
            "requested_shift_type IN ('day', 'night', 'overnight', 'flexible')",
            name="valid_shift_type",
        ),
        CheckConstraint("hours_per_shift >= 1 AND hours_per_shift <= 24", name="valid_hours"),
        CheckConstraint("max_distance_km >= 1 AND max_distance_km <= 100", name="valid_distance"),
        CheckConstraint("budget_egp > 0", name="positive_budget"),
        CheckConstraint("urgency IN ('standard', 'soon', 'urgent')", name="valid_urgency"),
        CheckConstraint(
            "status IN ('open', 'matched', 'closed', 'cancelled')",
            name="valid_request_status",
        ),
        Index("ix_care_requests_status_area", "status", "area", "created_at"),
        Index("ix_care_requests_family_status", "family_id", "status"),
        Index("ix_care_requests_skills_gin", "required_skills", postgresql_using="gin"),
    )

    external_ref: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    care_file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("care_files.id", ondelete="CASCADE"),
        nullable=False,
    )
    family_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )

    area: Mapped[str] = mapped_column(String(80), nullable=False)
    governorate: Mapped[str] = mapped_column(String(80), nullable=False)
    area_tier: Mapped[str] = mapped_column(String(4), nullable=False, default="B")

    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    requested_days: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
    requested_shift_type: Mapped[str] = mapped_column(String(24), nullable=False)
    hours_per_shift: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    required_skills: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
    max_distance_km: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=15)
    budget_egp: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    urgency: Mapped[str] = mapped_column(String(16), nullable=False, default="standard")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="open", server_default="open")


class CareRequestInvitation(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "care_request_invitations"
    __table_args__ = (
        UniqueConstraint("request_id", "caregiver_id", name="uq_invitation_request_caregiver"),
        CheckConstraint(
            "status IN ('pending', 'accepted', 'declined', 'expired')",
            name="valid_invitation_status",
        ),
        Index("ix_invitations_caregiver_status", "caregiver_id", "status"),
    )

    request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("care_requests.id", ondelete="CASCADE"),
        nullable=False,
    )
    caregiver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("caregiver_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    invited_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class Offer(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "offers"
    __table_args__ = (
        UniqueConstraint("request_id", "caregiver_id", name="uq_offer_request_caregiver"),
        CheckConstraint("rate_egp > 0", name="positive_offer_rate"),
        CheckConstraint(
            "fee_signal IS NULL OR fee_signal IN ('below', 'within', 'above')",
            name="valid_fee_signal",
        ),
        CheckConstraint(
            "status IN ('pending', 'accepted', 'declined', 'withdrawn')",
            name="valid_offer_status",
        ),
        Index("ix_offers_request_status", "request_id", "status"),
        Index("ix_offers_caregiver_status", "caregiver_id", "status"),
    )

    request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("care_requests.id", ondelete="CASCADE"),
        nullable=False,
    )
    caregiver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("caregiver_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    rate_egp: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    proposed_schedule: Mapped[str | None] = mapped_column(Text, nullable=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    fee_signal: Mapped[str | None] = mapped_column(String(16), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Booking(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint("end_at > start_at", name="valid_booking_window"),
        CheckConstraint("agreed_rate_egp > 0", name="positive_agreed_rate"),
        CheckConstraint(
            "status IN ('confirmed', 'in_progress', 'completed', 'cancelled')",
            name="valid_booking_status",
        ),
        Index("ix_bookings_family_status", "family_id", "status"),
        Index("ix_bookings_caregiver_status", "caregiver_id", "status"),
        Index("ix_bookings_caregiver_window", "caregiver_id", "status", "start_at", "end_at"),
        Index("ix_bookings_care_file_status", "care_file_id", "status"),
    )

    request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("care_requests.id", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )
    offer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("offers.id", ondelete="RESTRICT"),
        unique=True,
        nullable=False,
    )
    care_file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("care_files.id", ondelete="RESTRICT"),
        nullable=False,
    )
    family_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    caregiver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("caregiver_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )

    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    agreed_rate_egp: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    agreed_schedule: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="confirmed")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancellation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
