"""Esquemas de sesiones de estudio y estadísticas."""

from __future__ import annotations

import uuid
from datetime import date

from pydantic import Field, model_validator

from app.core.schemas import CamelModel, CamelResponse, Instant, TimeZone
from app.modules.study.entities import StudyMode, StudySessionStatus
from app.shared.rewards import RewardResultOut


class StudySessionInput(CamelModel):
    """Cuerpo de `POST /study-sessions`."""

    id: uuid.UUID
    subject_id: uuid.UUID | None = None
    mode: StudyMode
    planned_minutes: int | None = Field(default=None, ge=1)
    paused_seconds: int = Field(ge=0)
    started_at: Instant
    ended_at: Instant
    time_zone: TimeZone

    @model_validator(mode="after")
    def _valid_interval(self) -> StudySessionInput:
        elapsed = (self.ended_at - self.started_at).total_seconds()
        if elapsed <= 0:
            raise ValueError("endedAt debe ser posterior a startedAt.")
        if self.paused_seconds > elapsed:
            raise ValueError("pausedSeconds no puede superar el tiempo transcurrido.")
        return self


class StudySessionOut(CamelResponse):
    """Esquema `StudySession` del contrato."""

    id: uuid.UUID
    subject_id: uuid.UUID | None = None
    mode: StudyMode
    planned_minutes: int | None = None
    paused_seconds: int
    started_at: Instant
    ended_at: Instant
    time_zone: str
    duration_minutes: int
    status: StudySessionStatus
    version: int
    updated_at: Instant
    deleted_at: Instant | None = None


class StudySessionResponse(CamelResponse):
    """Esquema `StudySessionResponse` del contrato."""

    session: StudySessionOut
    reward_result: RewardResultOut | None = None


class StudySessionPage(CamelResponse):
    """Esquema `StudySessionPage` del contrato."""

    items: list[StudySessionOut]
    next_cursor: str | None
    has_more: bool
    sync_token: str
    server_time: Instant


class ModeStatistics(CamelResponse):
    """Totales de un modo de estudio (pomodoro o libre)."""

    sessions: int
    minutes: int


class SubjectStatistics(CamelResponse):
    """Totales agrupados por materia; `subjectId` nulo es "sin materia"."""

    subject_id: uuid.UUID | None = None
    sessions: int
    minutes: int


class DailyStatistics(CamelResponse):
    """Totales de un día en la zona horaria de cada sesión."""

    date: date
    sessions: int
    minutes: int


class StudyStatistics(CamelResponse):
    """Respuesta de `GET /study-sessions/statistics`.

    El contrato deja el cuerpo abierto (`additionalProperties: true`); este
    esquema documenta las claves que entrega el servidor.
    """

    total_sessions: int
    total_minutes: int
    average_minutes: float
    by_mode: dict[str, ModeStatistics]
    by_subject: list[SubjectStatistics]
    daily: list[DailyStatistics]
