"""Fase 7: hora configurable del aviso de racha en peligro.

Revision ID: f4a7c1e9b2d6
Revises: e7a3c9b1d5f2
Create Date: 2026-12-05 12:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f4a7c1e9b2d6"
down_revision: str | Sequence[str] | None = "e7a3c9b1d5f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "notification_settings",
        sa.Column(
            "streak_reminder_time",
            sa.Time(),
            server_default=sa.text("'18:00:00'"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("notification_settings", "streak_reminder_time")
