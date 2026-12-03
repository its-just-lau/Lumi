"""Emisión y verificación de tokens de acceso y de refresco.

El access token es un JWT firmado con HS256 y vida corta (15 minutos por
defecto). El refresh token es opaco: se entrega al cliente una sola vez y en la
base solo se guarda su hash SHA-256, de modo que una filtración de la tabla no
permita reutilizarlo.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt

from app.core.config import get_settings

JWT_ALGORITHM = "HS256"
JWT_ISSUER = "lumi-api"
REFRESH_TOKEN_BYTES = 48


class TokenExpiredError(Exception):
    """El access token es válido pero ya expiró."""


class TokenInvalidError(Exception):
    """El access token está mal formado, tiene otra firma u otro emisor."""


def _secret() -> str:
    """Devuelve la clave de firma o falla con un mensaje accionable."""
    secret = get_settings().jwt_secret
    if not secret:
        raise RuntimeError(
            "JWT_SECRET no está configurada. Define una cadena aleatoria de al menos "
            "32 caracteres en el entorno o en backend/.env."
        )
    if len(secret) < 32:
        raise RuntimeError("JWT_SECRET es demasiado corta: usa al menos 32 caracteres aleatorios.")
    return secret


def create_access_token(
    user_id: uuid.UUID,
    *,
    now: datetime | None = None,
    minutes: int | None = None,
) -> tuple[str, int]:
    """Firma un access token y devuelve `(token, segundosDeVigencia)`.

    `now` y `minutes` existen para las pruebas de expiración; en producción se
    usan el reloj y la configuración.
    """
    settings = get_settings()
    issued_at = now or datetime.now(UTC)
    lifetime_minutes = settings.jwt_access_minutes if minutes is None else minutes
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "iat": issued_at,
        "exp": issued_at + timedelta(minutes=lifetime_minutes),
        "iss": JWT_ISSUER,
        "typ": "access",
    }
    token = jwt.encode(payload, _secret(), algorithm=JWT_ALGORITHM)
    return token, int(lifetime_minutes * 60)


def decode_access_token(token: str) -> uuid.UUID:
    """Verifica firma, emisor y expiración, y devuelve el id del usuario."""
    try:
        payload = jwt.decode(
            token,
            _secret(),
            algorithms=[JWT_ALGORITHM],
            issuer=JWT_ISSUER,
            options={"require": ["exp", "iat", "sub", "iss"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenExpiredError from exc
    except jwt.InvalidTokenError as exc:
        raise TokenInvalidError from exc

    if payload.get("typ") != "access":
        raise TokenInvalidError("El token no es de acceso")

    try:
        return uuid.UUID(str(payload["sub"]))
    except (KeyError, ValueError) as exc:
        raise TokenInvalidError("El token no identifica a un usuario válido") from exc


def new_refresh_token() -> str:
    """Genera un refresh token opaco con suficiente entropía."""
    return secrets.token_urlsafe(REFRESH_TOKEN_BYTES)


def hash_token(token: str) -> str:
    """Hash determinista con el que se busca un token opaco en la base."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
