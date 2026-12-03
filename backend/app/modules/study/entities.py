"""Entidades de sesiones de estudio."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String
from sqlalchemy import Uuid as SAUuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import (
    Base,
    SoftDeleteMixin,
    TimestampMixin,
    VersionMixin,
    enum_type,
)


class StudyMode(StrEnum):
    POMODORO = "pomodoro"
    FREE = "free"


class StudySessionStatus(StrEnum):
    ACCEPTED = "accepted"


class StudySession(Base, TimestampMixin, VersionMixin, SoftDeleteMixin):
    __tablename__ = "study_sessions"
    __table_args__ = (Index("ix_study_sessions_user_updated_id", "user_id", "updated_at", "id"),)

    id: Mapped[uuid.UUID] = mapped_column(SAUuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("subjects.id", ondelete="SET NULL"), index=True
    )
    mode: Mapped[StudyMode] = mapped_column(
        enum_type(StudyMode, "study_mode", 20),
        nullable=False,
    )
    planned_minutes: Mapped[int | None] = mapped_column(Integer)
    paused_seconds: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    time_zone: Mapped[str] = mapped_column(String(64), nullable=False, default="UTC")
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[StudySessionStatus] = mapped_column(
        enum_type(StudySessionStatus, "study_session_status", 20),
        nullable=False,
        default=StudySessionStatus.ACCEPTED,
        server_default=StudySessionStatus.ACCEPTED.value,
    )
