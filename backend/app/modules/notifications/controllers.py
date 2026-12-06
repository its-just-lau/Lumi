"""Rutas de dispositivos, ajustes de notificación y cron interno."""

from __future__ import annotations

import logging
import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path, Query, Response, status

from app.core.config import get_settings
from app.core.errors import ApiError
from app.integrations.dependencies import get_push_sender
from app.integrations.fcm import PushSender
from app.modules.auth.dependencies import CurrentUser, SessionDep
from app.modules.notifications.schemas import (
    DeviceRegistrationRequest,
    NotificationSettingsInput,
    NotificationSettingsOut,
    ReminderRunResponse,
)
from app.modules.notifications.services import NotificationService

router = APIRouter(tags=["Notifications"])
logger = logging.getLogger("lumi.notifications")

DeviceId = Annotated[str, Path(alias="deviceId")]
PushSenderDep = Annotated[PushSender, Depends(get_push_sender)]


def require_cron_token(
    x_cron_token: Annotated[str | None, Header(alias="X-Cron-Token")] = None,
) -> str:
    """Exige el token compartido con el workflow de GitHub Actions.

    Sin `REMINDER_CRON_TOKEN` configurado el endpoint queda deshabilitado (503);
    con él, un encabezado ausente o distinto responde 401.
    """
    expected = get_settings().reminder_cron_token
    if not expected:
        raise ApiError(503, "SERVICE_UNAVAILABLE")
    if x_cron_token is None or not secrets.compare_digest(
        x_cron_token.encode("utf-8"),
        expected.encode("utf-8"),
    ):
        raise ApiError(401, "UNAUTHORIZED")
    return x_cron_token


CronAuth = Annotated[str, Depends(require_cron_token)]


@router.post(
    "/notifications/devices",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Registrar o actualizar el token FCM del dispositivo",
    operation_id="registerDevice",
)
def register_device(
    payload: DeviceRegistrationRequest,
    user: CurrentUser,
    session: SessionDep,
) -> Response:
    NotificationService(session).register_device(user, payload)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/notifications/devices/{deviceId}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Dar de baja un dispositivo",
    description=(
        "Es idempotente: borra lógicamente el dispositivo del usuario y responde "
        "204 aunque ya no exista."
    ),
    operation_id="unregisterDevice",
)
def unregister_device(
    device_id: DeviceId,
    user: CurrentUser,
    session: SessionDep,
) -> Response:
    NotificationService(session).unregister_device(user, device_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/users/me/notification-settings",
    response_model=NotificationSettingsOut,
    summary="Consultar ajustes de notificaciones",
    description=(
        "Sin fila guardada devuelve los valores por defecto: todo activo, "
        "estudio 20:00 y racha 18:00."
    ),
    operation_id="getNotificationSettings",
)
def get_notification_settings(
    user: CurrentUser,
    session: SessionDep,
) -> NotificationSettingsOut:
    return NotificationService(session).get_settings(user)


@router.put(
    "/users/me/notification-settings",
    response_model=NotificationSettingsOut,
    summary="Actualizar ajustes de notificaciones",
    description=(
        "Sin `If-Match`, como define `api/openapi.yaml` v1.5.0. `reminderTime` y "
        "`streakReminderTime` son opcionales; si se omiten se conservan las horas "
        "actuales."
    ),
    operation_id="updateNotificationSettings",
)
def update_notification_settings(
    payload: NotificationSettingsInput,
    user: CurrentUser,
    session: SessionDep,
) -> NotificationSettingsOut:
    return NotificationService(session).update_settings(user, payload)


@router.post(
    "/internal/jobs/reminders",
    response_model=ReminderRunResponse,
    include_in_schema=False,
    summary="Ejecutar recordatorios (interno)",
    operation_id="runReminderJobs",
)
def run_reminders(
    _cron: CronAuth,
    session: SessionDep,
    sender: PushSenderDep,
    compact: bool = Query(
        default=False,
        description="Devuelve 204 sin cuerpo para schedulers HTTP externos.",
    ),
) -> ReminderRunResponse | Response:
    """Endpoint interno que llama el workflow `reminders-cron.yml`.

    No forma parte de `api/openapi.yaml`: es una tarea operativa protegida por
    `X-Cron-Token`, no una ruta pública para la app.
    """
    result = NotificationService(session, sender).run_reminders()
    logger.info(
        "Cron de recordatorios completado: usersEvaluated=%s notificationsSent=%s failures=%s",
        result.users_evaluated,
        result.notifications_sent,
        result.failures,
    )
    if compact:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    return ReminderRunResponse(
        users_evaluated=result.users_evaluated,
        notifications_sent=result.notifications_sent,
        failures=result.failures,
    )
