"""Reglas de envío y textos de los recordatorios.

Los horarios son configurables por usuario y quedan documentados en
`backend/README.md`:

- Cada aviso se envía únicamente en la hora y minuto elegidos por el usuario.
  Las tareas usan `08:00` por defecto y la racha `18:00`.
- Cada pasada evalúa los tipos en su hora y minuto local configurados.
"""

from __future__ import annotations

from datetime import datetime, time

from app.modules.notifications.entities import NotificationKind

DEFAULT_REMINDER_TIME = time(20, 0)
DEFAULT_STREAK_TIME = time(18, 0)
DEFAULT_TASK_TIME = time(8, 0)
DEFAULT_LOCALE = "es"


def is_at_reminder_time(*, now_local: datetime, reminder_time: time) -> bool:
    """Permite enviar únicamente en la hora y minuto configurados."""
    return now_local.hour == reminder_time.hour and now_local.minute == reminder_time.minute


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
    """Avisa únicamente en la hora y minuto elegidos."""
    if studied_today:
        return False
    return is_at_reminder_time(now_local=now_local, reminder_time=reminder_time)


def should_send_task_due(
    *,
    now_local: datetime,
    pending_today: int,
    task_time: time,
) -> bool:
    """Avisa tareas pendientes en la hora y minuto configurados."""
    return pending_today > 0 and is_at_reminder_time(
        now_local=now_local,
        reminder_time=task_time,
    )


def should_send_streak_warning(
    *,
    now_local: datetime,
    current_streak: int,
    studied_today: bool,
    streak_time: time,
) -> bool:
    """Avisa de una racha activa en la hora y minuto configurados."""
    if current_streak <= 0 or studied_today:
        return False
    return is_at_reminder_time(now_local=now_local, reminder_time=streak_time)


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
