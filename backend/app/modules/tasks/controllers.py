"""Rutas de tareas y subtareas."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Path, Query, Response, status

from app.core.etag import build_etag
from app.modules.auth.dependencies import CurrentUser, SessionDep
from app.modules.tasks.entities import TaskStatus
from app.modules.tasks.schemas import (
    CompleteTaskRequest,
    SubtaskInput,
    SubtaskOut,
    TaskCompletionResponse,
    TaskInput,
    TaskOut,
    TaskPage,
)
from app.modules.tasks.services import TaskService

router = APIRouter(prefix="/tasks", tags=["Tasks"])

TaskId = Annotated[uuid.UUID, Path(alias="taskId")]
SubtaskId = Annotated[uuid.UUID, Path(alias="subtaskId")]
IfMatch = Annotated[str, Header(alias="If-Match")]
IdempotencyKey = Annotated[uuid.UUID, Header(alias="Idempotency-Key")]
SyncToken = Annotated[str | None, Query(alias="syncToken")]
SyncRun = Annotated[str | None, Query(alias="syncRun")]
Cursor = Annotated[str | None, Query()]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.get(
    "",
    response_model=TaskPage,
    summary="Listar y sincronizar tareas",
    description=(
        "Solo filtra por `status` y `subjectId`; las fechas se filtran en el cliente. "
        "Con `syncToken` devuelve los cambios desde ese punto, incluidos los borrados."
    ),
    operation_id="listTasks",
)
def list_tasks(
    user: CurrentUser,
    session: SessionDep,
    sync_token: SyncToken = None,
    sync_run: SyncRun = None,
    cursor: Cursor = None,
    limit: Limit = 100,
    task_status: Annotated[TaskStatus | None, Query(alias="status")] = None,
    subject_id: Annotated[uuid.UUID | None, Query(alias="subjectId")] = None,
) -> TaskPage:
    return TaskService(session).list(
        user,
        sync_token=sync_token,
        sync_run=sync_run,
        cursor=cursor,
        limit=limit,
        status=task_status,
        subject_id=subject_id,
    )


@router.post(
    "",
    response_model=TaskOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear tarea",
    operation_id="createTask",
)
def create_task(
    payload: TaskInput,
    user: CurrentUser,
    session: SessionDep,
) -> TaskOut:
    return TaskService(session).create(user, payload)


@router.get(
    "/{taskId}",
    response_model=TaskOut,
    summary="Consultar tarea",
    operation_id="getTask",
)
def get_task(
    task_id: TaskId,
    response: Response,
    user: CurrentUser,
    session: SessionDep,
) -> TaskOut:
    task = TaskService(session).get(user, task_id)
    response.headers["ETag"] = build_etag(task.version)
    return task


@router.put(
    "/{taskId}",
    response_model=TaskOut,
    summary="Actualizar tarea",
    description=(
        "Requiere `If-Match`. La lista `subtasks` enviada reemplaza la guardada: "
        "las subtareas ausentes se eliminan."
    ),
    operation_id="updateTask",
)
def update_task(
    task_id: TaskId,
    payload: TaskInput,
    response: Response,
    if_match: IfMatch,
    user: CurrentUser,
    session: SessionDep,
) -> TaskOut:
    task = TaskService(session).update(user, task_id, payload, if_match)
    response.headers["ETag"] = build_etag(task.version)
    return task


@router.delete(
    "/{taskId}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Eliminar tarea (borrado lógico)",
    operation_id="deleteTask",
)
def delete_task(
    task_id: TaskId,
    user: CurrentUser,
    session: SessionDep,
) -> Response:
    TaskService(session).delete(user, task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch(
    "/{taskId}/complete",
    response_model=TaskCompletionResponse,
    summary="Completar tarea",
    description=(
        "Requiere `Idempotency-Key`. En la Fase 4 solo cambia el estado; el premio "
        "se calcula en la Fase 5 y por eso `rewardResult` viaja nulo."
    ),
    operation_id="completeTask",
)
def complete_task(
    task_id: TaskId,
    payload: CompleteTaskRequest,
    idempotency_key: IdempotencyKey,
    user: CurrentUser,
    session: SessionDep,
) -> TaskCompletionResponse:
    return TaskService(session).complete(user, task_id, payload, idempotency_key)


@router.patch(
    "/{taskId}/reopen",
    response_model=TaskCompletionResponse,
    summary="Reabrir tarea",
    description="Requiere `Idempotency-Key`. No revierte recompensas previas.",
    operation_id="reopenTask",
)
def reopen_task(
    task_id: TaskId,
    idempotency_key: IdempotencyKey,
    user: CurrentUser,
    session: SessionDep,
) -> TaskCompletionResponse:
    return TaskService(session).reopen(user, task_id, idempotency_key)


@router.post(
    "/{taskId}/subtasks",
    response_model=SubtaskOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear subtarea",
    operation_id="createSubtask",
)
def create_subtask(
    task_id: TaskId,
    payload: SubtaskInput,
    user: CurrentUser,
    session: SessionDep,
) -> SubtaskOut:
    return TaskService(session).create_subtask(user, task_id, payload)


@router.put(
    "/{taskId}/subtasks/{subtaskId}",
    response_model=SubtaskOut,
    summary="Actualizar subtarea",
    description="Requiere `If-Match` con el ETag de una lectura previa.",
    operation_id="updateSubtask",
)
def update_subtask(
    task_id: TaskId,
    subtask_id: SubtaskId,
    payload: SubtaskInput,
    if_match: IfMatch,
    user: CurrentUser,
    session: SessionDep,
) -> SubtaskOut:
    return TaskService(session).update_subtask(
        user,
        task_id,
        subtask_id,
        payload,
        if_match,
    )


@router.delete(
    "/{taskId}/subtasks/{subtaskId}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Eliminar subtarea (borrado lógico)",
    operation_id="deleteSubtask",
)
def delete_subtask(
    task_id: TaskId,
    subtask_id: SubtaskId,
    user: CurrentUser,
    session: SessionDep,
) -> Response:
    TaskService(session).delete_subtask(user, task_id, subtask_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
