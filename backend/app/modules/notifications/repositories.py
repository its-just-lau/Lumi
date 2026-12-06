"""Acceso a datos de dispositivos, ajustes y recordatorios."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.modules.auth.entities import User
from app.modules.gamification.rewards import local_date
from app.modules.notifications.entities import (
    Device,
    NotificationDelivery,
    NotificationKind,
    NotificationSetting,
)
from app.modules.study.entities import StudySession
from app.modules.tasks.entities import Task, TaskStatus


class DeviceRepository:
    """Tokens FCM vigentes y su relación con la cuenta."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def by_token(self, fcm_token: str) -> Device | None:
        return self.session.scalar(select(Device).where(Device.fcm_token == fcm_token))

    def by_device(self, user_id: uuid.UUID, device_id: str) -> Device | None:
        return self.session.scalar(
            select(Device).where(Device.user_id == user_id, Device.device_id == device_id)
        )

    def list_active(self, user_id: uuid.UUID) -> list[Device]:
        return list(
            self.session.scalars(
                select(Device).where(Device.user_id == user_id, Device.deleted_at.is_(None))
            )
        )

    def users_with_devices(self) -> list[User]:
        """Cuentas vigentes con al menos un dispositivo activo."""
        return list(
            self.session.scalars(
                select(User)
                .join(Device, Device.user_id == User.id)
                .where(User.deleted_at.is_(None), Device.deleted_at.is_(None))
                .distinct()
            )
        )

    def add(self, device: Device) -> None:
        self.session.add(device)

    def remove(self, device: Device) -> None:
        self.session.delete(device)


class SettingsRepository:
    """Ajustes de notificación por usuario."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, user_id: uuid.UUID) -> NotificationSetting | None:
        return self.session.get(NotificationSetting, user_id)

    def upsert(
        self,
        user_id: uuid.UUID,
        *,
        study_reminder: bool,
        task_due: bool,
        streak_at_risk: bool,
        reminder_time: time,
        streak_reminder_time: time,
        task_reminder_time: time,
    ) -> NotificationSetting:
        setting = self.get(user_id)
        if setting is None:
            setting = NotificationSetting(user_id=user_id)
            self.session.add(setting)
        setting.study_reminder = study_reminder
        setting.task_due = task_due
        setting.streak_at_risk = streak_at_risk
        setting.reminder_time = reminder_time
        setting.streak_reminder_time = streak_reminder_time
        setting.task_reminder_time = task_reminder_time
        return setting


class DeliveryRepository:
    """Bitácora diaria para no repetir el mismo aviso."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def already_sent(
        self,
        user_id: uuid.UUID,
        kind: NotificationKind,
        day: date,
        scheduled_minute: time,
    ) -> bool:
        found = self.session.scalar(
            select(NotificationDelivery.id).where(
                NotificationDelivery.user_id == user_id,
                NotificationDelivery.kind == kind,
                NotificationDelivery.local_date == day,
                NotificationDelivery.scheduled_minute == scheduled_minute,
            )
        )
        return found is not None

    def record(
        self,
        user_id: uuid.UUID,
        kind: NotificationKind,
        day: date,
        *,
        scheduled_minute: time,
        devices_sent: int,
        sent_at: datetime,
    ) -> None:
        self.session.add(
            NotificationDelivery(
                user_id=user_id,
                kind=kind,
                local_date=day,
                scheduled_minute=scheduled_minute,
                devices_sent=devices_sent,
                sent_at=sent_at,
            )
        )

    def forget_day(
        self,
        user_id: uuid.UUID,
        kinds: list[NotificationKind],
        day: date,
    ) -> None:
        """Borra el registro de envío del día para los tipos indicados.

        Se usa cuando el usuario cambia la hora de un aviso: con la
        deduplicación activa, ese aviso debe poder volver a salir a la hora
        nueva aunque ya se hubiera enviado hoy.
        """
        if not kinds:
            return
        self.session.execute(
            delete(NotificationDelivery).where(
                NotificationDelivery.user_id == user_id,
                NotificationDelivery.kind.in_(kinds),
                NotificationDelivery.local_date == day,
            )
        )


class ReminderRepository:
    """Datos académicos que alimentan las reglas de envío."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def has_study_session(self, user_id: uuid.UUID, *, start: datetime, end: datetime) -> bool:
        found = self.session.scalar(
            select(StudySession.id).where(
                StudySession.user_id == user_id,
                StudySession.deleted_at.is_(None),
                StudySession.duration_minutes > 0,
                StudySession.started_at >= start,
                StudySession.started_at < end,
            )
        )
        return found is not None

    def pending_tasks_due(self, user_id: uuid.UUID, day: date) -> int:
        value = self.session.scalar(
            select(func.count())
            .select_from(Task)
            .where(
                Task.user_id == user_id,
                Task.deleted_at.is_(None),
                Task.status == TaskStatus.PENDING,
                Task.due_date == day,
            )
        )
        return int(value or 0)

    def active_study_dates(self, user_id: uuid.UUID) -> set[date]:
        rows = self.session.execute(
            select(
                StudySession.started_at,
                StudySession.time_zone,
                StudySession.duration_minutes,
            ).where(
                StudySession.user_id == user_id,
                StudySession.deleted_at.is_(None),
            )
        ).all()
        return {
            local_date(started_at, time_zone)
            for started_at, time_zone, duration_minutes in rows
            if duration_minutes > 0
        }
