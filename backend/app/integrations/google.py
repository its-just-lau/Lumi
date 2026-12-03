"""Verificación de los ID tokens que emite Google Sign-In.

La firma, la expiración y la audiencia las valida `google-auth`. Aquí se añaden
las comprobaciones que el contrato exige y que esa librería no impone: emisor de
Google y correo verificado.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from google.auth.exceptions import GoogleAuthError
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token

VALID_ISSUERS = frozenset({"accounts.google.com", "https://accounts.google.com"})


class GoogleTokenError(Exception):
    """El ID token no es de Google, expiró, es de otra audiencia o no es válido."""


@dataclass(frozen=True)
class GoogleIdentity:
    """Datos mínimos y ya verificados de una cuenta de Google."""

    subject: str
    email: str
    name: str


def verify_google_id_token(token: str, audience: str) -> GoogleIdentity:
    """Verifica el token contra Google y devuelve la identidad.

    `audience` es el ID de cliente Web de Lumi (`GOOGLE_WEB_CLIENT_ID`). Si no
    está configurado, no se puede verificar y se lanza `GoogleTokenError`.
    """
    if not audience:
        raise GoogleTokenError("GOOGLE_WEB_CLIENT_ID no está configurada")

    try:
        payload = google_id_token.verify_oauth2_token(token, google_requests.Request(), audience)
    except (ValueError, GoogleAuthError) as exc:
        raise GoogleTokenError("El ID token de Google no es válido") from exc

    return identity_from_payload(payload)


def identity_from_payload(payload: dict[str, Any]) -> GoogleIdentity:
    """Valida las reclamaciones del token ya verificado por `google-auth`."""
    if payload.get("iss") not in VALID_ISSUERS:
        raise GoogleTokenError("El emisor del token no es Google")

    if payload.get("email_verified") is not True:
        raise GoogleTokenError("El correo de Google no está verificado")

    email = payload.get("email")
    subject = payload.get("sub")
    if not isinstance(email, str) or not email.strip():
        raise GoogleTokenError("El token no incluye un correo electrónico")
    if not isinstance(subject, str) or not subject.strip():
        raise GoogleTokenError("El token no incluye el identificador de la cuenta")

    name = payload.get("name")
    if not isinstance(name, str) or not name.strip():
        name = email.strip().lower().split("@", 1)[0]

    return GoogleIdentity(
        subject=subject.strip(),
        email=email.strip().lower(),
        name=name.strip(),
    )
