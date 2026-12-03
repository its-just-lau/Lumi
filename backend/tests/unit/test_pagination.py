"""Pruebas de los cursores firmados de paginación."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.core.errors import ApiError
from app.shared.pagination import Cursor, decode_cursor, encode_cursor

USER_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")
OTHER_USER = uuid.UUID("22222222-2222-4222-8222-222222222222")
POSITION = Cursor(
    updated_at=datetime(2026, 12, 3, 1, 30, tzinfo=UTC),
    id=uuid.UUID("33333333-3333-4333-8333-333333333333"),
)


def test_el_cursor_va_y_vuelve_con_la_misma_posicion() -> None:
    token = encode_cursor(user_id=USER_ID, collection="tasks", cursor=POSITION)

    decoded = decode_cursor(token, user_id=USER_ID, collection="tasks")

    assert decoded == POSITION


def test_el_cursor_de_otra_coleccion_se_rechaza() -> None:
    token = encode_cursor(user_id=USER_ID, collection="tasks", cursor=POSITION)

    with pytest.raises(ApiError) as excinfo:
        decode_cursor(token, user_id=USER_ID, collection="subjects")

    assert excinfo.value.status_code == 422
    assert excinfo.value.code == "VALIDATION_ERROR"


def test_el_cursor_de_otro_usuario_se_rechaza() -> None:
    token = encode_cursor(user_id=USER_ID, collection="tasks", cursor=POSITION)

    with pytest.raises(ApiError) as excinfo:
        decode_cursor(token, user_id=OTHER_USER, collection="tasks")

    assert excinfo.value.status_code == 422


def test_un_cursor_vencido_se_rechaza() -> None:
    token = encode_cursor(
        user_id=USER_ID,
        collection="tasks",
        cursor=POSITION,
        now=datetime.now(UTC) - timedelta(days=2),
    )

    with pytest.raises(ApiError) as excinfo:
        decode_cursor(token, user_id=USER_ID, collection="tasks")

    assert excinfo.value.status_code == 422


def test_un_texto_arbitrario_no_es_un_cursor() -> None:
    with pytest.raises(ApiError):
        decode_cursor("no-es-un-cursor", user_id=USER_ID, collection="tasks")
