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
from app.core.signing import signing_secret

JWT_ALGORITHM = "HS256"
JWT_ISSUER = "lumi-api"
REFRESH_TOKEN_BYTES = 48


class TokenExpiredError(Exception):
    """El access token es válido pero ya expiró."""


class TokenInvalidError(Exception):
    """El access token está mal formado, tiene otra firma u otro emisor."""


def _secret() -> str:
    """Devuelve la clave de firma o falla con un mensaje accionable."""
    return signing_secret()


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


# Sin 0/O ni 1/I/L para que se pueda leer y escribir sin confusiones.
_RESET_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
RESET_CODE_LENGTH = 8


def new_reset_code() -> str:
    """Código corto de recuperación (8 caracteres) que el usuario escribe en la app."""
    return "".join(secrets.choice(_RESET_ALPHABET) for _ in range(RESET_CODE_LENGTH))


def normalize_reset_code(code: str) -> str:
    """Quita espacios y guiones y pasa a mayúsculas: acepta `abcd-2345` o `ABCD 2345`."""
    return code.replace("-", "").replace(" ", "").strip().upper()


def hash_token(token: str) -> str:
    """Hash determinista con el que se busca un token opaco en la base."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
