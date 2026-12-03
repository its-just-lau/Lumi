"""Pruebas de los tokens firmados que no son de autenticación."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.core.signing import (
    SignedTokenExpiredError,
    SignedTokenInvalidError,
    decode_signed_token,
    encode_signed_token,
    signing_secret,
)

USER_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")


def _token(
    *,
    token_type: str = "sync_run",
    expires_in: timedelta = timedelta(minutes=5),
    extra: dict[str, object] | None = None,
) -> str:
    now = datetime.now(UTC)
    return encode_signed_token(
        subject=USER_ID,
        token_type=token_type,
        issued_at=now,
        expires_at=now + expires_in,
        extra=extra,
    )


def test_la_clave_de_firma_se_lee_de_la_configuracion() -> None:
    assert len(signing_secret()) >= 32


def test_el_token_conserva_sujeto_tipo_y_datos_extra() -> None:
    payload = decode_signed_token(_token(extra={"col": "tasks"}), expected_type="sync_run")

    assert payload["sub"] == str(USER_ID)
    assert payload["typ"] == "sync_run"
    assert payload["col"] == "tasks"


def test_un_token_de_otro_tipo_se_rechaza() -> None:
    token = _token(token_type="pagination_cursor")

    with pytest.raises(SignedTokenInvalidError):
        decode_signed_token(token, expected_type="sync_run")


def test_un_token_vencido_se_distingue_de_uno_invalido() -> None:
    token = _token(expires_in=timedelta(seconds=-1))

    with pytest.raises(SignedTokenExpiredError):
        decode_signed_token(token, expected_type="sync_run")


def test_un_token_manipulado_se_rechaza() -> None:
    token = _token()
    manipulado = token[:-3] + ("aaa" if not token.endswith("aaa") else "bbb")

    with pytest.raises(SignedTokenInvalidError):
        decode_signed_token(manipulado, expected_type="sync_run")
