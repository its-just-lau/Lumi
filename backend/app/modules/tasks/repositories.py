"""Acceso a datos de tareas y subtareas."""

from __future__ import annotations

import uuid
from datetime import date, time
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.modules.tasks.entities import Subtask, Task, TaskPriority, TaskStatus
from app.shared.pagination import Cursor, Page, fetch_page
from app.shared.sync import SyncContext


class TaskRepository:
    """Consultas y escrituras de `tasks`."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def _base_statement(self, user_id: uuid.UUID, *, include_deleted: bool) -> Any:
        statement = select(Task).where(Task.user_id == user_id).options(selectinload(Task.subtasks))
        if not include_deleted:
            statement = statement.where(Task.deleted_at.is_(None))
        return statement

    def get(
        self,
        user_id: uuid.UUID,
        task_id: uuid.UUID,
        *,
        include_deleted: bool = False,
    ) -> Task | None:
        return self.session.scalar(
            self._base_statement(user_id, include_deleted=include_deleted).where(Task.id == task_id)
        )

    def get_for_update(self, user_id: uuid.UUID, task_id: uuid.UUID) -> Task | None:
        """Bloquea la fila para que dos cambios simultáneos no se pisen."""
        return self.session.scalar(
            self._base_statement(user_id, include_deleted=False)
            .where(Task.id == task_id)
            .with_for_update()
        )

    def exists(self, task_id: uuid.UUID) -> bool:
        return self.session.scalar(select(Task.id).where(Task.id == task_id)) is not None

    def list(
        self,
        *,
        user_id: uuid.UUID,
        sync: SyncContext,
        cursor: Cursor | None,
        limit: int,
        status: TaskStatus | None,
        subject_id: uuid.UUID | None,
    ) -> Page:
        statement = self._base_statement(user_id, include_deleted=sync.incremental)
        if sync.incremental:
            statement = statement.where(Task.updated_at >= sync.watermark)
        else:
            statement = statement.where(Task.deleted_at.is_(None))
        if status is not None:
            statement = statement.where(Task.status == status)
        if subject_id is not None:
            statement = statement.where(Task.subject_id == subject_id)

        return fetch_page(
            self.session,
            statement,
            Task,
            user_id=user_id,
            collection="tasks",
            cursor=cursor,
            limit=limit,
            sync_token=sync.token,
            server_time=sync.server_time,
        )

    def create(
        self,
        *,
        user_id: uuid.UUID,
        task_id: uuid.UUID,
        title: str,
        description: str | None,
        subject_id: uuid.UUID | None,
        due_date: date | None,
        due_time: time | None,
        all_day: bool,
        time_zone: str,
        priority: TaskPriority,
    ) -> Task:
        task = Task(
            id=task_id,
            user_id=user_id,
            title=title,
            description=description,
            subject_id=subject_id,
            due_date=due_date,
            due_time=due_time,
            all_day=all_day,
            time_zone=time_zone,
            priority=priority,
        )
        self.session.add(task)
        return task

    def soft_delete(self, user_id: uuid.UUID, task_id: uuid.UUID) -> bool:
        """Marca la tarea y sus subtareas vigentes como eliminadas."""
        result = self.session.execute(
            update(Task)
            .where(Task.id == task_id, Task.user_id == user_id, Task.deleted_at.is_(None))
            .values(
                deleted_at=func.now(),
                updated_at=func.now(),
                version=Task.version + 1,
            )
            .execution_options(synchronize_session=False)
        )
        if not result.rowcount:
            return False

        self.session.execute(
            update(Subtask)
            .where(Subtask.task_id == task_id, Subtask.deleted_at.is_(None))
            .values(
                deleted_at=func.now(),
                updated_at=func.now(),
                version=Subtask.version + 1,
            )
            .execution_options(synchronize_session=False)
        )
        return True


class SubtaskRepository:
    """Consultas y escrituras de `subtasks`."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def list_for_task(self, task_id: uuid.UUID, *, include_deleted: bool = False) -> list[Subtask]:
        statement = select(Subtask).where(Subtask.task_id == task_id)
        if not include_deleted:
            statement = statement.where(Subtask.deleted_at.is_(None))
        return list(self.session.scalars(statement.order_by(Subtask.created_at, Subtask.id)))

    def get(
        self,
        user_id: uuid.UUID,
        task_id: uuid.UUID,
        subtask_id: uuid.UUID,
        *,
        include_deleted: bool = False,
    ) -> Subtask | None:
        statement = (
            select(Subtask)
            .join(Task, Subtask.task_id == Task.id)
            .where(
                Subtask.id == subtask_id,
                Subtask.task_id == task_id,
                Task.user_id == user_id,
                Task.deleted_at.is_(None),
            )
        )
        if not include_deleted:
            statement = statement.where(Subtask.deleted_at.is_(None))
        return self.session.scalar(statement)

    def get_for_update(
        self,
        user_id: uuid.UUID,
        task_id: uuid.UUID,
        subtask_id: uuid.UUID,
    ) -> Subtask | None:
        return self.session.scalar(
            select(Subtask)
            .join(Task, Subtask.task_id == Task.id)
            .where(
                Subtask.id == subtask_id,
                Subtask.task_id == task_id,
                Task.user_id == user_id,
                Task.deleted_at.is_(None),
                Subtask.deleted_at.is_(None),
            )
            .with_for_update()
        )

    def exists(self, subtask_id: uuid.UUID) -> bool:
        """Comprueba el id a nivel global para evitar colisiones entre tareas."""
        return self.session.scalar(select(Subtask.id).where(Subtask.id == subtask_id)) is not None

    def create(
        self,
        *,
        task_id: uuid.UUID,
        subtask_id: uuid.UUID,
        title: str,
        completed: bool,
    ) -> Subtask:
        subtask = Subtask(
            id=subtask_id,
            task_id=task_id,
            title=title,
            completed=completed,
        )
        self.session.add(subtask)
        return subtask
