"""Pruebas de los esquemas de autenticación."""

from __future__ import annotations

import uuid

import pytest
from pydantic import ValidationError

from app.modules.auth.schemas import (
    AuthResponse,
    RefreshRequest,
    RegisterRequest,
    UserResponse,
)


def test_register_acepta_camel_case_y_normaliza_el_correo() -> None:
    request = RegisterRequest.model_validate(
        {
            "name": "  Ana  ",
            "email": "  Ana@Example.com ",
            "password": "ClaveSegura123",
            "timeZone": "America/Monterrey",
            "selectedGoals": ["estudiar"],
            "dailyGoalMinutes": 45,
        }
    )

    assert request.name == "Ana"
    assert request.email == "ana@example.com"
    assert request.time_zone == "America/Monterrey"
    assert request.selected_goals == ["estudiar"]
    assert request.daily_goal_minutes == 45


def test_la_contrasena_debe_tener_al_menos_ocho_caracteres() -> None:
    with pytest.raises(ValidationError):
        RegisterRequest.model_validate(
            {
                "name": "Ana",
                "email": "ana@example.com",
                "password": "corta",
                "timeZone": "UTC",
            }
        )


def test_la_zona_horaria_debe_ser_iana() -> None:
    with pytest.raises(ValidationError):
        RegisterRequest.model_validate(
            {
                "name": "Ana",
                "email": "ana@example.com",
                "password": "ClaveSegura123",
                "timeZone": "Marte/Olympus",
            }
        )


def test_el_refresh_token_es_obligatorio_en_camel_case() -> None:
    request = RefreshRequest.model_validate({"refreshToken": "abc"})

    assert request.refresh_token == "abc"


def test_la_respuesta_serializa_en_camel_case() -> None:
    user = UserResponse(
        id=uuid.uuid4(),
        name="Ana",
        email="ana@example.com",
        time_zone="UTC",
        version=1,
    )
    response = AuthResponse(
        access_token="a",
        refresh_token="r",
        expires_in=900,
        user=user,
    )

    body = response.model_dump(by_alias=True)

    assert set(body) == {"accessToken", "refreshToken", "expiresIn", "user"}
    assert body["user"]["timeZone"] == "UTC"
