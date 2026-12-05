"""Reglas de negocio del aprendizaje: temas, lecciones, tarjetas y quizzes."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.integrations.interfaces import ContentStore
from app.modules.auth.entities import User
from app.modules.gamification.services import RewardService
from app.modules.learning.entities import FlashcardReviewResult
from app.modules.learning.repositories import (
    FlashcardReviewRepository,
    LessonProgressRepository,
    QuizAttemptRepository,
)
from app.modules.learning.schemas import (
    FlashcardOut,
    FlashcardPage,
    FlashcardReviewInput,
    LearningActionResponseOut,
    LearningSectionOut,
    LessonCompleteInput,
    LessonOut,
    LessonPage,
    LessonProgressInput,
    LessonProgressOut,
    QuizAttemptInput,
    QuizAttemptOut,
    QuizAttemptPage,
    QuizAttemptResponseOut,
    QuizFeedbackOut,
    QuizOut,
    QuizPage,
    TopicPage,
)
from app.modules.materials.entities import Material, MaterialStatus
from app.modules.materials.repositories import MaterialRepository
from app.shared.idempotency import IdempotencyService

PASS_SCORE = 70

_RESOURCE_KEYS = {
    "lesson": "lessons",
    "flashcard": "flashcards",
    "quiz": "quizzes",
}


def _not_found() -> ApiError:
    return ApiError(404, "NOT_FOUND")


def _deleted() -> ApiError:
    return ApiError(410, "RESOURCE_DELETED")


def _conflict(reason: str) -> ApiError:
    return ApiError(409, "CONFLICT", details={"reason": reason})


def _invalid(field: str, message: str) -> ApiError:
    return ApiError(
        422,
        "VALIDATION_ERROR",
        details={"errors": [{"field": field, "message": message}]},
    )


class LearningService:
    """Lectura del contenido generado y registro del avance del usuario."""

    def __init__(self, session: Session, content_store: ContentStore) -> None:
        self.session = session
        self.content_store = content_store
        self.materials = MaterialRepository(session)
        self.lessons = LessonProgressRepository(session)
        self.reviews = FlashcardReviewRepository(session)
        self.attempts = QuizAttemptRepository(session)
        self.idempotency = IdempotencyService(session)
        self.rewards = RewardService(session)

    # ----- Resolución de recursos -----

    def _payload(self, user: User, material_id: uuid.UUID) -> tuple[Material, dict[str, Any]]:
        material = self.materials.get(user.id, material_id, include_deleted=True)
        if material is None:
            raise _not_found()
        if material.deleted_at is not None:
            raise _deleted()
        if material.status != MaterialStatus.COMPLETED:
            raise _conflict("MATERIAL_NOT_READY")
        generated = self.content_store.get_generated(str(material.id))
        if generated is None:
            raise _conflict("MATERIAL_CONTENT_MISSING")
        payload = generated.get("payload") or {}
        if not isinstance(payload, dict):
            raise _conflict("MATERIAL_CONTENT_MISSING")
        return material, payload

    def _resource(
        self,
        user: User,
        resource_id: uuid.UUID,
        kind: str,
    ) -> tuple[Material, dict[str, Any], dict[str, Any]]:
        location = self.content_store.find_resource(str(resource_id))
        if (
            location is None
            or location.get("kind") != kind
            or location.get("userId") != str(user.id)
        ):
            raise _not_found()
        material, payload = self._payload(user, uuid.UUID(str(location["materialId"])))
        for item in payload.get(_RESOURCE_KEYS[kind], []):
            if str(item.get("id")) == str(resource_id):
                return material, payload, item
        raise _not_found()

    # ----- Lectura del contenido -----

    def topics(self, user: User, material_id: uuid.UUID) -> TopicPage:
        _, payload = self._payload(user, material_id)
        items = [
            LearningSectionOut(
                id=uuid.UUID(str(topic["id"])),
                title=str(topic.get("title", "")),
                explanation="",
                origin="generated",
            )
            for topic in payload.get("topics", [])
        ]
        return TopicPage(items=items)

    def lessons_for(self, user: User, material_id: uuid.UUID) -> LessonPage:
        material, payload = self._payload(user, material_id)
        return LessonPage(
            items=[
                LessonOut.model_validate({**lesson, "materialId": str(material.id)})
                for lesson in payload.get("lessons", [])
            ]
        )

    def flashcards_for(self, user: User, material_id: uuid.UUID) -> FlashcardPage:
        _, payload = self._payload(user, material_id)
        return FlashcardPage(
            items=[FlashcardOut.model_validate(item) for item in payload.get("flashcards", [])]
        )

    def quizzes_for(self, user: User, material_id: uuid.UUID) -> QuizPage:
        _, payload = self._payload(user, material_id)
        return QuizPage(items=[QuizOut.model_validate(item) for item in payload.get("quizzes", [])])

    def get_lesson(self, user: User, lesson_id: uuid.UUID) -> LessonOut:
        material, _, lesson = self._resource(user, lesson_id, "lesson")
        return LessonOut.model_validate({**lesson, "materialId": str(material.id)})

    # ----- Lecciones -----

    def save_progress(
        self,
        user: User,
        lesson_id: uuid.UUID,
        payload: LessonProgressInput,
    ) -> LessonProgressOut:
        material, _, _ = self._resource(user, lesson_id, "lesson")
        row = self.lessons.upsert(
            user_id=user.id,
            lesson_id=lesson_id,
            material_id=material.id,
            progress_percent=payload.progress_percent,
        )
        self.session.commit()
        return LessonProgressOut(
            lesson_id=row.lesson_id,
            progress_percent=row.progress_percent,
        )

    def complete_lesson(
        self,
        user: User,
        lesson_id: uuid.UUID,
        payload: LessonCompleteInput,
        idempotency_key: uuid.UUID,
    ) -> LearningActionResponseOut:
        body = payload.model_dump(mode="json", by_alias=True)
        stored = self.idempotency.run(
            user_id=user.id,
            key=idempotency_key,
            scope="lessons.complete",
            payload=body,
            status_code=200,
            action=lambda: self._complete_action(user, lesson_id, payload),
        )
        return LearningActionResponseOut.model_validate(stored.body)

    def _complete_action(
        self,
        user: User,
        lesson_id: uuid.UUID,
        payload: LessonCompleteInput,
    ) -> dict[str, Any]:
        material, _, _ = self._resource(user, lesson_id, "lesson")
        row = self.lessons.upsert(
            user_id=user.id,
            lesson_id=lesson_id,
            material_id=material.id,
            progress_percent=100,
            completed_at=payload.completed_at,
        )
        reward = self.rewards.award_lesson(user, row)
        response = LearningActionResponseOut(
            progress={
                "lessonId": str(lesson_id),
                "progressPercent": 100,
                "completedAt": payload.completed_at,
            },
            reward_result=reward,
        )
        return response.model_dump(mode="json", by_alias=True)

    # ----- Tarjetas -----

    def review_flashcard(
        self,
        user: User,
        flashcard_id: uuid.UUID,
        payload: FlashcardReviewInput,
        idempotency_key: uuid.UUID,
    ) -> LearningActionResponseOut:
        body = payload.model_dump(mode="json", by_alias=True)
        stored = self.idempotency.run(
            user_id=user.id,
            key=idempotency_key,
            scope="flashcards.review",
            payload=body,
            status_code=200,
            action=lambda: self._review_action(user, flashcard_id, payload),
        )
        return LearningActionResponseOut.model_validate(stored.body)

    def _review_action(
        self,
        user: User,
        flashcard_id: uuid.UUID,
        payload: FlashcardReviewInput,
    ) -> dict[str, Any]:
        material, _, _ = self._resource(user, flashcard_id, "flashcard")
        self.reviews.create(
            user_id=user.id,
            material_id=material.id,
            flashcard_id=flashcard_id,
            result=payload.result,
            reviewed_at=payload.reviewed_at,
        )
        response = LearningActionResponseOut(
            progress={
                "flashcardId": str(flashcard_id),
                "result": FlashcardReviewResult(payload.result).value,
                "reviewedAt": payload.reviewed_at,
            },
            reward_result=None,
        )
        return response.model_dump(mode="json", by_alias=True)

    # ----- Cuestionarios -----

    def quiz_attempts(self, user: User, quiz_id: uuid.UUID) -> QuizAttemptPage:
        self._resource(user, quiz_id, "quiz")
        rows = self.attempts.list_for_quiz(user.id, quiz_id)
        return QuizAttemptPage(items=[QuizAttemptOut.model_validate(row) for row in rows])

    def submit_quiz(
        self,
        user: User,
        quiz_id: uuid.UUID,
        payload: QuizAttemptInput,
        idempotency_key: uuid.UUID,
    ) -> QuizAttemptResponseOut:
        body = payload.model_dump(mode="json", by_alias=True)
        stored = self.idempotency.run(
            user_id=user.id,
            key=idempotency_key,
            scope="quizzes.attempt",
            payload=body,
            status_code=200,
            action=lambda: self._submit_action(user, quiz_id, payload),
        )
        return QuizAttemptResponseOut.model_validate(stored.body)

    def _submit_action(
        self,
        user: User,
        quiz_id: uuid.UUID,
        payload: QuizAttemptInput,
    ) -> dict[str, Any]:
        material, _, quiz = self._resource(user, quiz_id, "quiz")
        questions = list(quiz.get("questions", []))
        if not questions:
            raise _conflict("QUIZ_WITHOUT_QUESTIONS")

        by_id = {str(question["id"]): question for question in questions}
        answers = {str(answer.question_id): answer for answer in payload.answers}
        unknown = set(answers) - set(by_id)
        if unknown:
            raise _invalid(
                "answers",
                f"Las preguntas {', '.join(sorted(unknown))} no pertenecen al cuestionario.",
            )

        correct_count = 0
        feedback: list[QuizFeedbackOut] = []
        stored_answers: list[dict[str, Any]] = []
        for question in questions:
            question_id = str(question["id"])
            answer = answers.get(question_id)
            selected = list(answer.selected_option_ids) if answer is not None else []
            valid_options = {str(option["optionId"]) for option in question.get("options", [])}
            if set(selected) - valid_options:
                raise _invalid(
                    "answers",
                    f"La pregunta {question_id} tiene opciones que no le corresponden.",
                )
            expected = {str(item) for item in question.get("correctOptionIds", [])}
            correct = set(selected) == expected
            if correct:
                correct_count += 1
            feedback.append(
                QuizFeedbackOut(
                    question_id=uuid.UUID(question_id),
                    correct=correct,
                    explanation=str(question.get("explanation", "")),
                )
            )
            stored_answers.append({"questionId": question_id, "selectedOptionIds": selected})

        total = len(questions)
        score = round(correct_count / total * 100, 2)
        passed = score >= PASS_SCORE
        perfect = correct_count == total
        submitted_at = datetime.now(UTC)

        prior_pass = self.attempts.rewarded_exists(user.id, quiz_id)
        prior_perfect = self.attempts.perfect_rewarded_exists(user.id, quiz_id)

        attempt = self.attempts.create(
            user_id=user.id,
            material_id=material.id,
            quiz_id=quiz_id,
            score=score,
            passed=passed,
            perfect=perfect,
            answers=stored_answers,
            feedback=[item.model_dump(mode="json") for item in feedback],
            submitted_at=submitted_at,
        )
        self.session.flush()
        reward = self.rewards.award_quiz(
            user,
            attempt,
            passed=passed,
            first_pass=passed and not prior_pass,
            first_perfect=perfect and not prior_perfect,
        )
        response = QuizAttemptResponseOut(
            attempt=QuizAttemptOut(
                id=attempt.id,
                score=attempt.score,
                submitted_at=attempt.submitted_at,
            ),
            feedback=feedback,
            reward_result=reward,
        )
        return response.model_dump(mode="json", by_alias=True)
