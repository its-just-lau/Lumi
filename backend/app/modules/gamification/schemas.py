"""Esquemas de billetera, progreso, racha y logros."""

from __future__ import annotations

import uuid
from datetime import date

from pydantic import Field

from app.core.schemas import CamelResponse, Instant
from app.modules.gamification.entities import WalletTransactionType
from app.shared.rewards import StreakOut, WalletOut


class WalletTransactionOut(CamelResponse):
    """Esquema abierto de `/wallet/transactions` acordado en el plan."""

    id: uuid.UUID
    type: WalletTransactionType
    xp: int
    gems: int
    created_at: Instant
    reference_id: uuid.UUID | None = None


class WalletTransactionPage(CamelResponse):
    """Lista paginada de movimientos (sin `syncToken`)."""

    items: list[WalletTransactionOut]
    next_cursor: str | None
    has_more: bool


class ProgressSummary(CamelResponse):
    """Respuesta de `GET /progress`."""

    total_study_minutes: int = Field(default=0, ge=0)
    completed_tasks: int = Field(default=0, ge=0)
    current_streak: int = Field(default=0, ge=0)
    longest_streak: int = Field(default=0, ge=0)
    level: int = Field(default=1, ge=1)
    xp: int = Field(default=0, ge=0)
    completed_lessons: int = Field(default=0, ge=0)


class WeeklyDay(CamelResponse):
    """Un día de la ventana semanal, en la zona horaria del usuario."""

    date: date
    minutes: int = Field(default=0, ge=0)
    xp: int = Field(default=0, ge=0)


class WeeklyProgress(CamelResponse):
    """Respuesta de `GET /progress/weekly`."""

    days: list[WeeklyDay]
    total_minutes: int = Field(default=0, ge=0)
    goal_minutes: int = Field(default=0, ge=0)
    weekly_xp: int = Field(default=0, ge=0)


class AchievementProgress(CamelResponse):
    """Avance hacia la meta del logro."""

    current: int = Field(default=0, ge=0)
    target: int = Field(default=1, ge=1)


class AchievementOut(CamelResponse):
    """Un logro del catálogo con su estado para el usuario."""

    code: str
    title: str
    description: str
    unlocked: bool
    unlocked_at: Instant | None = None
    progress: AchievementProgress


class AchievementPage(CamelResponse):
    """Respuesta de `GET /progress/achievements`."""

    items: list[AchievementOut]


class StreakResponse(StreakOut):
    """Alias explícito para documentar la respuesta de `/progress/streak`."""


__all__ = [
    "AchievementOut",
    "AchievementPage",
    "AchievementProgress",
    "ProgressSummary",
    "StreakResponse",
    "WalletOut",
    "WalletTransactionOut",
    "WalletTransactionPage",
    "WeeklyDay",
    "WeeklyProgress",
]
