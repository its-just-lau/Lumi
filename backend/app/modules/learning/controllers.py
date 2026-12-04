"""Rutas de aprendizaje: temas, lecciones, tarjetas y cuestionarios."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path

from app.integrations.dependencies import get_content_store
from app.integrations.interfaces import ContentStore
from app.modules.auth.dependencies import CurrentUser, SessionDep
from app.modules.learning.schemas import (
    FlashcardPage,
    FlashcardReviewInput,
    LearningActionResponseOut,
    LessonCompleteInput,
    LessonOut,
    LessonPage,
    LessonProgressInput,
    LessonProgressOut,
    QuizAttemptInput,
    QuizAttemptPage,
    QuizAttemptResponseOut,
    QuizPage,
    TopicPage,
)
from app.modules.learning.services import LearningService

router = APIRouter(tags=["Learning"])

MaterialId = Annotated[uuid.UUID, Path(alias="materialId")]
LessonId = Annotated[uuid.UUID, Path(alias="lessonId")]
FlashcardId = Annotated[uuid.UUID, Path(alias="flashcardId")]
QuizId = Annotated[uuid.UUID, Path(alias="quizId")]
IdempotencyKey = Annotated[uuid.UUID, Header(alias="Idempotency-Key")]

ContentStoreDep = Annotated[ContentStore, Depends(get_content_store)]


def _service(session: SessionDep, content_store: ContentStoreDep) -> LearningService:
    return LearningService(session, content_store)


@router.get(
    "/materials/{materialId}/topics",
    response_model=TopicPage,
    summary="Consultar temas y subtemas",
    operation_id="listMaterialTopics",
)
def list_material_topics(
    material_id: MaterialId,
    user: CurrentUser,
    session: SessionDep,
    content_store: ContentStoreDep,
) -> TopicPage:
    return LearningService(session, content_store).topics(user, material_id)


@router.get(
    "/materials/{materialId}/lessons",
    response_model=LessonPage,
    summary="Listar lecciones",
    operation_id="listLessons",
)
def list_lessons(
    material_id: MaterialId,
    user: CurrentUser,
    session: SessionDep,
    content_store: ContentStoreDep,
) -> LessonPage:
    return LearningService(session, content_store).lessons_for(user, material_id)


@router.get(
    "/materials/{materialId}/flashcards",
    response_model=FlashcardPage,
    summary="Listar flashcards",
    operation_id="listFlashcards",
)
def list_flashcards(
    material_id: MaterialId,
    user: CurrentUser,
    session: SessionDep,
    content_store: ContentStoreDep,
) -> FlashcardPage:
    return LearningService(session, content_store).flashcards_for(user, material_id)


@router.get(
    "/materials/{materialId}/quizzes",
    response_model=QuizPage,
    summary="Listar cuestionarios",
    operation_id="listQuizzes",
)
def list_quizzes(
    material_id: MaterialId,
    user: CurrentUser,
    session: SessionDep,
    content_store: ContentStoreDep,
) -> QuizPage:
    return LearningService(session, content_store).quizzes_for(user, material_id)


@router.get(
    "/lessons/{lessonId}",
    response_model=LessonOut,
    summary="Consultar lección",
    operation_id="getLesson",
)
def get_lesson(
    lesson_id: LessonId,
    user: CurrentUser,
    session: SessionDep,
    content_store: ContentStoreDep,
) -> LessonOut:
    return LearningService(session, content_store).get_lesson(user, lesson_id)


@router.post(
    "/lessons/{lessonId}/complete",
    response_model=LearningActionResponseOut,
    summary="Completar lección",
    description=(
        "Requiere `Idempotency-Key`. La primera finalización otorga la recompensa; "
        "repetirla devuelve `ALREADY_REWARDED`."
    ),
    operation_id="completeLesson",
)
def complete_lesson(
    lesson_id: LessonId,
    payload: LessonCompleteInput,
    idempotency_key: IdempotencyKey,
    user: CurrentUser,
    session: SessionDep,
    content_store: ContentStoreDep,
) -> LearningActionResponseOut:
    return LearningService(session, content_store).complete_lesson(
        user, lesson_id, payload, idempotency_key
    )


@router.put(
    "/lessons/{lessonId}/progress",
    response_model=LessonProgressOut,
    summary="Guardar avance de una lección",
    description="Idempotente; no otorga recompensa.",
    operation_id="saveLessonProgress",
)
def save_lesson_progress(
    lesson_id: LessonId,
    payload: LessonProgressInput,
    user: CurrentUser,
    session: SessionDep,
    content_store: ContentStoreDep,
) -> LessonProgressOut:
    return LearningService(session, content_store).save_progress(user, lesson_id, payload)


@router.post(
    "/flashcards/{flashcardId}/reviews",
    response_model=LearningActionResponseOut,
    summary="Registrar repaso de flashcard",
    description="Requiere `Idempotency-Key`; el repaso no otorga recompensa.",
    operation_id="reviewFlashcard",
)
def review_flashcard(
    flashcard_id: FlashcardId,
    payload: FlashcardReviewInput,
    idempotency_key: IdempotencyKey,
    user: CurrentUser,
    session: SessionDep,
    content_store: ContentStoreDep,
) -> LearningActionResponseOut:
    return LearningService(session, content_store).review_flashcard(
        user, flashcard_id, payload, idempotency_key
    )


@router.get(
    "/quizzes/{quizId}/attempts",
    response_model=QuizAttemptPage,
    summary="Consultar intentos de cuestionario",
    operation_id="listQuizAttempts",
)
def list_quiz_attempts(
    quiz_id: QuizId,
    user: CurrentUser,
    session: SessionDep,
    content_store: ContentStoreDep,
) -> QuizAttemptPage:
    return LearningService(session, content_store).quiz_attempts(user, quiz_id)


@router.post(
    "/quizzes/{quizId}/attempts",
    response_model=QuizAttemptResponseOut,
    summary="Enviar intento de cuestionario",
    description=(
        "Requiere `Idempotency-Key`. Devuelve la calificación, la "
        "retroalimentación por pregunta y la recompensa de la primera aprobación."
    ),
    operation_id="submitQuizAttempt",
)
def submit_quiz_attempt(
    quiz_id: QuizId,
    payload: QuizAttemptInput,
    idempotency_key: IdempotencyKey,
    user: CurrentUser,
    session: SessionDep,
    content_store: ContentStoreDep,
) -> QuizAttemptResponseOut:
    return LearningService(session, content_store).submit_quiz(
        user, quiz_id, payload, idempotency_key
    )
