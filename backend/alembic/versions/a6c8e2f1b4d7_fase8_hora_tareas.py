"""Fase 8: hora configurable de avisos de tareas.

Revision ID: a6c8e2f1b4d7
Revises: f4a7c1e9b2d6
Create Date: 2026-12-06 00:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a6c8e2f1b4d7"
down_revision: str | Sequence[str] | None = "f4a7c1e9b2d6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "notification_settings",
        sa.Column(
            "task_reminder_time",
            sa.Time(),
            server_default=sa.text("'08:00:00'"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("notification_settings", "task_reminder_time")
