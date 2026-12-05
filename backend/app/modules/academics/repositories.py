"""Acceso a datos de semestres y materias."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.modules.academics.entities import Semester, Subject, SubjectStatus
from app.shared.pagination import Cursor, Page, fetch_page, select_for_user
from app.shared.sync import SyncContext


class SemesterRepository:
    """Consultas y escrituras de `semesters`."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(
        self,
        user_id: uuid.UUID,
        semester_id: uuid.UUID,
        *,
        include_deleted: bool = False,
    ) -> Semester | None:
        conditions = [Semester.id == semester_id, Semester.user_id == user_id]
        if not include_deleted:
            conditions.append(Semester.deleted_at.is_(None))
        return self.session.scalar(select(Semester).where(*conditions))

    def exists(self, semester_id: uuid.UUID) -> bool:
        """Comprueba el id a nivel global para responder 409 antes de insertar."""
        return (
            self.session.scalar(select(Semester.id).where(Semester.id == semester_id)) is not None
        )

    def list(
        self,
        *,
        user_id: uuid.UUID,
        sync: SyncContext,
        cursor: Cursor | None,
        limit: int,
    ) -> Page:
        statement = select_for_user(Semester, user_id)
        if sync.incremental:
            statement = statement.where(Semester.updated_at >= sync.watermark)
        else:
            statement = statement.where(Semester.deleted_at.is_(None))
        return fetch_page(
            self.session,
            statement,
            Semester,
            user_id=user_id,
            collection="semesters",
            cursor=cursor,
            limit=limit,
            sync_token=sync.token,
            server_time=sync.server_time,
        )

    def create(
        self,
        *,
        user_id: uuid.UUID,
        semester_id: uuid.UUID,
        name: str,
        start_date: date | None,
        end_date: date | None,
    ) -> Semester:
        semester = Semester(
            id=semester_id,
            user_id=user_id,
            name=name,
            start_date=start_date,
            end_date=end_date,
        )
        self.session.add(semester)
        return semester

    def update(
        self,
        user_id: uuid.UUID,
        semester_id: uuid.UUID,
        *,
        expected_version: int | None,
        values: dict[str, Any],
    ) -> Semester | None:
        conditions = [
            Semester.id == semester_id,
            Semester.user_id == user_id,
            Semester.deleted_at.is_(None),
        ]
        if expected_version is not None:
            conditions.append(Semester.version == expected_version)

        result = self.session.execute(
            update(Semester)
            .where(*conditions)
            .values(**values, version=Semester.version + 1, updated_at=func.now())
            .execution_options(synchronize_session=False)
        )
        if not result.rowcount:
            return None

        semester = self.session.get(Semester, semester_id)
        if semester is not None:
            self.session.refresh(semester)
        return semester

    def soft_delete(self, user_id: uuid.UUID, semester_id: uuid.UUID) -> bool:
        result = self.session.execute(
            update(Semester)
            .where(
                Semester.id == semester_id,
                Semester.user_id == user_id,
                Semester.deleted_at.is_(None),
            )
            .values(
                deleted_at=func.now(),
                updated_at=func.now(),
                version=Semester.version + 1,
            )
            .execution_options(synchronize_session=False)
        )
        return bool(result.rowcount)


class SubjectRepository:
    """Consultas y escrituras de `subjects`."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(
        self,
        user_id: uuid.UUID,
        subject_id: uuid.UUID,
        *,
        include_deleted: bool = False,
    ) -> Subject | None:
        conditions = [Subject.id == subject_id, Subject.user_id == user_id]
        if not include_deleted:
            conditions.append(Subject.deleted_at.is_(None))
        return self.session.scalar(select(Subject).where(*conditions))

    def exists(self, subject_id: uuid.UUID) -> bool:
        return self.session.scalar(select(Subject.id).where(Subject.id == subject_id)) is not None

    def list(
        self,
        *,
        user_id: uuid.UUID,
        sync: SyncContext,
        cursor: Cursor | None,
        limit: int,
    ) -> Page:
        statement = select_for_user(Subject, user_id)
        if sync.incremental:
            statement = statement.where(Subject.updated_at >= sync.watermark)
        else:
            statement = statement.where(Subject.deleted_at.is_(None))
        return fetch_page(
            self.session,
            statement,
            Subject,
            user_id=user_id,
            collection="subjects",
            cursor=cursor,
            limit=limit,
            sync_token=sync.token,
            server_time=sync.server_time,
        )

    def create(
        self,
        *,
        user_id: uuid.UUID,
        subject_id: uuid.UUID,
        name: str,
        description: str | None,
        color: str,
        semester_id: uuid.UUID | None,
        status: SubjectStatus,
    ) -> Subject:
        subject = Subject(
            id=subject_id,
            user_id=user_id,
            name=name,
            description=description,
            color=color,
            semester_id=semester_id,
            status=status,
        )
        self.session.add(subject)
        return subject

    def update(
        self,
        user_id: uuid.UUID,
        subject_id: uuid.UUID,
        *,
        expected_version: int | None,
        values: dict[str, Any],
    ) -> Subject | None:
        conditions = [
            Subject.id == subject_id,
            Subject.user_id == user_id,
            Subject.deleted_at.is_(None),
        ]
        if expected_version is not None:
            conditions.append(Subject.version == expected_version)

        result = self.session.execute(
            update(Subject)
            .where(*conditions)
            .values(**values, version=Subject.version + 1, updated_at=func.now())
            .execution_options(synchronize_session=False)
        )
        if not result.rowcount:
            return None

        subject = self.session.get(Subject, subject_id)
        if subject is not None:
            self.session.refresh(subject)
        return subject

    def soft_delete(self, user_id: uuid.UUID, subject_id: uuid.UUID) -> bool:
        result = self.session.execute(
            update(Subject)
            .where(
                Subject.id == subject_id,
                Subject.user_id == user_id,
                Subject.deleted_at.is_(None),
            )
            .values(
                deleted_at=func.now(),
                updated_at=func.now(),
                version=Subject.version + 1,
            )
            .execution_options(synchronize_session=False)
        )
        return bool(result.rowcount)
