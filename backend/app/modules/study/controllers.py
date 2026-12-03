"""Rutas de sesiones de estudio."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Path, Query, status

from app.modules.auth.dependencies import CurrentUser, SessionDep
from app.modules.study.schemas import (
    StudySessionInput,
    StudySessionOut,
    StudySessionPage,
    StudySessionResponse,
    StudyStatistics,
)
from app.modules.study.services import StudySessionService

router = APIRouter(prefix="/study-sessions", tags=["Study sessions"])

SessionId = Annotated[uuid.UUID, Path(alias="sessionId")]
IdempotencyKey = Annotated[uuid.UUID, Header(alias="Idempotency-Key")]
SyncToken = Annotated[str | None, Query(alias="syncToken")]
SyncRun = Annotated[str | None, Query(alias="syncRun")]
Cursor = Annotated[str | None, Query()]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.get(
    "",
    response_model=StudySessionPage,
    summary="Listar sesiones de estudio",
    description=(
        "Sin `syncToken` devuelve las sesiones vigentes. Con `syncToken` devuelve "
        "solo los cambios desde ese punto, incluidos los borrados."
    ),
    operation_id="listStudySessions",
)
def list_study_sessions(
    user: CurrentUser,
    session: SessionDep,
    sync_token: SyncToken = None,
    sync_run: SyncRun = None,
    cursor: Cursor = None,
    limit: Limit = 100,
) -> StudySessionPage:
    return StudySessionService(session).list(
        user,
        sync_token=sync_token,
        sync_run=sync_run,
        cursor=cursor,
        limit=limit,
    )


@router.post(
    "",
    response_model=StudySessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar sesión",
    description=(
        "Requiere `Idempotency-Key`. La duración se calcula como los minutos netos "
        "entre `startedAt` y `endedAt`, descontando `pausedSeconds`."
    ),
    operation_id="createStudySession",
)
def create_study_session(
    payload: StudySessionInput,
    idempotency_key: IdempotencyKey,
    user: CurrentUser,
    session: SessionDep,
) -> StudySessionResponse:
    return StudySessionService(session).create(user, payload, idempotency_key)


@router.get(
    "/statistics",
    response_model=StudyStatistics,
    summary="Consultar estadísticas de estudio",
    description="Totales de las sesiones vigentes, agrupados por modo, materia y día local.",
    operation_id="getStudyStatistics",
)
def get_study_statistics(user: CurrentUser, session: SessionDep) -> StudyStatistics:
    return StudySessionService(session).statistics(user)


@router.get(
    "/{sessionId}",
    response_model=StudySessionOut,
    summary="Consultar sesión",
    operation_id="getStudySession",
)
def get_study_session(
    session_id: SessionId,
    user: CurrentUser,
    session: SessionDep,
) -> StudySessionOut:
    return StudySessionService(session).get(user, session_id)
