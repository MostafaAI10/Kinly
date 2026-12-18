"""Care files, medication schedules, and time-limited case-based access grants."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class CareFile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "care_files"
    __table_args__ = (
        CheckConstraint(
            "patient_age_band IN ('under-60', '60-69', '70-79', '80-89', '90+')",
            name="valid_age_band",
        ),
        CheckConstraint(
            "mobility_level IN ('independent', 'needs_some_support', 'needs_substantial_support')",
            name="valid_mobility_level",
        ),
        CheckConstraint(
            "care_complexity IN ('low', 'medium', 'high')",
            name="valid_care_complexity",
        ),
        CheckConstraint("consent_flag = true", name="consent_must_be_recorded"),
        Index("ix_care_files_family_archived", "family_id", "is_archived"),
        Index("ix_care_files_area", "area"),
    )

    external_ref: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    family_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    patient_pseudonym: Mapped[str] = mapped_column(String(120), nullable=False)
    patient_age_band: Mapped[str] = mapped_column(String(16), nullable=False)
    conditions: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
    mobility_level: Mapped[str] = mapped_column(String(40), nullable=False)
    care_complexity: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    preferred_language: Mapped[str] = mapped_column(String(32), nullable=False, default="Arabic")
    area: Mapped[str] = mapped_column(String(80), nullable=False)
    governorate: Mapped[str] = mapped_column(String(80), nullable=False)

    allergies: Mapped[str | None] = mapped_column(Text, nullable=True)
    dietary_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    routine_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    comfort_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    special_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)

    consent_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    consent_recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    consent_version: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="pdpl-eg-2020-v1",
        server_default="pdpl-eg-2020-v1",
    )
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")

    # Relationships
    medications = relationship(
        "Medication",
        back_populates="care_file",
        cascade="all, delete-orphan",
    )
    access_grants = relationship(
        "CareFileAccessGrant",
        back_populates="care_file",
        cascade="all, delete-orphan",
    )


class Medication(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "medications"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'changed', 'discontinued')",
            name="valid_medication_status",
        ),
        Index("ix_medications_care_file_status", "care_file_id", "status"),
    )

    external_ref: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    care_file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("care_files.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    dose: Mapped[str] = mapped_column(String(120), nullable=False)
    schedule: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_note_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("visit_notes.id", ondelete="SET NULL", use_alter=True, name="fk_medications_source_note"),
        nullable=True,
    )

    care_file = relationship("CareFile", back_populates="medications")


class CareFileAccessGrant(UUIDPrimaryKeyMixin, Base):
    """Explicit time-limited, case-based authorization granting a caregiver access to a care file."""

    __tablename__ = "care_file_access_grants"
    __table_args__ = (
        CheckConstraint("expires_at > starts_at", name="valid_access_window"),
        Index(
            "ix_care_file_access_lookup",
            "care_file_id",
            "caregiver_id",
            "expires_at",
        ),
    )

    care_file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("care_files.id", ondelete="CASCADE"),
        nullable=False,
    )
    caregiver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("caregiver_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    booking_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("bookings.id", ondelete="CASCADE"),
        nullable=True,
    )
    granted_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    revoke_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    care_file = relationship("CareFile", back_populates="access_grants")
