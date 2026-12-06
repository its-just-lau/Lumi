"""Entidades de dispositivos, ajustes y bitácora de recordatorios."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Time,
    UniqueConstraint,
    text,
)
from sqlalchemy import Uuid as SAUuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, SoftDeleteMixin, TimestampMixin, enum_type


class DevicePlatform(StrEnum):
    """Plataformas aceptadas por el contrato (`platform: android`)."""

    ANDROID = "android"


class NotificationKind(StrEnum):
    """Tipos de aviso que envía el cron interno."""

    STUDY_REMINDER = "study_reminder"
    TASK_DUE = "task_due"
    STREAK_AT_RISK = "streak_at_risk"


class Device(Base, TimestampMixin, SoftDeleteMixin):
    """Token FCM de un dispositivo, ligado a una cuenta.

    `DELETE /notifications/devices/{deviceId}` es un borrado lógico, como el
    resto del contrato. Si el mismo dispositivo vuelve a registrarse, la fila se
    reactiva en lugar de duplicarse.
    """

    __tablename__ = "devices"
    __table_args__ = (
        UniqueConstraint("user_id", "device_id", name="uq_devices_user_device"),
        Index("ix_devices_fcm_token", "fcm_token", unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(SAUuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    device_id: Mapped[str] = mapped_column(String(128), nullable=False)
    fcm_token: Mapped[str] = mapped_column(String(4096), nullable=False)
    platform: Mapped[DevicePlatform] = mapped_column(
        enum_type(DevicePlatform, "device_platform", 20),
        nullable=False,
        default=DevicePlatform.ANDROID,
        server_default=DevicePlatform.ANDROID.value,
    )
    locale: Mapped[str] = mapped_column(
        String(8), nullable=False, default="es", server_default="es"
    )
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class NotificationSetting(Base, TimestampMixin):
    """Interruptores y horas de los recordatorios de una cuenta."""

    __tablename__ = "notification_settings"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    study_reminder: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    task_due: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    streak_at_risk: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    reminder_time: Mapped[time] = mapped_column(
        Time, nullable=False, default=time(20, 0), server_default=text("'20:00:00'")
    )
    streak_reminder_time: Mapped[time] = mapped_column(
        Time, nullable=False, default=time(18, 0), server_default=text("'18:00:00'")
    )
    task_reminder_time: Mapped[time] = mapped_column(
        Time, nullable=False, default=time(8, 0), server_default=text("'08:00:00'")
    )


class NotificationDelivery(Base):
    """Registro de avisos ya enviados para no repetirlos el mismo día local.

    El cron puede ejecutarse frecuentemente; esta tabla garantiza como máximo
    un aviso para cada usuario, tipo, fecha y minuto configurado.
    """

    __tablename__ = "notification_deliveries"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "kind",
            "local_date",
            "scheduled_minute",
            name="uq_notification_deliveries_user_kind_date",
        ),
        Index("ix_notification_deliveries_kind_date", "kind", "local_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(SAUuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[NotificationKind] = mapped_column(
        enum_type(NotificationKind, "notification_kind", 20), nullable=False
    )
    local_date: Mapped[date] = mapped_column(Date, nullable=False)
    scheduled_minute: Mapped[time] = mapped_column(
        Time, nullable=False, default=time(0, 0), server_default=text("'00:00:00'")
    )
    devices_sent: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
