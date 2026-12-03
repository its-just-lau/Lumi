"""Pruebas de la verificación de ID tokens de Google."""

from __future__ import annotations

import pytest

from app.integrations import google
from app.integrations.google import GoogleTokenError, identity_from_payload


def _payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "iss": "https://accounts.google.com",
        "email_verified": True,
        "email": "Ana@Example.com",
        "sub": "1234567890",
        "name": "Ana López",
    }
    payload.update(overrides)
    return payload


def test_una_identidad_valida_se_normaliza() -> None:
    identity = identity_from_payload(_payload())

    assert identity.email == "ana@example.com"
    assert identity.subject == "1234567890"
    assert identity.name == "Ana López"


def test_sin_nombre_se_usa_el_correo() -> None:
    identity = identity_from_payload(_payload(name=""))

    assert identity.name == "ana"


def test_un_emisor_distinto_se_rechaza() -> None:
    with pytest.raises(GoogleTokenError):
        identity_from_payload(_payload(iss="https://ejemplo.com"))


def test_un_correo_no_verificado_se_rechaza() -> None:
    with pytest.raises(GoogleTokenError):
        identity_from_payload(_payload(email_verified=False))


def test_sin_correo_se_rechaza() -> None:
    with pytest.raises(GoogleTokenError):
        identity_from_payload(_payload(email=""))


def test_sin_identificador_se_rechaza() -> None:
    with pytest.raises(GoogleTokenError):
        identity_from_payload(_payload(sub=""))


def test_sin_audiencia_configurada_se_rechaza() -> None:
    with pytest.raises(GoogleTokenError):
        google.verify_google_id_token("token", "")


def test_un_token_que_google_rechaza_se_traduce(monkeypatch: pytest.MonkeyPatch) -> None:
    def _falla(*args: object, **kwargs: object) -> dict[str, object]:
        raise ValueError("Wrong number of segments")

    monkeypatch.setattr(google.google_id_token, "verify_oauth2_token", _falla)

    with pytest.raises(GoogleTokenError):
        google.verify_google_id_token("token-invalido", "cliente-web.apps.googleusercontent.com")


def test_un_payload_con_emisor_ajeno_se_rechaza_tras_verificar(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        google.google_id_token,
        "verify_oauth2_token",
        lambda *args, **kwargs: _payload(iss="https://ejemplo.com"),
    )

    with pytest.raises(GoogleTokenError):
        google.verify_google_id_token("token", "cliente-web.apps.googleusercontent.com")
