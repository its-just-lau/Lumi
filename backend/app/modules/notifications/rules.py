"""Reglas de envío y textos de los recordatorios.

Los horarios son configurables por usuario y quedan documentados en
`backend/README.md`:

- El recordatorio de estudio se envía a partir de la hora elegida por el usuario.
- Las tareas y la racha no se avisan de madrugada: desde `REMINDER_QUIET_FROM_HOUR`
  (8:00) y desde la hora de racha elegida (18:00 por defecto), respectivamente.
- Cada tipo se envía como máximo una vez por día local y usuario, salvo que
  `REMINDER_DEDUPLICATION_ENABLED` esté en `false` (solo para pruebas).
"""

from __future__ import annotations

from datetime import datetime, time

from app.modules.notifications.entities import NotificationKind

DEFAULT_REMINDER_TIME = time(20, 0)
DEFAULT_STREAK_TIME = time(18, 0)
DEFAULT_LOCALE = "es"

MESSAGES: dict[str, dict[NotificationKind, tuple[str, str]]] = {
    "es": {
        NotificationKind.STUDY_REMINDER: (
            "Es hora de estudiar",
            "Dedica unos minutos a tu material de hoy. Tus metas te esperan.",
        ),
        NotificationKind.TASK_DUE: (
            "Tienes tareas para hoy",
            "Revisa tus pendientes y complétalos antes de que termine el día.",
        ),
        NotificationKind.STREAK_AT_RISK: (
            "Tu racha está en peligro",
            "Aún no estudias hoy. Unos minutos bastan para mantener tu racha.",
        ),
    },
    "en": {
        NotificationKind.STUDY_REMINDER: (
            "It's study time",
            "Spend a few minutes on today's material. Your goals are waiting.",
        ),
        NotificationKind.TASK_DUE: (
            "You have tasks due today",
            "Check your pending tasks and finish them before the day ends.",
        ),
        NotificationKind.STREAK_AT_RISK: (
            "Your streak is at risk",
            "You haven't studied today. A few minutes are enough to keep it alive.",
        ),
    },
}


def should_send_study_reminder(
    *,
    now_local: datetime,
    reminder_time: time,
    studied_today: bool,
) -> bool:
    """Avisa si ya pasó la hora elegida y hoy no hay sesión de estudio."""
    if studied_today:
        return False
    current = now_local.time().replace(tzinfo=None)
    return current >= reminder_time.replace(tzinfo=None)


def should_send_task_due(
    *,
    now_local: datetime,
    pending_today: int,
    quiet_from_hour: int,
) -> bool:
    """Avisa de tareas que vencen hoy, después de la hora de silencio."""
    return pending_today > 0 and now_local.hour >= quiet_from_hour


def should_send_streak_warning(
    *,
    now_local: datetime,
    current_streak: int,
    studied_today: bool,
    streak_time: time,
) -> bool:
    """Avisa de una racha activa que se pierde si hoy no hay actividad."""
    if current_streak <= 0 or studied_today:
        return False
    current = now_local.time().replace(tzinfo=None)
    return current >= streak_time.replace(tzinfo=None)


def localized(locale: str | None) -> str:
    """Devuelve `es` o `en`; cualquier otro valor cae en español."""
    primary = (locale or DEFAULT_LOCALE).split("-")[0].split("_")[0].lower()
    return primary if primary in MESSAGES else DEFAULT_LOCALE


def message_for(
    kind: NotificationKind,
    locale: str | None,
    *,
    task_count: int = 0,
) -> tuple[str, str]:
    """Título y cuerpo del aviso en el idioma del dispositivo."""
    title, body = MESSAGES[localized(locale)][kind]
    if kind is NotificationKind.TASK_DUE and task_count > 0:
        if localized(locale) == "en":
            noun = "task" if task_count == 1 else "tasks"
            body = f"You have {task_count} pending {noun} for today."
        else:
            noun = "tarea pendiente" if task_count == 1 else "tareas pendientes"
            body = f"Tienes {task_count} {noun} para hoy."
    return title, body
