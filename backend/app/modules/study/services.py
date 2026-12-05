"""Reglas de negocio de las sesiones de estudio."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.modules.academics.repositories import SubjectRepository
from app.modules.auth.entities import User
from app.modules.gamification.services import RewardService
from app.modules.study.repositories import StudySessionRepository
from app.modules.study.schemas import (
    DailyStatistics,
    ModeStatistics,
    StudySessionInput,
    StudySessionOut,
    StudySessionPage,
    StudySessionResponse,
    StudyStatistics,
    SubjectStatistics,
)
from app.shared.idempotency import IdempotencyService
from app.shared.pagination import decode_cursor
from app.shared.sync import resolve_sync


def _not_found() -> ApiError:
    return ApiError(404, "NOT_FOUND")


def _duplicate(session_id: uuid.UUID) -> ApiError:
    return ApiError(
        409,
        "CONFLICT",
        details={"reason": "ID_ALREADY_EXISTS", "id": str(session_id)},
    )


def _invalid(field: str, message: str) -> ApiError:
    return ApiError(
        422,
        "VALIDATION_ERROR",
        details={"errors": [{"field": field, "message": message}]},
    )


@dataclass
class _Totals:
    """Acumulador interno para las estadísticas."""

    sessions: int = 0
    minutes: int = 0

    def add(self, minutes: int) -> None:
        self.sessions += 1
        self.minutes += minutes


class StudySessionService:
    """Registro, consulta y estadísticas de sesiones de estudio."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = StudySessionRepository(session)
        self.subjects = SubjectRepository(session)
        self.idempotency = IdempotencyService(session)

    def _validate_subject(self, user_id: uuid.UUID, subject_id: uuid.UUID | None) -> None:
        if subject_id is not None and self.subjects.get(user_id, subject_id) is None:
            raise _invalid(
                "subjectId",
                "La materia no existe, fue eliminada o no pertenece al usuario.",
            )

    def list(
        self,
        user: User,
        *,
        sync_token: str | None,
        sync_run: str | None,
        cursor: str | None,
        limit: int,
    ) -> StudySessionPage:
        sync = resolve_sync(
            self.session,
            user.id,
            sync_token=sync_token,
            sync_run=sync_run,
        )
        decoded = (
            decode_cursor(cursor, user_id=user.id, collection="study-sessions") if cursor else None
        )
        page = self.repository.list(
            user_id=user.id,
            sync=sync,
            cursor=decoded,
            limit=limit,
        )
        return StudySessionPage(
            items=page.items,
            next_cursor=page.next_cursor,
            has_more=page.has_more,
            sync_token=page.sync_token,
            server_time=page.server_time,
        )

    def get(self, user: User, session_id: uuid.UUID) -> StudySessionOut:
        study_session = self.repository.get(user.id, session_id)
        if study_session is None:
            raise _not_found()
        return StudySessionOut.model_validate(study_session)

    def create(
        self,
        user: User,
        payload: StudySessionInput,
        idempotency_key: uuid.UUID,
    ) -> StudySessionResponse:
        body = payload.model_dump(mode="json", by_alias=True)
        stored = self.idempotency.run(
            user_id=user.id,
            key=idempotency_key,
            scope="study-sessions.create",
            payload=body,
            status_code=201,
            action=lambda: self._create_action(user, payload),
        )
        return StudySessionResponse.model_validate(stored.body)

    def _create_action(self, user: User, payload: StudySessionInput) -> dict[str, Any]:
        if self.repository.exists(payload.id):
            raise _duplicate(payload.id)
        self._validate_subject(user.id, payload.subject_id)

        elapsed = (payload.ended_at - payload.started_at).total_seconds()
        duration_minutes = max(0, int((elapsed - payload.paused_seconds) // 60))
        study_session = self.repository.create(
            user_id=user.id,
            session_id=payload.id,
            subject_id=payload.subject_id,
            mode=payload.mode,
            planned_minutes=payload.planned_minutes,
            paused_seconds=payload.paused_seconds,
            started_at=payload.started_at,
            ended_at=payload.ended_at,
            time_zone=payload.time_zone,
            duration_minutes=duration_minutes,
        )
        try:
            self.session.flush()
        except IntegrityError as exc:
            self.session.rollback()
            raise _duplicate(payload.id) from exc

        reward = RewardService(self.session).award_session(user, study_session)
        return {
            "session": StudySessionOut.model_validate(study_session).model_dump(
                mode="json",
                by_alias=True,
            ),
            "rewardResult": reward.model_dump(mode="json", by_alias=True),
        }

    def statistics(self, user: User) -> StudyStatistics:
        """Agrega todas las sesiones vigentes del usuario."""
        sessions = self.repository.list_all_active(user.id)
        total_minutes = sum(session.duration_minutes for session in sessions)
        total_sessions = len(sessions)

        by_mode: dict[str, _Totals] = {
            "pomodoro": _Totals(),
            "free": _Totals(),
        }
        by_subject: dict[uuid.UUID | None, _Totals] = {}
        daily: dict[date, _Totals] = {}

        for session in sessions:
            by_mode.setdefault(session.mode.value, _Totals()).add(session.duration_minutes)
            by_subject.setdefault(session.subject_id, _Totals()).add(session.duration_minutes)
            local_date = self._local_date(session.started_at, session.time_zone)
            daily.setdefault(local_date, _Totals()).add(session.duration_minutes)

        subject_items = [
            SubjectStatistics(
                subject_id=subject_id,
                sessions=totals.sessions,
                minutes=totals.minutes,
            )
            for subject_id, totals in sorted(
                by_subject.items(),
                key=lambda item: (-item[1].minutes, str(item[0])),
            )
        ]
        daily_items = [
            DailyStatistics(date=day, sessions=totals.sessions, minutes=totals.minutes)
            for day, totals in sorted(daily.items())
        ]

        return StudyStatistics(
            total_sessions=total_sessions,
            total_minutes=total_minutes,
            average_minutes=round(total_minutes / total_sessions, 1) if total_sessions else 0.0,
            by_mode={
                mode: ModeStatistics(sessions=totals.sessions, minutes=totals.minutes)
                for mode, totals in by_mode.items()
            },
            by_subject=subject_items,
            daily=daily_items,
        )

    @staticmethod
    def _local_date(started_at: datetime, time_zone: str) -> date:
        """Fecha local de la sesión según su zona horaria IANA."""
        try:
            zone = ZoneInfo(time_zone)
        except (ZoneInfoNotFoundError, ValueError):
            zone = ZoneInfo("UTC")
        return started_at.astimezone(zone).date()
