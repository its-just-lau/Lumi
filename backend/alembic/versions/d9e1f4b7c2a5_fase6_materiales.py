"""Fase 6: materiales, procesamiento con IA y progreso de aprendizaje.

Crea las tablas relacionales de materiales, trabajos en cola y avance del
usuario. El contenido generado y los PDF originales se guardan en MongoDB; aquí
solo queda el estado que el contrato expone y el historial del usuario.

Revision ID: d9e1f4b7c2a5
Revises: c7d2e9a4f6b1
Create Date: 2026-12-03 12:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d9e1f4b7c2a5"
down_revision: str | Sequence[str] | None = "c7d2e9a4f6b1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MATERIAL_TYPE = sa.Enum(
    "text",
    "pdf",
    name="material_type",
    native_enum=False,
    create_constraint=True,
    length=10,
)
MATERIAL_STATUS = sa.Enum(
    "pending",
    "processing",
    "completed",
    "failed",
    name="material_status",
    native_enum=False,
    create_constraint=True,
    length=20,
)
PROCESSING_JOB_STATUS = sa.Enum(
    "pending",
    "processing",
    "completed",
    "failed",
    name="processing_job_status",
    native_enum=False,
    create_constraint=True,
    length=20,
)
PROCESSING_STAGE = sa.Enum(
    "file_validation",
    "text_extraction",
    "ocr",
    "segmentation",
    "content_generation",
    "indexing",
    name="processing_stage",
    native_enum=False,
    create_constraint=True,
    length=30,
)
FLASHCARD_REVIEW_RESULT = sa.Enum(
    "remembered",
    "difficult",
    "forgotten",
    name="flashcard_review_result",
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
    # Las recompensas de lecciones y cuestionarios se suman al libro mayor.
    op.drop_constraint(
        op.f("ck_wallet_transactions_wallet_transaction_type"),
        "wallet_transactions",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_wallet_transactions_wallet_transaction_type"),
        "wallet_transactions",
        "type IN ('task_reward', 'study_reward', 'lesson_reward', "
        "'quiz_reward', 'purchase', 'admin_adjustment', 'welcome_bonus')",
    )

    op.create_table(
        "materials",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("type", MATERIAL_TYPE, nullable=False),
        sa.Column(
            "status",
            MATERIAL_STATUS,
            server_default="pending",
            nullable=False,
        ),
        sa.Column("content_hash", sa.String(length=64), nullable=True),
        sa.Column("storage_file_id", sa.String(length=64), nullable=True),
        sa.Column("language", sa.String(length=8), server_default="es", nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_materials_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_materials")),
    )
    op.create_index(op.f("ix_materials_user_id"), "materials", ["user_id"])
    op.create_index("ix_materials_user_updated_id", "materials", ["user_id", "updated_at", "id"])
    op.create_index("ix_materials_content_hash", "materials", ["content_hash"])

    op.create_table(
        "processing_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("material_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "status",
            PROCESSING_JOB_STATUS,
            server_default="pending",
            nullable=False,
        ),
        sa.Column("stage", PROCESSING_STAGE, nullable=True),
        sa.Column("progress_percent", sa.Integer(), server_default="0", nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="1", nullable=False),
        sa.Column("ai_used", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("language", sa.String(length=8), server_default="es", nullable=False),
        sa.Column("error_code", sa.String(length=60), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "progress_percent >= 0 AND progress_percent <= 100",
            name=op.f("ck_processing_jobs_progress_percent_valido"),
        ),
        sa.CheckConstraint(
            "attempts >= 1",
            name=op.f("ck_processing_jobs_attempts_positivo"),
        ),
        sa.ForeignKeyConstraint(
            ["material_id"],
            ["materials.id"],
            name=op.f("fk_processing_jobs_material_id_materials"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_processing_jobs_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_processing_jobs")),
    )
    op.create_index(op.f("ix_processing_jobs_material_id"), "processing_jobs", ["material_id"])
    op.create_index(op.f("ix_processing_jobs_user_id"), "processing_jobs", ["user_id"])
    op.create_index(
        "ix_processing_jobs_material_created",
        "processing_jobs",
        ["material_id", "created_at"],
    )
    op.create_index("ix_processing_jobs_user_created", "processing_jobs", ["user_id", "created_at"])

    op.create_table(
        "lesson_progress",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("lesson_id", sa.Uuid(), nullable=False),
        sa.Column("material_id", sa.Uuid(), nullable=False),
        sa.Column("progress_percent", sa.Integer(), server_default="0", nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rewarded_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "progress_percent >= 0 AND progress_percent <= 100",
            name=op.f("ck_lesson_progress_progress_percent_valido"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_lesson_progress_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["material_id"],
            ["materials.id"],
            name=op.f("fk_lesson_progress_material_id_materials"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "lesson_id", name=op.f("pk_lesson_progress")),
    )
    op.create_index(op.f("ix_lesson_progress_material_id"), "lesson_progress", ["material_id"])
    op.create_index(
        "ix_lesson_progress_user_completed", "lesson_progress", ["user_id", "completed_at"]
    )

    op.create_table(
        "flashcard_reviews",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("material_id", sa.Uuid(), nullable=False),
        sa.Column("flashcard_id", sa.Uuid(), nullable=False),
        sa.Column("result", FLASHCARD_REVIEW_RESULT, nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_flashcard_reviews_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["material_id"],
            ["materials.id"],
            name=op.f("fk_flashcard_reviews_material_id_materials"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_flashcard_reviews")),
    )
    op.create_index(op.f("ix_flashcard_reviews_user_id"), "flashcard_reviews", ["user_id"])
    op.create_index(op.f("ix_flashcard_reviews_material_id"), "flashcard_reviews", ["material_id"])
    op.create_index(
        op.f("ix_flashcard_reviews_flashcard_id"), "flashcard_reviews", ["flashcard_id"]
    )
    op.create_index(
        "ix_flashcard_reviews_user_reviewed", "flashcard_reviews", ["user_id", "reviewed_at"]
    )

    op.create_table(
        "quiz_attempts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("material_id", sa.Uuid(), nullable=False),
        sa.Column("quiz_id", sa.Uuid(), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("passed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("perfect", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("answers", sa.JSON(), nullable=False),
        sa.Column("feedback", sa.JSON(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("rewarded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("perfect_rewarded_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "score >= 0 AND score <= 100",
            name=op.f("ck_quiz_attempts_score_valido"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_quiz_attempts_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["material_id"],
            ["materials.id"],
            name=op.f("fk_quiz_attempts_material_id_materials"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quiz_attempts")),
    )
    op.create_index(op.f("ix_quiz_attempts_user_id"), "quiz_attempts", ["user_id"])
    op.create_index(op.f("ix_quiz_attempts_material_id"), "quiz_attempts", ["material_id"])
    op.create_index("ix_quiz_attempts_user_submitted", "quiz_attempts", ["user_id", "submitted_at"])
    op.create_index("ix_quiz_attempts_user_quiz", "quiz_attempts", ["user_id", "quiz_id"])


def downgrade() -> None:
    op.drop_table("quiz_attempts")
    op.drop_table("flashcard_reviews")
    op.drop_table("lesson_progress")
    op.drop_table("processing_jobs")
    op.drop_table("materials")

    op.drop_constraint(
        op.f("ck_wallet_transactions_wallet_transaction_type"),
        "wallet_transactions",
        type_="check",
    )
    # Los movimientos de lecciones y quizzes no existen en la versión anterior;
    # se conservan como ajuste administrativo para poder revertir el esquema.
    op.execute(
        "UPDATE wallet_transactions SET type = 'admin_adjustment' "
        "WHERE type IN ('lesson_reward', 'quiz_reward')"
    )
    op.create_check_constraint(
        op.f("ck_wallet_transactions_wallet_transaction_type"),
        "wallet_transactions",
        "type IN ('task_reward', 'study_reward', 'purchase', 'admin_adjustment', 'welcome_bonus')",
    )
