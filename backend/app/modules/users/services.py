"""Reglas de negocio del perfil y las preferencias."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.etag import parse_if_match
from app.modules.auth.entities import User
from app.modules.auth.repositories import RefreshTokenRepository
from app.modules.store.entities import Inventory, StoreItem
from app.modules.users.repositories import PreferenceRepository, ProfileRepository
from app.modules.users.schemas import (
    PreferencesResponse,
    UpdatePreferencesRequest,
    UpdateProfileRequest,
)


class UserService:
    """Perfil, preferencias y solicitud de eliminación de la cuenta."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.profiles = ProfileRepository(session)
        self.preferences = PreferenceRepository(session)
        self.refresh_tokens = RefreshTokenRepository(session)

    def update_profile(
        self,
        user: User,
        payload: UpdateProfileRequest,
        if_match: str,
    ) -> User:
        """Aplica el cambio si el `If-Match` coincide con la versión actual."""
        expected_version = parse_if_match(if_match)
        if payload.avatar_id is not None:
            item = self.session.scalar(select(StoreItem).where(StoreItem.code == payload.avatar_id))
            if item is None or item.type.value != "avatar":
                raise ApiError(422, "INVALID_AVATAR")
            if payload.avatar_id != "avatar_default":
                owned = self.session.scalar(
                    select(Inventory.quantity).where(
                        Inventory.user_id == user.id,
                        Inventory.item_id == item.id,
                    )
                )
                if not owned:
                    raise ApiError(403, "AVATAR_NOT_OWNED")
        updated = self.profiles.update(
            user.id,
            expected_version=expected_version,
            name=payload.name,
            time_zone=payload.time_zone,
            avatar_id=payload.avatar_id,
        )
        if updated is None:
            current = self.session.get(User, user.id)
            if current is None or current.deleted_at is not None:
                raise ApiError(401, "UNAUTHORIZED")
            raise ApiError(409, "VERSION_CONFLICT")

        self.session.commit()
        return updated

    def delete_account(self, user_id: uuid.UUID) -> None:
        """Marca la cuenta para eliminación y corta todas sus sesiones.

        El periodo de gracia sigue pendiente de confirmación; por eso solo se
        marca `deleted_at` y no se borran filas.
        """
        now = datetime.now(UTC)
        if not self.profiles.soft_delete(user_id, now):
            raise ApiError(401, "UNAUTHORIZED")
        self.refresh_tokens.revoke_all_for_user(user_id, now)
        self.session.commit()

    def get_preferences(self, user_id: uuid.UUID) -> PreferencesResponse:
        """Devuelve las preferencias, creando las de fábrica si faltan."""
        preference = self.preferences.get(user_id)
        if preference is None:
            preference = self.preferences.create(user_id=user_id)
            self.session.commit()
        return PreferencesResponse.model_validate(preference)

    def update_preferences(
        self,
        user_id: uuid.UUID,
        payload: UpdatePreferencesRequest,
    ) -> PreferencesResponse:
        """Actualiza solo los campos enviados y devuelve el estado final."""
        preference = self.preferences.get(user_id)
        if preference is None:
            preference = self.preferences.create(user_id=user_id)

        self.preferences.update(
            preference,
            selected_goals=payload.selected_goals,
            daily_goal_minutes=payload.daily_goal_minutes,
        )
        self.session.commit()
        return PreferencesResponse.model_validate(preference)
