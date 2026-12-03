"""Fase 4: sesiones de estudio, idempotencia e índices de sincronización.

Agrega `study_sessions` y `idempotency_keys`, y los índices compuestos
`(user_id, updated_at, id)` que usan las listas con cursor.

Revision ID: b1f4c7d2e9a3
Revises: 8eb960bc77f1
Create Date: 2026-12-03 00:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b1f4c7d2e9a3"
down_revision: str | Sequence[str] | None = "8eb960bc77f1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STUDY_MODE = sa.Enum(
    "pomodoro",
    "free",
    name="study_mode",
    native_enum=False,
    create_constraint=True,
    length=20,
)
STUDY_SESSION_STATUS = sa.Enum(
    "accepted",
    name="study_session_status",
    native_enum=False,
    create_constraint=True,
    length=20,
)


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    ]


def upgrade() -> None:
    op.create_index(
        "ix_semesters_user_updated_id",
        "semesters",
        ["user_id", "updated_at", "id"],
        unique=False,
    )
    op.create_index(
        "ix_subjects_user_updated_id",
        "subjects",
        ["user_id", "updated_at", "id"],
        unique=False,
    )
    op.create_index(
        "ix_tasks_user_updated_id",
        "tasks",
        ["user_id", "updated_at", "id"],
        unique=False,
    )

    op.create_table(
        "study_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=True),
        sa.Column("mode", STUDY_MODE, nullable=False),
        sa.Column("planned_minutes", sa.Integer(), nullable=True),
        sa.Column("paused_seconds", sa.Integer(), server_default="0", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("time_zone", sa.String(length=64), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("status", STUDY_SESSION_STATUS, server_default="accepted", nullable=False),
        *_timestamps(),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["subject_id"],
            ["subjects.id"],
            name=op.f("fk_study_sessions_subject_id_subjects"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_study_sessions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_study_sessions")),
    )
    op.create_index(op.f("ix_study_sessions_user_id"), "study_sessions", ["user_id"], unique=False)
    op.create_index(
        op.f("ix_study_sessions_subject_id"),
        "study_sessions",
        ["subject_id"],
        unique=False,
    )
    op.create_index(
        "ix_study_sessions_user_updated_id",
        "study_sessions",
        ["user_id", "updated_at", "id"],
        unique=False,
    )

    op.create_table(
        "idempotency_keys",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(length=36), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("response", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_idempotency_keys_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_idempotency_keys")),
        sa.UniqueConstraint("user_id", "key", name="uq_idempotency_keys_user_key"),
    )
    op.create_index(
        op.f("ix_idempotency_keys_user_id"),
        "idempotency_keys",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_idempotency_keys_expires_at",
        "idempotency_keys",
        ["expires_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_idempotency_keys_expires_at", table_name="idempotency_keys")
    op.drop_index(op.f("ix_idempotency_keys_user_id"), table_name="idempotency_keys")
    op.drop_table("idempotency_keys")

    op.drop_index("ix_study_sessions_user_updated_id", table_name="study_sessions")
    op.drop_index(op.f("ix_study_sessions_subject_id"), table_name="study_sessions")
    op.drop_index(op.f("ix_study_sessions_user_id"), table_name="study_sessions")
    op.drop_table("study_sessions")

    op.drop_index("ix_tasks_user_updated_id", table_name="tasks")
    op.drop_index("ix_subjects_user_updated_id", table_name="subjects")
    op.drop_index("ix_semesters_user_updated_id", table_name="semesters")
