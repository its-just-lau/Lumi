"""Esquemas de dispositivos, ajustes de notificación y cron interno."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, field_validator

from app.core.schemas import CamelModel, CamelResponse, LocalTime


class DeviceRegistrationRequest(CamelModel):
    """Cuerpo de `POST /notifications/devices` (esquema `DeviceRegistration`)."""

    device_id: str = Field(min_length=1, max_length=128)
    fcm_token: str = Field(min_length=1, max_length=4096)
    platform: Literal["android"]
    locale: str | None = Field(default=None, max_length=8)

    @field_validator("device_id", "fcm_token")
    @classmethod
    def _clean_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("El valor no puede estar vacío.")
        return value

    @field_validator("locale")
    @classmethod
    def _normalize_locale(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip().lower().split("-")[0].split("_")[0]
        if not value:
            return None
        return value[:8]


class NotificationSettingsOut(CamelResponse):
    """Esquema `NotificationSettings` de respuesta."""

    study_reminder: bool
    task_due: bool
    streak_at_risk: bool
    reminder_time: LocalTime | None = None
    streak_reminder_time: LocalTime | None = None
    task_reminder_time: LocalTime | None = None


class NotificationSettingsInput(CamelModel):
    """Cuerpo de `PUT /users/me/notification-settings`.

    Los tres interruptores son obligatorios, como en el contrato. Las horas son
    opcionales: si se omiten se conserva la hora actual; si la cuenta todavía no
    tiene ajustes se usan `20:00` (estudio), `18:00` (racha) y `08:00` (tareas).
    """

    study_reminder: bool
    task_due: bool
    streak_at_risk: bool
    reminder_time: LocalTime | None = None
    streak_reminder_time: LocalTime | None = None
    task_reminder_time: LocalTime | None = None


class ReminderRunResponse(CamelModel):
    """Respuesta del endpoint interno de recordatorios (fuera del contrato)."""

    users_evaluated: int
    notifications_sent: int
    failures: int
