"""Esquemas de tareas y subtareas."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Any

from pydantic import Field, StringConstraints, field_validator, model_validator

from app.core.schemas import CamelModel, CamelResponse, Instant, LocalTime, TimeZone
from app.modules.tasks.entities import TaskPriority, TaskStatus
from app.shared.rewards import RewardResultOut

# `dueTime` del contrato: `HH:mm` de 24 horas, nulo cuando `allDay` es true.
DueTime = Annotated[str, StringConstraints(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]


class SubtaskInput(CamelModel):
    """Cuerpo de una subtarea dentro de una tarea o en su ruta propia."""

    id: uuid.UUID
    title: str = Field(min_length=1, max_length=200)
    completed: bool = False

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("El título no puede estar vacío.")
        return value


class SubtaskOut(CamelResponse):
    """Esquema `Subtask` del contrato."""

    id: uuid.UUID
    title: str
    completed: bool
    version: int
    deleted_at: Instant | None = None


class TaskInput(CamelModel):
    """Cuerpo de `POST /tasks` y `PUT /tasks/{id}`."""

    id: uuid.UUID
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    subject_id: uuid.UUID | None = None
    due_date: date | None = None
    due_time: DueTime | None = None
    all_day: bool
    time_zone: TimeZone = "UTC"
    priority: TaskPriority
    subtasks: list[SubtaskInput] = Field(default_factory=list)

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("El título no puede estar vacío.")
        return value

    @model_validator(mode="after")
    def _consistent_values(self) -> TaskInput:
        if self.all_day and self.due_time is not None:
            raise ValueError("dueTime debe ser null cuando allDay es true.")
        ids = [subtask.id for subtask in self.subtasks]
        if len(ids) != len(set(ids)):
            raise ValueError("No se puede repetir el id de una subtarea en la misma tarea.")
        return self


class TaskOut(CamelResponse):
    """Esquema `Task` del contrato."""

    id: uuid.UUID
    title: str
    description: str | None = None
    subject_id: uuid.UUID | None = None
    due_date: date | None = None
    due_time: LocalTime | None = None
    all_day: bool
    time_zone: str
    priority: TaskPriority
    status: TaskStatus
    subtasks: list[SubtaskOut] = Field(default_factory=list)
    completed_at: Instant | None = None
    rewarded_at: Instant | None = None
    version: int
    created_at: Instant
    updated_at: Instant
    deleted_at: Instant | None = None

    @field_validator("subtasks", mode="before")
    @classmethod
    def _filter_deleted_subtasks(cls, value: Any, info: Any) -> Any:
        """Oculta subtareas borradas salvo en una sincronización incremental.

        El servicio pasa `context={"includeDeletedSubtasks": True}` en las listas
        incrementales para que el cliente reciba las lápidas. En el resto de
        respuestas solo viajan las subtareas vigentes.
        """
        include_deleted = bool(info.context and info.context.get("includeDeletedSubtasks"))
        items = list(value or [])
        if items and not isinstance(items[0], dict):
            items.sort(key=lambda subtask: (subtask.created_at, subtask.id))
        result = []
        for item in items:
            deleted_at = (
                item.get("deletedAt")
                if isinstance(item, dict)
                else getattr(item, "deleted_at", None)
            )
            if include_deleted or deleted_at is None:
                result.append(item)
        return result


class TaskPage(CamelResponse):
    """Esquema `TaskPage` del contrato."""

    items: list[TaskOut]
    next_cursor: str | None
    has_more: bool
    sync_token: str
    server_time: Instant


class TaskCompletionResponse(CamelResponse):
    """Esquema `TaskCompletionResponse` del contrato."""

    task: TaskOut
    reward_result: RewardResultOut | None = None


class CompleteTaskRequest(CamelModel):
    """Cuerpo de `PATCH /tasks/{id}/complete`."""

    completed_at: Instant
    time_zone: TimeZone
