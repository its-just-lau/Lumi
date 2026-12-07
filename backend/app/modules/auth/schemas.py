"""Esquemas de entrada y salida del módulo Auth."""

from __future__ import annotations

import uuid
from typing import Annotated

from pydantic import BeforeValidator, ConfigDict, EmailStr, Field, field_validator
from pydantic.alias_generators import to_camel

from app.core.schemas import CamelModel, TimeZone


def _normalize_email(value: object) -> object:
    """Normaliza el correo: sin espacios y en minúsculas, como el índice único."""
    return value.strip().lower() if isinstance(value, str) else value


NormalizedEmail = Annotated[EmailStr, BeforeValidator(_normalize_email)]


class RegisterRequest(CamelModel):
    """Cuerpo de `POST /auth/register` (esquema `RegisterRequest`)."""

    name: str = Field(min_length=1, max_length=120)
    email: NormalizedEmail
    password: str = Field(min_length=8, max_length=128)
    time_zone: TimeZone
    selected_goals: list[str] = Field(default_factory=list, max_length=50)
    daily_goal_minutes: int = Field(default=30, ge=1, le=1440)

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("El nombre no puede estar vacío.")
        return value


class LoginRequest(CamelModel):
    """Cuerpo de `POST /auth/login` (esquema `LoginRequest`)."""

    email: NormalizedEmail
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(CamelModel):
    """Cuerpo de `POST /auth/refresh` y `POST /auth/logout`."""

    refresh_token: str = Field(min_length=1, max_length=256)


class GoogleLoginRequest(CamelModel):
    """Cuerpo de `POST /auth/google` (esquema `GoogleLoginRequest`)."""

    id_token: str = Field(min_length=1)


class ForgotPasswordRequest(CamelModel):
    """Cuerpo de `POST /auth/password/forgot`."""

    email: NormalizedEmail


class ResetPasswordRequest(CamelModel):
    """Cuerpo de `POST /auth/password/reset`."""

    token: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=8, max_length=128)


class UserResponse(CamelModel):
    """Esquema `User` del contrato."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )

    id: uuid.UUID
    name: str
    email: EmailStr
    time_zone: str
    avatar_id: str = "avatar_default"
    version: int


class AuthResponse(CamelModel):
    """Esquema `AuthResponse` del contrato."""

    access_token: str
    refresh_token: str
    expires_in: int
    user: UserResponse
