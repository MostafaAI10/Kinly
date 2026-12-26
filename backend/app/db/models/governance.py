"""Audit logging, moderation reports, ML feedback loop, ML telemetry, and pricing baselines."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, UUIDPrimaryKeyMixin


class AuditLog(UUIDPrimaryKeyMixin, Base):
    """Immutable audit trail for care-file access, verification review, and auth/admin actions."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        CheckConstraint("outcome IN ('allowed', 'denied', 'error')", name="valid_audit_outcome"),
        Index("ix_audit_logs_resource", "resource_type", "resource_id", "created_at"),
        Index("ix_audit_logs_actor", "actor_user_id", "created_at"),
        Index("ix_audit_logs_action", "action", "created_at"),
    )

    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_role: Mapped[str | None] = mapped_column(String(24), nullable=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(48), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    outcome: Mapped[str] = mapped_column(String(24), nullable=False, default="allowed")
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class ModerationReport(UUIDPrimaryKeyMixin, Base):
    """User-filed disputes and safety reports reviewed by Platform Administrators (Section 4.4)."""

    __tablename__ = "moderation_reports"
    __table_args__ = (
        CheckConstraint(
            "status IN ('open', 'investigating', 'resolved', 'dismissed')",
            name="valid_report_status",
        ),
        Index("ix_moderation_reports_status_created", "status", "created_at"),
    )

    reporter_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    target_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    booking_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("bookings.id", ondelete="SET NULL"),
        nullable=True,
    )
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="open")
    resolution_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class MatchFeedback(UUIDPrimaryKeyMixin, Base):
    """Stores shown ranks and user actions to power the ranker retraining loop (Section 7.1, 8.3, 9.6)."""

    __tablename__ = "match_feedback"
    __table_args__ = (
        CheckConstraint(
            "action IN ('shown', 'viewed', 'invited', 'accepted', 'declined')",
            name="valid_match_feedback_action",
        ),
        Index("ix_match_feedback_request_caregiver", "request_id", "caregiver_id"),
        Index("ix_match_feedback_action_created", "action", "created_at"),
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
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    shown_rank: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    predicted_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    model_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    action: Mapped[str] = mapped_column(String(24), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class MLInvocationLog(UUIDPrimaryKeyMixin, Base):
    """ML monitoring table logging latency, score distributions, and handoff validation failures (Section 8.3)."""

    __tablename__ = "ml_invocation_logs"
    __table_args__ = (
        CheckConstraint("feature IN ('matching', 'handoff', 'fee')", name="valid_ml_feature"),
        CheckConstraint(
            "source_mode IN ('external_service', 'external_rule_fallback', 'external_llm', 'baseline_fallback')",
            name="valid_ml_source_mode",
        ),
        Index("ix_ml_logs_feature_created", "feature", "created_at"),
    )

    feature: Mapped[str] = mapped_column(String(24), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    source_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    validation_failed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    score_summary_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class AreaPricingBaseline(UUIDPrimaryKeyMixin, Base):
    """Synthetic area median pricing baselines aligned with `fee_recommendation/area_pricing.csv`."""

    __tablename__ = "area_pricing_baselines"
    __table_args__ = (
        CheckConstraint("area_tier IN ('A', 'B', 'C')", name="valid_pricing_area_tier"),
        Index("ix_area_pricing_area_period", "area", "period"),
    )

    external_ref: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    area: Mapped[str] = mapped_column(String(80), nullable=False)
    governorate: Mapped[str] = mapped_column(String(80), nullable=False)
    area_tier: Mapped[str] = mapped_column(String(4), nullable=False)
    period: Mapped[str] = mapped_column(String(16), nullable=False)
    median_fee_egp: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    sample_size_band: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    baseline_note: Mapped[str | None] = mapped_column(Text, nullable=True)
