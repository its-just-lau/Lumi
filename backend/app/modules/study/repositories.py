"""Acceso a datos de sesiones de estudio."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.study.entities import StudyMode, StudySession, StudySessionStatus
from app.shared.pagination import Cursor, Page, fetch_page, select_for_user
from app.shared.sync import SyncContext


class StudySessionRepository:
    """Consultas y escrituras de `study_sessions`."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(
        self,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        *,
        include_deleted: bool = False,
    ) -> StudySession | None:
        conditions = [StudySession.id == session_id, StudySession.user_id == user_id]
        if not include_deleted:
            conditions.append(StudySession.deleted_at.is_(None))
        return self.session.scalar(select(StudySession).where(*conditions))

    def exists(self, session_id: uuid.UUID) -> bool:
        return (
            self.session.scalar(select(StudySession.id).where(StudySession.id == session_id))
            is not None
        )

    def list(
        self,
        *,
        user_id: uuid.UUID,
        sync: SyncContext,
        cursor: Cursor | None,
        limit: int,
    ) -> Page:
        statement = select_for_user(StudySession, user_id)
        if sync.incremental:
            statement = statement.where(StudySession.updated_at >= sync.watermark)
        else:
            statement = statement.where(StudySession.deleted_at.is_(None))
        return fetch_page(
            self.session,
            statement,
            StudySession,
            user_id=user_id,
            collection="study-sessions",
            cursor=cursor,
            limit=limit,
            sync_token=sync.token,
            server_time=sync.server_time,
        )

    def list_all_active(self, user_id: uuid.UUID) -> list[StudySession]:
        """Todas las sesiones vigentes; las estadísticas se agregan en memoria."""
        return list(
            self.session.scalars(
                select(StudySession).where(
                    StudySession.user_id == user_id,
                    StudySession.deleted_at.is_(None),
                )
            )
        )

    def create(
        self,
        *,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        subject_id: uuid.UUID | None,
        mode: StudyMode,
        planned_minutes: int | None,
        paused_seconds: int,
        started_at: datetime,
        ended_at: datetime,
        time_zone: str,
        duration_minutes: int,
    ) -> StudySession:
        session = StudySession(
            id=session_id,
            user_id=user_id,
            subject_id=subject_id,
            mode=mode,
            planned_minutes=planned_minutes,
            paused_seconds=paused_seconds,
            started_at=started_at,
            ended_at=ended_at,
            time_zone=time_zone,
            duration_minutes=duration_minutes,
            status=StudySessionStatus.ACCEPTED,
        )
        self.session.add(session)
        return session
