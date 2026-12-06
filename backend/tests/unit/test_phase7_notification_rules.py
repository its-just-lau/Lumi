"""Pruebas unitarias de la Fase 7: reglas y esquemas de notificaciones."""

from __future__ import annotations

from datetime import UTC, datetime, time

import pytest
from pydantic import ValidationError

from app.modules.notifications.entities import NotificationKind
from app.modules.notifications.rules import (
    message_for,
    should_send_streak_warning,
    should_send_study_reminder,
    should_send_task_due,
)
from app.modules.notifications.schemas import (
    DeviceRegistrationRequest,
    NotificationSettingsInput,
    NotificationSettingsOut,
    ReminderRunResponse,
)


def _hora(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, 3, hour, minute, tzinfo=UTC)


def test_recordatorio_de_estudio_respeta_la_hora_y_la_actividad() -> None:
    assert should_send_study_reminder(
        now_local=_hora(20, 0),
        reminder_time=time(20, 0),
        studied_today=False,
    )
    assert not should_send_study_reminder(
        now_local=_hora(20, 4),
        reminder_time=time(20, 0),
        studied_today=False,
    )
    assert not should_send_study_reminder(
        now_local=_hora(19, 59),
        reminder_time=time(20, 0),
        studied_today=False,
    )
    assert not should_send_study_reminder(
        now_local=_hora(21, 0),
        reminder_time=time(20, 0),
        studied_today=True,
    )


def test_tareas_solo_se_avisan_en_la_ventana_configurada() -> None:
    assert should_send_task_due(
        now_local=_hora(8, 0),
        pending_today=2,
        task_time=time(8, 0),
    )
    assert not should_send_task_due(
        now_local=_hora(7, 59),
        pending_today=2,
        task_time=time(8, 0),
    )
    assert not should_send_task_due(
        now_local=_hora(8, 5),
        pending_today=2,
        task_time=time(8, 0),
    )
    assert not should_send_task_due(
        now_local=_hora(10, 0),
        pending_today=0,
        task_time=time(8, 0),
    )


def test_racha_en_peligro_solo_con_racha_activa_y_sin_estudiar() -> None:
    assert should_send_streak_warning(
        now_local=_hora(18, 0),
        current_streak=4,
        studied_today=False,
        streak_time=time(18, 0),
    )
    assert not should_send_streak_warning(
        now_local=_hora(17, 59),
        current_streak=4,
        studied_today=False,
        streak_time=time(18, 0),
    )
    assert should_send_streak_warning(
        now_local=_hora(21, 30),
        current_streak=4,
        studied_today=False,
        streak_time=time(21, 30),
    )
    assert not should_send_streak_warning(
        now_local=_hora(21, 35),
        current_streak=4,
        studied_today=False,
        streak_time=time(21, 30),
    )
    assert not should_send_streak_warning(
        now_local=_hora(21, 29),
        current_streak=4,
        studied_today=False,
        streak_time=time(21, 30),
    )
    assert not should_send_streak_warning(
        now_local=_hora(19, 0),
        current_streak=0,
        studied_today=False,
        streak_time=time(18, 0),
    )
    assert not should_send_streak_warning(
        now_local=_hora(19, 0),
        current_streak=4,
        studied_today=True,
        streak_time=time(18, 0),
    )


def test_los_textos_se_traducen_y_cuentan_las_tareas() -> None:
    title, body = message_for(NotificationKind.TASK_DUE, "es", task_count=1)
    assert title == "Tienes tareas para hoy"
    assert body == "Tienes 1 tarea pendiente para hoy."

    _, body = message_for(NotificationKind.TASK_DUE, "es", task_count=3)
    assert body == "Tienes 3 tareas pendientes para hoy."

    title, body = message_for(NotificationKind.STREAK_AT_RISK, "en-US")
    assert title == "Your streak is at risk"
    assert "haven't studied" in body

    # Un idioma no soportado cae en español, como el resto del API.
    assert message_for(NotificationKind.STUDY_REMINDER, "fr")[0] == "Es hora de estudiar"


def test_registro_de_dispositivo_valida_plataforma_y_limpia_espacios() -> None:
    payload = DeviceRegistrationRequest(
        deviceId="  pixel-7  ",
        fcmToken="  token-123  ",
        platform="android",
        locale="en-US",
    )
    assert payload.device_id == "pixel-7"
    assert payload.fcm_token == "token-123"
    assert payload.locale == "en"

    with pytest.raises(ValidationError):
        DeviceRegistrationRequest(
            deviceId="pixel-7",
            fcmToken="token-123",
            platform="ios",  # type: ignore[arg-type]
        )

    with pytest.raises(ValidationError):
        DeviceRegistrationRequest(deviceId="", fcmToken="token-123", platform="android")


def test_los_ajustes_exigen_los_tres_interruptores() -> None:
    with pytest.raises(ValidationError):
        NotificationSettingsInput.model_validate({"studyReminder": True, "taskDue": True})

    payload = NotificationSettingsInput.model_validate(
        {
            "studyReminder": True,
            "taskDue": False,
            "streakAtRisk": True,
            "reminderTime": "07:30",
            "streakReminderTime": "21:45",
            "taskReminderTime": "09:00",
        }
    )
    assert payload.reminder_time == time(7, 30)
    assert payload.streak_reminder_time == time(21, 45)
    assert payload.task_reminder_time == time(9, 0)


def test_las_respuestas_usan_camel_case_y_hora_corta() -> None:
    settings = NotificationSettingsOut(
        study_reminder=True,
        task_due=False,
        streak_at_risk=True,
        reminder_time=time(20, 0),
        streak_reminder_time=time(18, 0),
        task_reminder_time=time(8, 0),
    )
    body = settings.model_dump(mode="json", by_alias=True)
    assert body == {
        "studyReminder": True,
        "taskDue": False,
        "streakAtRisk": True,
        "reminderTime": "20:00",
        "streakReminderTime": "18:00",
        "taskReminderTime": "08:00",
    }

    run = ReminderRunResponse(users_evaluated=1, notifications_sent=2, failures=0)
    assert run.model_dump(mode="json", by_alias=True)["notificationsSent"] == 2
