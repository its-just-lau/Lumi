"""Rutas de semestres y materias."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Path, Query, Response, status

from app.core.etag import build_etag
from app.modules.academics.schemas import (
    SemesterInput,
    SemesterOut,
    SemesterPage,
    SubjectInput,
    SubjectOut,
    SubjectPage,
)
from app.modules.academics.services import SemesterService, SubjectService
from app.modules.auth.dependencies import CurrentUser, SessionDep

router = APIRouter()

IfMatch = Annotated[str, Header(alias="If-Match")]
SemesterId = Annotated[uuid.UUID, Path(alias="semesterId")]
SubjectId = Annotated[uuid.UUID, Path(alias="subjectId")]
SyncToken = Annotated[str | None, Query(alias="syncToken")]
SyncRun = Annotated[str | None, Query(alias="syncRun")]
Cursor = Annotated[str | None, Query()]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.get(
    "/semesters",
    response_model=SemesterPage,
    summary="Listar y sincronizar semestres",
    description=(
        "Sin `syncToken` devuelve todos los semestres activos. Con `syncToken` "
        "devuelve solo los cambios desde ese punto, incluidos los eliminados."
    ),
    tags=["Semesters"],
    operation_id="listSemesters",
)
def list_semesters(
    user: CurrentUser,
    session: SessionDep,
    sync_token: SyncToken = None,
    sync_run: SyncRun = None,
    cursor: Cursor = None,
    limit: Limit = 100,
) -> SemesterPage:
    return SemesterService(session).list(
        user,
        sync_token=sync_token,
        sync_run=sync_run,
        cursor=cursor,
        limit=limit,
    )


@router.post(
    "/semesters",
    response_model=SemesterOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear semestre",
    tags=["Semesters"],
    operation_id="createSemester",
)
def create_semester(
    payload: SemesterInput,
    user: CurrentUser,
    session: SessionDep,
) -> SemesterOut:
    return SemesterService(session).create(user, payload)


@router.get(
    "/semesters/{semesterId}",
    response_model=SemesterOut,
    summary="Consultar semestre",
    tags=["Semesters"],
    operation_id="getSemester",
)
def get_semester(
    semester_id: SemesterId,
    response: Response,
    user: CurrentUser,
    session: SessionDep,
) -> SemesterOut:
    semester = SemesterService(session).get(user, semester_id)
    response.headers["ETag"] = build_etag(semester.version)
    return semester


@router.put(
    "/semesters/{semesterId}",
    response_model=SemesterOut,
    summary="Actualizar semestre",
    description="Requiere `If-Match` con el ETag de una lectura previa.",
    tags=["Semesters"],
    operation_id="updateSemester",
)
def update_semester(
    semester_id: SemesterId,
    payload: SemesterInput,
    response: Response,
    if_match: IfMatch,
    user: CurrentUser,
    session: SessionDep,
) -> SemesterOut:
    semester = SemesterService(session).update(user, semester_id, payload, if_match)
    response.headers["ETag"] = build_etag(semester.version)
    return semester


@router.delete(
    "/semesters/{semesterId}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Eliminar semestre (borrado lógico)",
    tags=["Semesters"],
    operation_id="deleteSemester",
)
def delete_semester(
    semester_id: SemesterId,
    user: CurrentUser,
    session: SessionDep,
) -> Response:
    SemesterService(session).delete(user, semester_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/subjects",
    response_model=SubjectPage,
    summary="Listar y sincronizar materias",
    description=(
        "Sin `syncToken` devuelve todas las materias activas. Con `syncToken` "
        "devuelve solo los cambios desde ese punto, incluidos los eliminados."
    ),
    tags=["Subjects"],
    operation_id="listSubjects",
)
def list_subjects(
    user: CurrentUser,
    session: SessionDep,
    sync_token: SyncToken = None,
    sync_run: SyncRun = None,
    cursor: Cursor = None,
    limit: Limit = 100,
) -> SubjectPage:
    return SubjectService(session).list(
        user,
        sync_token=sync_token,
        sync_run=sync_run,
        cursor=cursor,
        limit=limit,
    )


@router.post(
    "/subjects",
    response_model=SubjectOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear materia",
    tags=["Subjects"],
    operation_id="createSubject",
)
def create_subject(
    payload: SubjectInput,
    user: CurrentUser,
    session: SessionDep,
) -> SubjectOut:
    return SubjectService(session).create(user, payload)


@router.get(
    "/subjects/{subjectId}",
    response_model=SubjectOut,
    summary="Consultar materia",
    tags=["Subjects"],
    operation_id="getSubject",
)
def get_subject(
    subject_id: SubjectId,
    response: Response,
    user: CurrentUser,
    session: SessionDep,
) -> SubjectOut:
    subject = SubjectService(session).get(user, subject_id)
    response.headers["ETag"] = build_etag(subject.version)
    return subject


@router.put(
    "/subjects/{subjectId}",
    response_model=SubjectOut,
    summary="Actualizar materia",
    description="Requiere `If-Match` con el ETag de una lectura previa.",
    tags=["Subjects"],
    operation_id="updateSubject",
)
def update_subject(
    subject_id: SubjectId,
    payload: SubjectInput,
    response: Response,
    if_match: IfMatch,
    user: CurrentUser,
    session: SessionDep,
) -> SubjectOut:
    subject = SubjectService(session).update(user, subject_id, payload, if_match)
    response.headers["ETag"] = build_etag(subject.version)
    return subject


@router.delete(
    "/subjects/{subjectId}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Eliminar materia (borrado lógico)",
    tags=["Subjects"],
    operation_id="deleteSubject",
)
def delete_subject(
    subject_id: SubjectId,
    user: CurrentUser,
    session: SessionDep,
) -> Response:
    SubjectService(session).delete(user, subject_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
