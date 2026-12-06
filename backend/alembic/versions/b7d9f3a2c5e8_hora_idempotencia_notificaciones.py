"""Fase 8: idempotencia por hora configurada de los avisos.

Revision ID: b7d9f3a2c5e8
Revises: a6c8e2f1b4d7
Create Date: 2026-12-06 00:30:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7d9f3a2c5e8"
down_revision: str | Sequence[str] | None = "a6c8e2f1b4d7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "notification_deliveries",
        sa.Column(
            "scheduled_minute",
            sa.Time(),
            server_default=sa.text("'00:00:00'"),
            nullable=False,
        ),
    )
    op.drop_constraint(
        "uq_notification_deliveries_user_kind_date",
        "notification_deliveries",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_notification_deliveries_user_kind_date",
        "notification_deliveries",
        ["user_id", "kind", "local_date", "scheduled_minute"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_notification_deliveries_user_kind_date",
        "notification_deliveries",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_notification_deliveries_user_kind_date",
        "notification_deliveries",
        ["user_id", "kind", "local_date"],
    )
    op.drop_column("notification_deliveries", "scheduled_minute")
