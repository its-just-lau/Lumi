"""Acceso a datos del progreso de aprendizaje."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.learning.entities import (
    FlashcardReview,
    FlashcardReviewResult,
    LessonProgress,
    QuizAttempt,
)


class LessonProgressRepository:
    """Avance por usuario y lección."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, user_id: uuid.UUID, lesson_id: uuid.UUID) -> LessonProgress | None:
        return self.session.get(LessonProgress, (user_id, lesson_id))

    def upsert(
        self,
        *,
        user_id: uuid.UUID,
        lesson_id: uuid.UUID,
        material_id: uuid.UUID,
        progress_percent: int,
        completed_at: datetime | None = None,
    ) -> LessonProgress:
        row = self.get(user_id, lesson_id)
        if row is None:
            row = LessonProgress(
                user_id=user_id,
                lesson_id=lesson_id,
                material_id=material_id,
                progress_percent=progress_percent,
                completed_at=completed_at,
            )
            self.session.add(row)
        else:
            row.progress_percent = progress_percent
            if completed_at is not None and row.completed_at is None:
                row.completed_at = completed_at
        self.session.flush()
        return row


class FlashcardReviewRepository:
    """Historial de repasos de tarjetas."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        user_id: uuid.UUID,
        material_id: uuid.UUID,
        flashcard_id: uuid.UUID,
        result: FlashcardReviewResult,
        reviewed_at: datetime,
    ) -> FlashcardReview:
        review = FlashcardReview(
            user_id=user_id,
            material_id=material_id,
            flashcard_id=flashcard_id,
            result=result,
            reviewed_at=reviewed_at,
        )
        self.session.add(review)
        return review


class QuizAttemptRepository:
    """Intentos de cuestionario y sus marcas de recompensa."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        user_id: uuid.UUID,
        material_id: uuid.UUID,
        quiz_id: uuid.UUID,
        score: float,
        passed: bool,
        perfect: bool,
        answers: list[dict[str, Any]],
        feedback: list[dict[str, Any]],
        submitted_at: datetime,
    ) -> QuizAttempt:
        attempt = QuizAttempt(
            user_id=user_id,
            material_id=material_id,
            quiz_id=quiz_id,
            score=score,
            passed=passed,
            perfect=perfect,
            answers=answers,
            feedback=feedback,
            submitted_at=submitted_at,
        )
        self.session.add(attempt)
        return attempt

    def list_for_quiz(self, user_id: uuid.UUID, quiz_id: uuid.UUID) -> list[QuizAttempt]:
        return list(
            self.session.scalars(
                select(QuizAttempt)
                .where(QuizAttempt.user_id == user_id, QuizAttempt.quiz_id == quiz_id)
                .order_by(QuizAttempt.submitted_at.desc(), QuizAttempt.id.desc())
            )
        )

    def rewarded_exists(self, user_id: uuid.UUID, quiz_id: uuid.UUID) -> bool:
        return (
            self.session.scalar(
                select(QuizAttempt.id).where(
                    QuizAttempt.user_id == user_id,
                    QuizAttempt.quiz_id == quiz_id,
                    QuizAttempt.rewarded_at.is_not(None),
                )
            )
            is not None
        )

    def perfect_rewarded_exists(self, user_id: uuid.UUID, quiz_id: uuid.UUID) -> bool:
        return (
            self.session.scalar(
                select(QuizAttempt.id).where(
                    QuizAttempt.user_id == user_id,
                    QuizAttempt.quiz_id == quiz_id,
                    QuizAttempt.perfect_rewarded_at.is_not(None),
                )
            )
            is not None
        )
