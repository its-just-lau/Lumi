"""Reglas de recompensa y cálculos de racha y nivel.

Los valores son **provisionales** hasta confirmarlos con el equipo; se
documentan en `backend/README.md`. Toda la economía se calcula en el servidor:
el cliente nunca envía XP ni gemas.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from itertools import pairwise
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Recompensa de una tarea completada por primera vez.
TASK_XP = 20
TASK_GEMS = 10

# Recompensa por completar una lección y por aprobar un cuestionario.
LESSON_XP = 10
LESSON_GEMS = 5
QUIZ_PASS_XP = 15
QUIZ_PASS_GEMS = 5
QUIZ_PERFECT_XP = 10
QUIZ_PERFECT_GEMS = 5

# Recompensa de una sesión de estudio, por minuto neto.
XP_PER_MINUTE = 2
GEMS_PER_MINUTE = 1
MIN_SESSION_MINUTES = 5

# Tope diario para evitar abusos con sesiones fabricadas.
DAILY_XP_CAP = 600
DAILY_GEMS_CAP = 300

# XP necesaria para subir de nivel.
LEVEL_XP = 100


@dataclass(frozen=True)
class Reward:
    """Cantidad de XP y gemas que otorga una acción."""

    xp: int
    gems: int


def task_reward() -> Reward:
    """Premio fijo por completar una tarea."""
    return Reward(xp=TASK_XP, gems=TASK_GEMS)


def session_reward(minutes: int) -> Reward | None:
    """Premio de una sesión de estudio o `None` si es demasiado corta."""
    if minutes < MIN_SESSION_MINUTES:
        return None
    return Reward(xp=minutes * XP_PER_MINUTE, gems=minutes * GEMS_PER_MINUTE)


def lesson_reward() -> Reward:
    """Premio fijo por completar una lección por primera vez."""
    return Reward(xp=LESSON_XP, gems=LESSON_GEMS)


def quiz_reward(*, perfect: bool) -> Reward:
    """Premio por aprobar un cuestionario, con bonus si es perfecto."""
    xp = QUIZ_PASS_XP + (QUIZ_PERFECT_XP if perfect else 0)
    gems = QUIZ_PASS_GEMS + (QUIZ_PERFECT_GEMS if perfect else 0)
    return Reward(xp=xp, gems=gems)


def level_for(xp: int) -> int:
    """Nivel derivado del XP acumulado: 1, 2, ... cada 100 XP."""
    return max(1, xp // LEVEL_XP + 1)


def user_zone(time_zone: str | None) -> ZoneInfo:
    """Zona horaria IANA del usuario, con UTC como respaldo."""
    try:
        return ZoneInfo(time_zone or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def local_date(instant: datetime, time_zone: str | None) -> date:
    """Fecha local de un instante en la zona horaria del usuario."""
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=user_zone("UTC"))
    return instant.astimezone(user_zone(time_zone)).date()


def compute_streak(active_dates: set[date], today: date) -> tuple[int, int]:
    """Devuelve `(racha actual, racha más larga)` a partir de los días activos.

    La racha actual se conserva si la última actividad fue ayer: el usuario
    todavía tiene el día de hoy para continuar. Si la última actividad es más
    antigua, la racha actual es 0.
    """
    if not active_dates:
        return 0, 0

    ordered = sorted(active_dates)
    longest = 1
    running = 1
    for previous, current in pairwise(ordered):
        if current == previous + timedelta(days=1):
            running += 1
            longest = max(longest, running)
        else:
            running = 1

    cursor = today if today in active_dates else today - timedelta(days=1)
    current_streak = 0
    while cursor in active_dates:
        current_streak += 1
        cursor -= timedelta(days=1)

    return current_streak, longest
