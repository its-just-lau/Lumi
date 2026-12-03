"""Reglas de negocio de semestres y materias."""

from __future__ import annotations

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.etag import parse_if_match
from app.modules.academics.repositories import SemesterRepository, SubjectRepository
from app.modules.academics.schemas import (
    SemesterInput,
    SemesterOut,
    SemesterPage,
    SubjectInput,
    SubjectOut,
    SubjectPage,
)
from app.modules.auth.entities import User
from app.shared.pagination import decode_cursor
from app.shared.sync import resolve_sync


def _not_found() -> ApiError:
    return ApiError(404, "NOT_FOUND")


def _invalid(field: str, message: str) -> ApiError:
    return ApiError(
        422,
        "VALIDATION_ERROR",
        details={"errors": [{"field": field, "message": message}]},
    )


def _duplicate(resource_id: uuid.UUID) -> ApiError:
    return ApiError(
        409,
        "CONFLICT",
        details={
            "reason": "ID_ALREADY_EXISTS",
            "id": str(resource_id),
        },
    )


def _version_conflict(out_model: type[SemesterOut] | type[SubjectOut], current: object) -> ApiError:
    return ApiError(
        409,
        "VERSION_CONFLICT",
        details={
            "resource": out_model.model_validate(current).model_dump(mode="json", by_alias=True)
        },
    )


class SemesterService:
    """CRUD de semestres con borrado lógico y control de versión."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = SemesterRepository(session)

    def list(
        self,
        user: User,
        *,
        sync_token: str | None,
        sync_run: str | None,
        cursor: str | None,
        limit: int,
    ) -> SemesterPage:
        sync = resolve_sync(
            self.session,
            user.id,
            sync_token=sync_token,
            sync_run=sync_run,
        )
        decoded = decode_cursor(cursor, user_id=user.id, collection="semesters") if cursor else None
        page = self.repository.list(
            user_id=user.id,
            sync=sync,
            cursor=decoded,
            limit=limit,
        )
        return SemesterPage(
            items=page.items,
            next_cursor=page.next_cursor,
            has_more=page.has_more,
            sync_token=page.sync_token,
            server_time=page.server_time,
        )

    def create(self, user: User, payload: SemesterInput) -> SemesterOut:
        if self.repository.exists(payload.id):
            raise _duplicate(payload.id)
        semester = self.repository.create(
            user_id=user.id,
            semester_id=payload.id,
            name=payload.name,
            start_date=payload.start_date,
            end_date=payload.end_date,
        )
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise _duplicate(payload.id) from exc
        return SemesterOut.model_validate(semester)

    def get(self, user: User, semester_id: uuid.UUID) -> SemesterOut:
        semester = self.repository.get(user.id, semester_id)
        if semester is None:
            raise _not_found()
        return SemesterOut.model_validate(semester)

    def update(
        self,
        user: User,
        semester_id: uuid.UUID,
        payload: SemesterInput,
        if_match: str,
    ) -> SemesterOut:
        if payload.id != semester_id:
            raise _invalid("id", "El id del cuerpo debe coincidir con el de la ruta.")
        if self.repository.get(user.id, semester_id) is None:
            raise _not_found()

        updated = self.repository.update(
            user.id,
            semester_id,
            expected_version=parse_if_match(if_match),
            values={
                "name": payload.name,
                "start_date": payload.start_date,
                "end_date": payload.end_date,
            },
        )
        if updated is None:
            latest = self.repository.get(user.id, semester_id)
            if latest is None:
                raise _not_found()
            raise _version_conflict(SemesterOut, latest)

        self.session.commit()
        return SemesterOut.model_validate(updated)

    def delete(self, user: User, semester_id: uuid.UUID) -> None:
        current = self.repository.get(user.id, semester_id, include_deleted=True)
        if current is None:
            raise _not_found()
        if current.deleted_at is not None:
            return
        self.repository.soft_delete(user.id, semester_id)
        self.session.commit()


class SubjectService:
    """CRUD de materias; el semestre es opcional y debe pertenecer al usuario."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = SubjectRepository(session)
        self.semesters = SemesterRepository(session)

    def _validate_semester(self, user_id: uuid.UUID, semester_id: uuid.UUID | None) -> None:
        if semester_id is not None and self.semesters.get(user_id, semester_id) is None:
            raise _invalid(
                "semesterId",
                "El semestre no existe, fue eliminado o no pertenece al usuario.",
            )

    def list(
        self,
        user: User,
        *,
        sync_token: str | None,
        sync_run: str | None,
        cursor: str | None,
        limit: int,
    ) -> SubjectPage:
        sync = resolve_sync(
            self.session,
            user.id,
            sync_token=sync_token,
            sync_run=sync_run,
        )
        decoded = decode_cursor(cursor, user_id=user.id, collection="subjects") if cursor else None
        page = self.repository.list(
            user_id=user.id,
            sync=sync,
            cursor=decoded,
            limit=limit,
        )
        return SubjectPage(
            items=page.items,
            next_cursor=page.next_cursor,
            has_more=page.has_more,
            sync_token=page.sync_token,
            server_time=page.server_time,
        )

    def create(self, user: User, payload: SubjectInput) -> SubjectOut:
        if self.repository.exists(payload.id):
            raise _duplicate(payload.id)
        self._validate_semester(user.id, payload.semester_id)
        subject = self.repository.create(
            user_id=user.id,
            subject_id=payload.id,
            name=payload.name,
            description=payload.description,
            color=payload.color,
            semester_id=payload.semester_id,
            status=payload.status,
        )
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise _duplicate(payload.id) from exc
        return SubjectOut.model_validate(subject)

    def get(self, user: User, subject_id: uuid.UUID) -> SubjectOut:
        subject = self.repository.get(user.id, subject_id)
        if subject is None:
            raise _not_found()
        return SubjectOut.model_validate(subject)

    def update(
        self,
        user: User,
        subject_id: uuid.UUID,
        payload: SubjectInput,
        if_match: str,
    ) -> SubjectOut:
        if payload.id != subject_id:
            raise _invalid("id", "El id del cuerpo debe coincidir con el de la ruta.")
        if self.repository.get(user.id, subject_id) is None:
            raise _not_found()
        self._validate_semester(user.id, payload.semester_id)

        updated = self.repository.update(
            user.id,
            subject_id,
            expected_version=parse_if_match(if_match),
            values={
                "name": payload.name,
                "description": payload.description,
                "color": payload.color,
                "semester_id": payload.semester_id,
                "status": payload.status,
            },
        )
        if updated is None:
            latest = self.repository.get(user.id, subject_id)
            if latest is None:
                raise _not_found()
            raise _version_conflict(SubjectOut, latest)

        self.session.commit()
        return SubjectOut.model_validate(updated)

    def delete(self, user: User, subject_id: uuid.UUID) -> None:
        current = self.repository.get(user.id, subject_id, include_deleted=True)
        if current is None:
            raise _not_found()
        if current.deleted_at is not None:
            return
        self.repository.soft_delete(user.id, subject_id)
        self.session.commit()
