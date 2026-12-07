"""Acceso a datos del perfil y las preferencias."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.modules.auth.entities import User
from app.modules.users.entities import UserPreference


class ProfileRepository:
    """Actualizaciones del perfil con control de versión."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def update(
        self,
        user_id: uuid.UUID,
        *,
        expected_version: int | None,
        name: str | None,
        time_zone: str | None,
        avatar_id: str | None,
    ) -> User | None:
        """Actualiza de forma atómica solo si la versión sigue siendo la esperada.

        Devuelve `None` cuando la cuenta no existe, fue eliminada o la versión
        cambió. `expected_version=None` (cabecera `If-Match: *`) omite la
        comprobación.
        """
        values: dict[str, Any] = {"version": User.version + 1}
        if name is not None:
            values["name"] = name
        if time_zone is not None:
            values["time_zone"] = time_zone
        if avatar_id is not None:
            values["avatar_id"] = avatar_id

        conditions = [User.id == user_id, User.deleted_at.is_(None)]
        if expected_version is not None:
            conditions.append(User.version == expected_version)

        result = self.session.execute(
            update(User)
            .where(*conditions)
            .values(**values)
            .execution_options(synchronize_session=False)
        )
        if not result.rowcount:
            return None

        user = self.session.get(User, user_id)
        if user is not None:
            self.session.refresh(user)
        return user

    def soft_delete(self, user_id: uuid.UUID, now: datetime) -> bool:
        """Marca la cuenta como eliminada sin borrar sus filas."""
        result = self.session.execute(
            update(User)
            .where(User.id == user_id, User.deleted_at.is_(None))
            .values(deleted_at=now, version=User.version + 1)
        )
        return bool(result.rowcount)


class PreferenceRepository:
    """Lectura y escritura de `user_preferences`."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, user_id: uuid.UUID) -> UserPreference | None:
        return self.session.scalar(select(UserPreference).where(UserPreference.user_id == user_id))

    def create(
        self,
        *,
        user_id: uuid.UUID,
        selected_goals: list[str] | None = None,
        daily_goal_minutes: int = 30,
        locale: str = "es",
    ) -> UserPreference:
        preference = UserPreference(
            user_id=user_id,
            selected_goals=selected_goals or [],
            daily_goal_minutes=daily_goal_minutes,
            locale=locale,
        )
        self.session.add(preference)
        return preference

    def update(
        self,
        preference: UserPreference,
        *,
        selected_goals: list[str] | None,
        daily_goal_minutes: int | None,
    ) -> UserPreference:
        """Aplica solo los campos enviados y sube la versión."""
        if selected_goals is not None:
            preference.selected_goals = selected_goals
        if daily_goal_minutes is not None:
            preference.daily_goal_minutes = daily_goal_minutes
        preference.version += 1
        return preference
