"""Reglas de negocio de dispositivos, ajustes y recordatorios push."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy.orm import Session

from app.integrations.fcm import InvalidPushToken, PushError, PushSender
from app.modules.auth.entities import User
from app.modules.gamification.rewards import compute_streak, user_zone
from app.modules.notifications.entities import (
    Device,
    DevicePlatform,
    NotificationKind,
)
from app.modules.notifications.repositories import (
    DeliveryRepository,
    DeviceRepository,
    ReminderRepository,
    SettingsRepository,
)
from app.modules.notifications.rules import (
    DEFAULT_REMINDER_TIME,
    DEFAULT_STREAK_TIME,
    DEFAULT_TASK_TIME,
    message_for,
    should_send_streak_warning,
    should_send_study_reminder,
    should_send_task_due,
)
from app.modules.notifications.schemas import (
    DeviceRegistrationRequest,
    NotificationSettingsInput,
    NotificationSettingsOut,
)


@dataclass(frozen=True)
class ReminderRunResult:
    """Resumen de una ejecución del cron interno."""

    users_evaluated: int
    notifications_sent: int
    failures: int


def _settings_out(
    study_reminder: bool,
    task_due: bool,
    streak_at_risk: bool,
    reminder_time: time,
    streak_reminder_time: time,
    task_reminder_time: time,
) -> NotificationSettingsOut:
    return NotificationSettingsOut(
        study_reminder=study_reminder,
        task_due=task_due,
        streak_at_risk=streak_at_risk,
        reminder_time=reminder_time,
        streak_reminder_time=streak_reminder_time,
        task_reminder_time=task_reminder_time,
    )


class NotificationService:
    """Dispositivos, ajustes y envío de recordatorios."""

    def __init__(self, session: Session, push_sender: PushSender | None = None) -> None:
        self.session = session
        # Solo el cron necesita el enviador: registrar un dispositivo o leer los
        # ajustes no debe exigir credenciales de Firebase en producción.
        self.push_sender = push_sender
        self.devices = DeviceRepository(session)
        self.settings = SettingsRepository(session)
        self.deliveries = DeliveryRepository(session)
        self.reminders = ReminderRepository(session)

    # ----- Dispositivos -----

    def register_device(self, user: User, payload: DeviceRegistrationRequest) -> None:
        """Registra o actualiza el token de un dispositivo.

        Un mismo token FCM pertenece a un solo dispositivo físico. Si la cuenta
        cambió (por ejemplo, tras cerrar sesión y entrar con otra), la fila se
        mueve a la cuenta actual en lugar de duplicarse; así no se envían avisos
        a quien ya no tiene la sesión abierta.
        """
        now = datetime.now(UTC)
        by_token = self.devices.by_token(payload.fcm_token)
        by_device = self.devices.by_device(user.id, payload.device_id)

        if by_token is not None and by_device is not None and by_token.id != by_device.id:
            # El token ya estaba en otro registro del mismo usuario; la fila por
            # `deviceId` queda obsoleta y se elimina para liberar la clave única.
            # Se hace `flush` antes de mover el token para que el DELETE llegue a
            # la base antes del UPDATE y no choque con `(user_id, device_id)`.
            self.devices.remove(by_device)
            self.session.flush()
            by_device = None

        device = by_token or by_device
        if device is None:
            device = Device(
                user_id=user.id,
                device_id=payload.device_id,
                fcm_token=payload.fcm_token,
                platform=DevicePlatform(payload.platform),
                locale=payload.locale or user.locale or "es",
                last_seen_at=now,
            )
            self.devices.add(device)
        else:
            device.user_id = user.id
            device.device_id = payload.device_id
            device.fcm_token = payload.fcm_token
            device.platform = DevicePlatform(payload.platform)
            device.locale = payload.locale or user.locale or "es"
            device.deleted_at = None
            device.last_seen_at = now

        self.session.commit()

    def unregister_device(self, user: User, device_id: str) -> None:
        """Da de baja el dispositivo; repetir la operación sigue siendo 204."""
        device = self.devices.by_device(user.id, device_id)
        if device is not None and device.deleted_at is None:
            device.deleted_at = datetime.now(UTC)
            self.session.commit()

    # ----- Ajustes -----

    def get_settings(self, user: User) -> NotificationSettingsOut:
        setting = self.settings.get(user.id)
        if setting is None:
            return _settings_out(
                True,
                True,
                True,
                DEFAULT_REMINDER_TIME,
                DEFAULT_STREAK_TIME,
                DEFAULT_TASK_TIME,
            )
        return _settings_out(
            setting.study_reminder,
            setting.task_due,
            setting.streak_at_risk,
            setting.reminder_time or DEFAULT_REMINDER_TIME,
            setting.streak_reminder_time or DEFAULT_STREAK_TIME,
            setting.task_reminder_time or DEFAULT_TASK_TIME,
        )

    def update_settings(
        self,
        user: User,
        payload: NotificationSettingsInput,
    ) -> NotificationSettingsOut:
        current = self.settings.get(user.id)
        reminder_time = (
            payload.reminder_time
            or (current.reminder_time if current is not None else None)
            or DEFAULT_REMINDER_TIME
        )
        streak_reminder_time = (
            payload.streak_reminder_time
            or (current.streak_reminder_time if current is not None else None)
            or DEFAULT_STREAK_TIME
        )
        task_reminder_time = (
            payload.task_reminder_time
            or (current.task_reminder_time if current is not None else None)
            or DEFAULT_TASK_TIME
        )
        previous_reminder_time = current.reminder_time if current is not None else None
        previous_streak_reminder_time = (
            current.streak_reminder_time if current is not None else None
        )
        previous_task_reminder_time = current.task_reminder_time if current is not None else None
        setting = self.settings.upsert(
            user.id,
            study_reminder=payload.study_reminder,
            task_due=payload.task_due,
            streak_at_risk=payload.streak_at_risk,
            reminder_time=reminder_time,
            streak_reminder_time=streak_reminder_time,
            task_reminder_time=task_reminder_time,
        )

        # Si cambia una hora, se olvida el envío de hoy de ese tipo: con la
        # deduplicación activa el usuario debe volver a recibir el aviso a la
        # hora nueva aunque ya lo hubiera recibido antes.
        changed: list[NotificationKind] = []
        if previous_reminder_time != setting.reminder_time:
            changed.append(NotificationKind.STUDY_REMINDER)
        if previous_streak_reminder_time != setting.streak_reminder_time:
            changed.append(NotificationKind.STREAK_AT_RISK)
        if previous_task_reminder_time != setting.task_reminder_time:
            changed.append(NotificationKind.TASK_DUE)
        if changed:
            hoy = datetime.now(UTC).astimezone(user_zone(user.time_zone)).date()
            self.deliveries.forget_day(user.id, changed, hoy)

        self.session.commit()
        return _settings_out(
            setting.study_reminder,
            setting.task_due,
            setting.streak_at_risk,
            setting.reminder_time,
            setting.streak_reminder_time,
            setting.task_reminder_time,
        )

    # ----- Cron de recordatorios -----

    def run_reminders(self, *, now: datetime | None = None) -> ReminderRunResult:
        """Evalúa a los usuarios con dispositivos y envía lo que corresponda.

        Cada aviso solo se considera candidato durante su hora y minuto
        configurados. La tabla de entregas evita repetir una misma combinación
        de tipo, fecha y minuto configurado, pero permite otra hora el mismo día.
        """
        if self.push_sender is None:  # pragma: no cover - el cron siempre lo inyecta
            raise RuntimeError("El cron de recordatorios necesita un PushSender")

        instant = now or datetime.now(UTC)
        users = self.devices.users_with_devices()
        sent = 0
        failures = 0

        for user in users:
            zone = user_zone(user.time_zone)
            now_local = instant.astimezone(zone)
            today = now_local.date()
            start = datetime.combine(today, time.min, tzinfo=zone).astimezone(UTC)
            end = datetime.combine(today + timedelta(days=1), time.min, tzinfo=zone).astimezone(UTC)

            devices = self.devices.list_active(user.id)
            if not devices:
                continue

            setting = self.settings.get(user.id)
            study_enabled = setting.study_reminder if setting is not None else True
            task_enabled = setting.task_due if setting is not None else True
            streak_enabled = setting.streak_at_risk if setting is not None else True
            reminder_time = (
                setting.reminder_time
                if setting is not None and setting.reminder_time is not None
                else DEFAULT_REMINDER_TIME
            )
            streak_time = (
                setting.streak_reminder_time
                if setting is not None and setting.streak_reminder_time is not None
                else DEFAULT_STREAK_TIME
            )
            task_time = (
                setting.task_reminder_time
                if setting is not None and setting.task_reminder_time is not None
                else DEFAULT_TASK_TIME
            )

            studied_today = self.reminders.has_study_session(user.id, start=start, end=end)
            pending_today = self.reminders.pending_tasks_due(user.id, today) if task_enabled else 0

            candidates: list[tuple[NotificationKind, int, time]] = []
            if study_enabled and should_send_study_reminder(
                now_local=now_local,
                reminder_time=reminder_time,
                studied_today=studied_today,
            ):
                candidates.append((NotificationKind.STUDY_REMINDER, 0, reminder_time))
            if task_enabled and should_send_task_due(
                now_local=now_local,
                pending_today=pending_today,
                task_time=task_time,
            ):
                candidates.append((NotificationKind.TASK_DUE, pending_today, task_time))
            if streak_enabled and not studied_today:
                current_streak, _ = compute_streak(
                    self.reminders.active_study_dates(user.id),
                    today,
                )
                if should_send_streak_warning(
                    now_local=now_local,
                    current_streak=current_streak,
                    studied_today=studied_today,
                    streak_time=streak_time,
                ):
                    candidates.append((NotificationKind.STREAK_AT_RISK, 0, streak_time))

            for kind, task_count, scheduled_minute in candidates:
                # La idempotencia se limita a la hora configurada, no al día:
                # cambiar 08:00 por 09:00 permite un envío nuevo el mismo día.
                if self.deliveries.already_sent(
                    user.id,
                    kind,
                    today,
                    scheduled_minute,
                ):
                    continue
                devices = [device for device in devices if device.deleted_at is None]
                if not devices:
                    break
                delivered = self._deliver(
                    user,
                    kind,
                    today,
                    devices,
                    task_count=task_count,
                    now=instant,
                )
                failures += delivered[1]
                if delivered[0] > 0:
                    self.deliveries.record(
                        user.id,
                        kind,
                        today,
                        scheduled_minute=scheduled_minute,
                        devices_sent=delivered[0],
                        sent_at=instant,
                    )
                    sent += 1

        self.session.commit()
        return ReminderRunResult(
            users_evaluated=len(users),
            notifications_sent=sent,
            failures=failures,
        )

    def _deliver(
        self,
        user: User,
        kind: NotificationKind,
        today: date,
        devices: list[Device],
        *,
        task_count: int,
        now: datetime,
    ) -> tuple[int, int]:
        """Envía a todos los dispositivos y devuelve `(entregados, fallos)`."""
        delivered = 0
        failures = 0
        for device in devices:
            title, body = message_for(
                kind,
                device.locale or user.locale,
                task_count=task_count,
            )
            try:
                self.push_sender.send(
                    token=device.fcm_token,
                    title=title,
                    body=body,
                    data={"type": kind.value, "date": today.isoformat()},
                )
            except InvalidPushToken:
                # El token murió: se da de baja para no reintentar cada pasada.
                device.deleted_at = now
                failures += 1
            except PushError:
                failures += 1
            else:
                delivered += 1
        return delivered, failures


__all__ = ["NotificationService", "ReminderRunResult"]
