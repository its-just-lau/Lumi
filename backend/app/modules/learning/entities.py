"""Entidades del progreso de aprendizaje.

El contenido generado (lecciones, tarjetas y cuestionarios) vive en MongoDB. En
PostgreSQL se guarda lo que es del usuario y debe sobrevivir como historial:
avance de cada lección, repasos de tarjetas e intentos de cuestionario.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
)
from sqlalchemy import Uuid as SAUuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, enum_type


class FlashcardReviewResult(StrEnum):
    REMEMBERED = "remembered"
    DIFFICULT = "difficult"
    FORGOTTEN = "forgotten"


class LessonProgress(Base, TimestampMixin):
    """Avance de una lección; una fila por usuario y lección."""

    __tablename__ = "lesson_progress"
    __table_args__ = (
        CheckConstraint(
            "progress_percent >= 0 AND progress_percent <= 100",
            name="progress_percent_valido",
        ),
        Index("ix_lesson_progress_user_completed", "user_id", "completed_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        SAUuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    lesson_id: Mapped[uuid.UUID] = mapped_column(SAUuid, primary_key=True)
    material_id: Mapped[uuid.UUID] = mapped_column(
        SAUuid, ForeignKey("materials.id", ondelete="CASCADE"), nullable=False, index=True
    )
    progress_percent: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rewarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FlashcardReview(Base):
    """Repaso de una tarjeta; solo se inserta, nunca se actualiza."""

    __tablename__ = "flashcard_reviews"
    __table_args__ = (Index("ix_flashcard_reviews_user_reviewed", "user_id", "reviewed_at"),)

    id: Mapped[uuid.UUID] = mapped_column(SAUuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        SAUuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    material_id: Mapped[uuid.UUID] = mapped_column(
        SAUuid, ForeignKey("materials.id", ondelete="CASCADE"), nullable=False, index=True
    )
    flashcard_id: Mapped[uuid.UUID] = mapped_column(SAUuid, nullable=False, index=True)
    result: Mapped[FlashcardReviewResult] = mapped_column(
        enum_type(FlashcardReviewResult, "flashcard_review_result", 20),
        nullable=False,
    )
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class QuizAttempt(Base):
    """Intento evaluado de un cuestionario, con su retroalimentación."""

    __tablename__ = "quiz_attempts"
    __table_args__ = (
        CheckConstraint("score >= 0 AND score <= 100", name="score_valido"),
        Index("ix_quiz_attempts_user_submitted", "user_id", "submitted_at"),
        Index("ix_quiz_attempts_user_quiz", "user_id", "quiz_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(SAUuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        SAUuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    material_id: Mapped[uuid.UUID] = mapped_column(
        SAUuid, ForeignKey("materials.id", ondelete="CASCADE"), nullable=False, index=True
    )
    quiz_id: Mapped[uuid.UUID] = mapped_column(SAUuid, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    passed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    perfect: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    answers: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    feedback: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    rewarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    perfect_rewarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
