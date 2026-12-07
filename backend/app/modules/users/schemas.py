"""Esquemas del perfil y las preferencias del usuario."""

from __future__ import annotations

from pydantic import ConfigDict, Field, field_validator
from pydantic.alias_generators import to_camel

from app.core.schemas import CamelModel, TimeZone


class UpdateProfileRequest(CamelModel):
    """Cuerpo de `PUT /users/me` (esquema `UpdateProfileRequest`)."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    time_zone: TimeZone | None = None
    avatar_id: str | None = Field(default=None, min_length=1, max_length=60)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("El nombre no puede estar vacío.")
        return value


class PreferencesResponse(CamelModel):
    """Esquema `Preferences` del contrato."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )

    selected_goals: list[str] = Field(default_factory=list)
    daily_goal_minutes: int = 30


class UpdatePreferencesRequest(CamelModel):
    """Cuerpo de `PUT /users/me/preferences`.

    Los campos omitidos conservan su valor actual: el contrato no los marca como
    obligatorios y así un cliente no borra sus metas por accidente.
    """

    selected_goals: list[str] | None = Field(default=None, max_length=50)
    daily_goal_minutes: int | None = Field(default=None, ge=1, le=1440)
