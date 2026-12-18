"""Visit logs, grounded handoff summaries, and post-booking caregiver ratings."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDPrimaryKeyMixin


class VisitNote(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "visit_notes"
    __table_args__ = (
        CheckConstraint(
            "status_tag IN ('unchanged', 'improved', 'needs_follow_up', 'not_recorded')",
            name="valid_visit_status_tag",
        ),
        CheckConstraint("language IN ('ar', 'en')", name="valid_visit_language"),
        CheckConstraint(
            "urgency_level IN ('none', 'low', 'medium', 'high')",
            name="valid_visit_urgency",
        ),
        Index("ix_visit_notes_care_file_visited", "care_file_id", "visited_at"),
        Index("ix_visit_notes_booking_visited", "booking_id", "visited_at"),
    )

    external_ref: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    care_file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("care_files.id", ondelete="CASCADE"),
        nullable=False,
    )
    booking_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("bookings.id", ondelete="SET NULL"),
        nullable=True,
    )
    caregiver_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("caregiver_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )

    visited_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(48), nullable=False, default="routine_visit")
    status_tag: Mapped[str] = mapped_column(String(32), nullable=False, default="unchanged")
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="ar")
    free_text: Mapped[str] = mapped_column(Text, nullable=False)
    tasks_completed: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
    medications_given: Mapped[list[dict]] = mapped_column(JSONB, nullable=False, default=list)
    vitals: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Stretch feature (Section 5.3): non-diagnostic informational red-flag tagging
    red_flags: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
    urgency_level: Mapped[str] = mapped_column(String(16), nullable=False, default="none")

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class HandoffSummary(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "handoff_summaries"
    __table_args__ = (
        CheckConstraint("language IN ('ar', 'en')", name="valid_handoff_language"),
        CheckConstraint("window_size >= 1 AND window_size <= 50", name="valid_handoff_window"),
        Index("ix_handoff_care_file_created", "care_file_id", "created_at"),
    )

    care_file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("care_files.id", ondelete="CASCADE"),
        nullable=False,
    )
    generated_for_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="ar")
    window_size: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=10)
    output_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    source_note_ids: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
    valid_source_reference_rate: Mapped[Decimal] = mapped_column(
        Numeric(4, 3),
        nullable=False,
        default=Decimal("1.000"),
    )
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    pii_redactions_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    disclaimer: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class Rating(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "ratings"
    __table_args__ = (
        CheckConstraint("score >= 1 AND score <= 5", name="valid_rating_score"),
        Index("ix_ratings_caregiver_created", "caregiver_id", "created_at"),
    )

    booking_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("bookings.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    family_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    caregiver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("caregiver_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    score: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
