"""Reglas de negocio de tareas, subtareas y sus cambios de estado."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, time
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.etag import parse_if_match
from app.modules.academics.repositories import SubjectRepository
from app.modules.auth.entities import User
from app.modules.gamification.services import RewardService
from app.modules.tasks.entities import Task, TaskStatus
from app.modules.tasks.repositories import SubtaskRepository, TaskRepository
from app.modules.tasks.schemas import (
    CompleteTaskRequest,
    SubtaskInput,
    SubtaskOut,
    TaskCompletionResponse,
    TaskInput,
    TaskOut,
    TaskPage,
)
from app.shared.idempotency import IdempotencyService
from app.shared.pagination import decode_cursor
from app.shared.sync import resolve_sync


def _not_found() -> ApiError:
    return ApiError(404, "NOT_FOUND")


def _deleted(resource_id: uuid.UUID) -> ApiError:
    return ApiError(410, "RESOURCE_DELETED", details={"resourceId": str(resource_id)})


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
        details={"reason": "ID_ALREADY_EXISTS", "id": str(resource_id)},
    )


def _conflict(out_model: TaskOut | SubtaskOut) -> ApiError:
    return ApiError(
        409,
        "VERSION_CONFLICT",
        details={"resource": out_model.model_dump(mode="json", by_alias=True)},
    )


def _task_out(task: Task, *, include_deleted_subtasks: bool = False) -> TaskOut:
    """Convierte la entidad en el esquema de respuesta del contrato."""
    return TaskOut.model_validate(
        task,
        context={"includeDeletedSubtasks": include_deleted_subtasks},
    )


def _parse_due_time(value: str | None) -> time | None:
    if value is None:
        return None
    return time.fromisoformat(value)


class TaskService:
    """CRUD de tareas, reemplazo de subtareas y transiciones de estado."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.tasks = TaskRepository(session)
        self.subtasks = SubtaskRepository(session)
        self.subjects = SubjectRepository(session)
        self.idempotency = IdempotencyService(session)

    def _validate_subject(self, user_id: uuid.UUID, subject_id: uuid.UUID | None) -> None:
        if subject_id is not None and self.subjects.get(user_id, subject_id) is None:
            raise _invalid(
                "subjectId",
                "La materia no existe, fue eliminada o no pertenece al usuario.",
            )

    def _reload_task(self, user_id: uuid.UUID, task_id: uuid.UUID) -> Task:
        self.session.expire_all()
        task = self.tasks.get(user_id, task_id)
        if task is None:
            raise _not_found()
        return task

    def list(
        self,
        user: User,
        *,
        sync_token: str | None,
        sync_run: str | None,
        cursor: str | None,
        limit: int,
        status: TaskStatus | None,
        subject_id: uuid.UUID | None,
    ) -> TaskPage:
        sync = resolve_sync(
            self.session,
            user.id,
            sync_token=sync_token,
            sync_run=sync_run,
        )
        decoded = decode_cursor(cursor, user_id=user.id, collection="tasks") if cursor else None
        page = self.tasks.list(
            user_id=user.id,
            sync=sync,
            cursor=decoded,
            limit=limit,
            status=status,
            subject_id=subject_id,
        )
        items = [_task_out(task, include_deleted_subtasks=sync.incremental) for task in page.items]
        return TaskPage(
            items=items,
            next_cursor=page.next_cursor,
            has_more=page.has_more,
            sync_token=page.sync_token,
            server_time=page.server_time,
        )

    def create(self, user: User, payload: TaskInput) -> TaskOut:
        if self.tasks.exists(payload.id):
            raise _duplicate(payload.id)
        self._validate_subject(user.id, payload.subject_id)
        for subtask in payload.subtasks:
            if self.subtasks.exists(subtask.id):
                raise _duplicate(subtask.id)

        task = self.tasks.create(
            user_id=user.id,
            task_id=payload.id,
            title=payload.title,
            description=payload.description,
            subject_id=payload.subject_id,
            due_date=payload.due_date,
            due_time=_parse_due_time(payload.due_time),
            all_day=payload.all_day,
            time_zone=payload.time_zone,
            priority=payload.priority,
        )
        for subtask in payload.subtasks:
            self.subtasks.create(
                task_id=task.id,
                subtask_id=subtask.id,
                title=subtask.title,
                completed=subtask.completed,
            )
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise _duplicate(payload.id) from exc
        return _task_out(self._reload_task(user.id, payload.id))

    def get(self, user: User, task_id: uuid.UUID) -> TaskOut:
        task = self.tasks.get(user.id, task_id)
        if task is None:
            raise _not_found()
        return _task_out(task)

    def update(
        self,
        user: User,
        task_id: uuid.UUID,
        payload: TaskInput,
        if_match: str,
    ) -> TaskOut:
        if payload.id != task_id:
            raise _invalid("id", "El id del cuerpo debe coincidir con el de la ruta.")

        task = self.tasks.get_for_update(user.id, task_id)
        if task is None:
            raise _not_found()

        expected_version = parse_if_match(if_match)
        if expected_version is not None and task.version != expected_version:
            raise _conflict(_task_out(task))

        self._validate_subject(user.id, payload.subject_id)
        task.title = payload.title
        task.description = payload.description
        task.subject_id = payload.subject_id
        task.due_date = payload.due_date
        task.due_time = _parse_due_time(payload.due_time)
        task.all_day = payload.all_day
        task.time_zone = payload.time_zone
        task.priority = payload.priority
        task.version += 1
        self._replace_subtasks(task, payload.subtasks)

        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise _duplicate(payload.id) from exc
        return _task_out(self._reload_task(user.id, task_id))

    def _replace_subtasks(self, task: Task, incoming: list[SubtaskInput]) -> None:
        """La lista enviada reemplaza la guardada; las ausentes se eliminan."""
        existing = {
            subtask.id: subtask
            for subtask in self.subtasks.list_for_task(task.id, include_deleted=True)
        }
        sent_ids: set[uuid.UUID] = set()

        for item in incoming:
            current = existing.get(item.id)
            if current is not None:
                if (
                    current.title != item.title
                    or current.completed != item.completed
                    or current.deleted_at is not None
                ):
                    current.title = item.title
                    current.completed = item.completed
                    current.deleted_at = None
                    current.version += 1
                sent_ids.add(item.id)
                continue

            if self.subtasks.exists(item.id):
                raise _duplicate(item.id)
            self.subtasks.create(
                task_id=task.id,
                subtask_id=item.id,
                title=item.title,
                completed=item.completed,
            )
            sent_ids.add(item.id)

        now = datetime.now(UTC)
        for current in existing.values():
            if current.id not in sent_ids and current.deleted_at is None:
                current.deleted_at = now
                current.version += 1

    def delete(self, user: User, task_id: uuid.UUID) -> None:
        task = self.tasks.get(user.id, task_id, include_deleted=True)
        if task is None:
            raise _not_found()
        if task.deleted_at is not None:
            return
        self.tasks.soft_delete(user.id, task_id)
        self.session.commit()

    def complete(
        self,
        user: User,
        task_id: uuid.UUID,
        payload: CompleteTaskRequest,
        idempotency_key: uuid.UUID,
    ) -> TaskCompletionResponse:
        body = payload.model_dump(mode="json", by_alias=True)
        stored = self.idempotency.run(
            user_id=user.id,
            key=idempotency_key,
            scope=f"tasks.complete:{task_id}",
            payload=body,
            status_code=200,
            action=lambda: self._complete_action(user, task_id, payload),
        )
        return TaskCompletionResponse.model_validate(stored.body)

    def _complete_action(
        self,
        user: User,
        task_id: uuid.UUID,
        payload: CompleteTaskRequest,
    ) -> dict[str, Any]:
        task = self.tasks.get_for_update(user.id, task_id)
        if task is None:
            deleted = self.tasks.get(user.id, task_id, include_deleted=True)
            if deleted is not None:
                raise _deleted(task_id)
            raise _not_found()

        if task.status != TaskStatus.COMPLETED:
            task.status = TaskStatus.COMPLETED
            task.completed_at = payload.completed_at
            task.version += 1
            self.session.flush()

        reward = RewardService(self.session).award_task(user, task)
        return {
            "task": _task_out(task).model_dump(mode="json", by_alias=True),
            "rewardResult": reward.model_dump(mode="json", by_alias=True),
        }

    def reopen(
        self,
        user: User,
        task_id: uuid.UUID,
        idempotency_key: uuid.UUID,
    ) -> TaskCompletionResponse:
        stored = self.idempotency.run(
            user_id=user.id,
            key=idempotency_key,
            scope=f"tasks.reopen:{task_id}",
            payload={},
            status_code=200,
            action=lambda: self._reopen_action(user, task_id),
        )
        return TaskCompletionResponse.model_validate(stored.body)

    def _reopen_action(self, user: User, task_id: uuid.UUID) -> dict[str, Any]:
        task = self.tasks.get_for_update(user.id, task_id)
        if task is None:
            deleted = self.tasks.get(user.id, task_id, include_deleted=True)
            if deleted is not None:
                raise _deleted(task_id)
            raise _not_found()

        if task.status != TaskStatus.PENDING:
            task.status = TaskStatus.PENDING
            task.completed_at = None
            task.version += 1
            self.session.flush()

        return {
            "task": _task_out(task).model_dump(mode="json", by_alias=True),
            "rewardResult": None,
        }

    # ----- Subtareas -----

    def _active_task(self, user: User, task_id: uuid.UUID) -> Task:
        task = self.tasks.get(user.id, task_id)
        if task is not None:
            return task
        deleted = self.tasks.get(user.id, task_id, include_deleted=True)
        if deleted is not None:
            raise _deleted(task_id)
        raise _not_found()

    def create_subtask(self, user: User, task_id: uuid.UUID, payload: SubtaskInput) -> SubtaskOut:
        self._active_task(user, task_id)
        if self.subtasks.exists(payload.id):
            raise _duplicate(payload.id)
        subtask = self.subtasks.create(
            task_id=task_id,
            subtask_id=payload.id,
            title=payload.title,
            completed=payload.completed,
        )
        try:
            self.session.flush()
        except IntegrityError as exc:
            self.session.rollback()
            raise _duplicate(payload.id) from exc
        self.session.commit()
        return SubtaskOut.model_validate(subtask)

    def update_subtask(
        self,
        user: User,
        task_id: uuid.UUID,
        subtask_id: uuid.UUID,
        payload: SubtaskInput,
        if_match: str,
    ) -> SubtaskOut:
        if payload.id != subtask_id:
            raise _invalid("id", "El id del cuerpo debe coincidir con el de la ruta.")
        self._active_task(user, task_id)

        subtask = self.subtasks.get_for_update(user.id, task_id, subtask_id)
        if subtask is None:
            raise _not_found()

        expected_version = parse_if_match(if_match)
        if expected_version is not None and subtask.version != expected_version:
            raise _conflict(SubtaskOut.model_validate(subtask))

        subtask.title = payload.title
        subtask.completed = payload.completed
        subtask.version += 1
        self.session.flush()
        self.session.commit()
        return SubtaskOut.model_validate(subtask)

    def delete_subtask(self, user: User, task_id: uuid.UUID, subtask_id: uuid.UUID) -> None:
        self._active_task(user, task_id)
        subtask = self.subtasks.get(
            user.id,
            task_id,
            subtask_id,
            include_deleted=True,
        )
        if subtask is None:
            raise _not_found()
        if subtask.deleted_at is not None:
            return
        subtask.deleted_at = datetime.now(UTC)
        subtask.version += 1
        self.session.commit()
