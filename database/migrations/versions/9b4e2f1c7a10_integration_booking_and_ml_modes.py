"""Add booking agreed_schedule, overlap index, and external_rule_fallback ML mode.

Revision ID: 9b4e2f1c7a10
Revises: 331bec084e5a
Create Date: 2026-12-26 17:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "9b4e2f1c7a10"
down_revision: str | None = "331bec084e5a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("bookings", sa.Column("agreed_schedule", sa.Text(), nullable=True))
    op.create_index(
        "ix_bookings_caregiver_window",
        "bookings",
        ["caregiver_id", "status", "start_at", "end_at"],
        unique=False,
    )
    op.drop_constraint(
        op.f("ck_ml_invocation_logs_valid_ml_source_mode"),
        "ml_invocation_logs",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_ml_invocation_logs_valid_ml_source_mode"),
        "ml_invocation_logs",
        "source_mode IN ('external_service', 'external_rule_fallback', 'external_llm', 'baseline_fallback')",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_ml_invocation_logs_valid_ml_source_mode"),
        "ml_invocation_logs",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_ml_invocation_logs_valid_ml_source_mode"),
        "ml_invocation_logs",
        "source_mode IN ('external_service', 'external_llm', 'baseline_fallback')",
    )
    op.drop_index("ix_bookings_caregiver_window", table_name="bookings")
    op.drop_column("bookings", "agreed_schedule")
