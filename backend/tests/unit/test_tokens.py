"""Pruebas de los tokens de acceso y de refresco."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import jwt as pyjwt
import pytest

from app.core.config import get_settings
from app.core.tokens import (
    JWT_ALGORITHM,
    JWT_ISSUER,
    TokenExpiredError,
    TokenInvalidError,
    create_access_token,
    decode_access_token,
    hash_token,
    new_refresh_token,
)


def test_un_token_valido_devuelve_el_usuario() -> None:
    user_id = uuid.uuid4()

    token, expires_in = create_access_token(user_id)

    assert expires_in == 15 * 60
    assert decode_access_token(token) == user_id


def test_un_token_expirado_se_detecta() -> None:
    token, _ = create_access_token(
        uuid.uuid4(),
        now=datetime.now(UTC) - timedelta(minutes=30),
        minutes=15,
    )

    with pytest.raises(TokenExpiredError):
        decode_access_token(token)


def test_una_firma_distinta_se_rechaza(monkeypatch: pytest.MonkeyPatch) -> None:
    token, _ = create_access_token(uuid.uuid4())
    monkeypatch.setenv("JWT_SECRET", "otro-secreto-" + "y" * 32)
    get_settings.cache_clear()

    with pytest.raises(TokenInvalidError):
        decode_access_token(token)


def test_un_emisor_distinto_se_rechaza() -> None:
    now = datetime.now(UTC)
    token = pyjwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "iat": now,
            "exp": now + timedelta(minutes=15),
            "iss": "otro-emisor",
            "typ": "access",
        },
        get_settings().jwt_secret,
        algorithm=JWT_ALGORITHM,
    )

    with pytest.raises(TokenInvalidError):
        decode_access_token(token)


def test_un_token_que_no_es_de_acceso_se_rechaza() -> None:
    now = datetime.now(UTC)
    token = pyjwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "iat": now,
            "exp": now + timedelta(minutes=15),
            "iss": JWT_ISSUER,
            "typ": "refresh",
        },
        get_settings().jwt_secret,
        algorithm=JWT_ALGORITHM,
    )

    with pytest.raises(TokenInvalidError):
        decode_access_token(token)


def test_los_refresh_tokens_son_opacos_y_unicos() -> None:
    first = new_refresh_token()
    second = new_refresh_token()

    assert first != second
    assert len(first) >= 64
    assert hash_token(first) == hash_token(first)
    assert hash_token(first) != hash_token(second)
    assert len(hash_token(first)) == 64
