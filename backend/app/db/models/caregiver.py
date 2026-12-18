"""Caregiver professional profiles and private verification documents."""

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
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class CaregiverProfile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "caregiver_profiles"
    __table_args__ = (
        CheckConstraint("area_tier IN ('A', 'B', 'C')", name="valid_area_tier"),
        CheckConstraint(
            "experience_years >= 0 AND experience_years <= 60",
            name="valid_experience_years",
        ),
        CheckConstraint("hourly_fee_egp >= 0", name="non_negative_hourly_fee"),
        CheckConstraint(
            "verification_status IN ('unsubmitted', 'pending', 'resubmission_required', 'verified', 'rejected')",
            name="valid_verification_status",
        ),
        CheckConstraint("rating_avg >= 0 AND rating_avg <= 5", name="valid_rating_avg"),
        CheckConstraint("response_rate >= 0 AND response_rate <= 1", name="valid_response_rate"),
        Index("ix_caregivers_status_area_fee", "verification_status", "area", "hourly_fee_egp"),
        Index("ix_caregivers_gov_status", "governorate", "verification_status"),
        Index("ix_caregivers_specialties_gin", "specialties", postgresql_using="gin"),
        Index("ix_caregivers_days_gin", "available_days", postgresql_using="gin"),
        Index("ix_caregivers_languages_gin", "languages", postgresql_using="gin"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    external_ref: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)

    area: Mapped[str] = mapped_column(String(80), nullable=False, default="Nasr City")
    governorate: Mapped[str] = mapped_column(String(80), nullable=False, default="Cairo")
    area_tier: Mapped[str] = mapped_column(String(4), nullable=False, default="A")
    experience_years: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)

    specialties: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
    certifications: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
    available_days: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
    available_shift_types: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
    languages: Mapped[list[str]] = mapped_column(
        ARRAY(Text),
        nullable=False,
        default=lambda: ["Arabic"],
    )

    hourly_fee_egp: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0.00"))
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    past_cases_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="unsubmitted",
        server_default="unsubmitted",
    )
    verification_rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    rating_avg: Mapped[Decimal] = mapped_column(Numeric(3, 2), nullable=False, default=Decimal("0.00"))
    rating_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    response_rate: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False, default=Decimal("1.000"))
    past_case_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Relationships
    user = relationship("User", back_populates="caregiver_profile")
    verification_documents = relationship(
        "VerificationDocument",
        back_populates="caregiver",
        cascade="all, delete-orphan",
    )


class VerificationDocument(UUIDPrimaryKeyMixin, Base):
    """Stores metadata for private encrypted Syndicate ID and National ID uploads.

    Per Section 11.2:
    - Never store readable National ID numbers in the database.
    - Blobs live exclusively in a private S3/MinIO bucket.
    - Visible only to verified admins via short-lived signed URLs.
    - Retention policy purges the storage object upon final decision (`purged_at`).
    """

    __tablename__ = "verification_documents"
    __table_args__ = (
        CheckConstraint(
            "document_type IN ('syndicate_id', 'national_id')",
            name="valid_document_type",
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'resubmission_required')",
            name="valid_verification_doc_status",
        ),
        Index("ix_verif_docs_caregiver_type", "caregiver_id", "document_type"),
        Index("ix_verif_docs_status_created", "status", "created_at"),
    )

    caregiver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("caregiver_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    document_type: Mapped[str] = mapped_column(String(32), nullable=False)
    storage_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False)

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    review_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    caregiver = relationship("CaregiverProfile", back_populates="verification_documents")
