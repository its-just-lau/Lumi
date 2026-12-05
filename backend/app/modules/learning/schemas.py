"""Esquemas del contenido generado y del progreso de aprendizaje."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import Field, model_validator

from app.core.schemas import CamelModel, CamelResponse, Instant
from app.modules.learning.entities import FlashcardReviewResult
from app.shared.rewards import RewardResultOut


class SourceReferenceOut(CamelResponse):
    """Esquema `SourceReference` del contrato."""

    page: int | None = Field(default=None, ge=1)
    quote: str
    origin: Literal["extracted"] = "extracted"


class LearningExampleOut(CamelResponse):
    """Esquema `LearningExample` del contrato."""

    title: str
    content: str
    origin: Literal["extracted", "generated"] = "generated"


class LearningSectionOut(CamelResponse):
    """Esquema `LearningSection` del contrato; también se usa para temas."""

    id: uuid.UUID
    title: str
    explanation: str = ""
    origin: Literal["extracted", "generated"] = "generated"
    source_references: list[SourceReferenceOut] = Field(default_factory=list)
    examples: list[LearningExampleOut] = Field(default_factory=list)


class LessonOut(LearningSectionOut):
    """Esquema `Lesson` del contrato."""

    material_id: uuid.UUID


class FlashcardOut(CamelResponse):
    """Esquema `Flashcard` del contrato."""

    id: uuid.UUID
    question: str
    answer: str
    origin: Literal["extracted", "generated"] = "generated"
    source_references: list[SourceReferenceOut] = Field(default_factory=list)
    source_page: int | None = None


class QuizOptionOut(CamelResponse):
    """Esquema `QuizOption` del contrato."""

    option_id: str
    text: str


class QuizQuestionOut(CamelResponse):
    """Esquema `QuizQuestion` del contrato."""

    id: uuid.UUID
    type: Literal["multiple_choice"] = "multiple_choice"
    question: str
    options: list[QuizOptionOut]


class QuizOut(CamelResponse):
    """Esquema `Quiz` del contrato."""

    id: uuid.UUID
    title: str
    questions: list[QuizQuestionOut]


class TopicPage(CamelResponse):
    items: list[LearningSectionOut]


class LessonPage(CamelResponse):
    items: list[LessonOut]


class FlashcardPage(CamelResponse):
    items: list[FlashcardOut]


class QuizPage(CamelResponse):
    items: list[QuizOut]


class LessonCompleteInput(CamelModel):
    """Cuerpo de `POST /lessons/{lessonId}/complete`."""

    completed_at: Instant


class LessonProgressInput(CamelModel):
    """Cuerpo de `PUT /lessons/{lessonId}/progress`."""

    progress_percent: int = Field(ge=0, le=100)


class LessonProgressOut(CamelResponse):
    """Respuesta de guardar avance."""

    lesson_id: uuid.UUID
    progress_percent: int = Field(ge=0, le=100)


class FlashcardReviewInput(CamelModel):
    """Cuerpo de `POST /flashcards/{flashcardId}/reviews`."""

    reviewed_at: Instant
    result: FlashcardReviewResult


class QuizAnswerInput(CamelModel):
    """Una respuesta del intento."""

    question_id: uuid.UUID
    selected_option_ids: list[str] = Field(default_factory=list)


class QuizAttemptInput(CamelModel):
    """Esquema `QuizAttemptInput` del contrato."""

    answers: list[QuizAnswerInput] = Field(min_length=1)

    @model_validator(mode="after")
    def _no_duplicate_questions(self) -> QuizAttemptInput:
        seen = {answer.question_id for answer in self.answers}
        if len(seen) != len(self.answers):
            raise ValueError("No se puede responder dos veces la misma pregunta.")
        return self


class QuizAttemptOut(CamelResponse):
    """Esquema `QuizAttempt` del contrato."""

    id: uuid.UUID
    score: float = Field(ge=0, le=100)
    submitted_at: Instant


class QuizFeedbackOut(CamelResponse):
    """Retroalimentación por pregunta."""

    question_id: uuid.UUID
    correct: bool
    explanation: str


class QuizAttemptResponseOut(CamelResponse):
    """Esquema `QuizAttemptResponse` del contrato."""

    attempt: QuizAttemptOut
    feedback: list[QuizFeedbackOut] = Field(default_factory=list)
    reward_result: RewardResultOut | None = None


class LearningActionResponseOut(CamelResponse):
    """Esquema `LearningActionResponse` del contrato."""

    progress: dict[str, Any] = Field(default_factory=dict)
    reward_result: RewardResultOut | None = None


class QuizAttemptPage(CamelResponse):
    """Respuesta `{ items: [...] }` de los intentos."""

    items: list[QuizAttemptOut]
