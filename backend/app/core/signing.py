"""Firma y verificación de tokens opacos que no son de autenticación.

Los cursores de paginación y los tokens de sincronización son JWT firmados con
la misma clave que los access tokens, pero con un `typ` propio. Así el servidor
puede comprobar que el cliente no los alteró y que pertenecen al usuario y a la
colección correctos.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import jwt

from app.core.config import get_settings

JWT_ALGORITHM = "HS256"
JWT_ISSUER = "lumi-api"


class SignedTokenExpiredError(Exception):
    """El token estaba bien firmado pero ya venció."""


class SignedTokenInvalidError(Exception):
    """El token está mal formado, tiene otra firma, otro emisor u otro tipo."""


def signing_secret() -> str:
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


def encode_signed_token(
    *,
    subject: uuid.UUID,
    token_type: str,
    expires_at: datetime,
    issued_at: datetime | None = None,
    extra: dict[str, Any] | None = None,
) -> str:
    """Firma un token con `sub`, `typ`, `iat` y `exp`."""
    payload: dict[str, Any] = {
        "sub": str(subject),
        "typ": token_type,
        "iat": issued_at or datetime.now(UTC),
        "exp": expires_at,
        "iss": JWT_ISSUER,
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, signing_secret(), algorithm=JWT_ALGORITHM)


def decode_signed_token(token: str, *, expected_type: str) -> dict[str, Any]:
    """Valida firma, emisor, expiración y tipo; devuelve el contenido."""
    try:
        payload = jwt.decode(
            token,
            signing_secret(),
            algorithms=[JWT_ALGORITHM],
            issuer=JWT_ISSUER,
            options={"require": ["exp", "iat", "sub", "iss"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise SignedTokenExpiredError from exc
    except jwt.InvalidTokenError as exc:
        raise SignedTokenInvalidError from exc

    if payload.get("typ") != expected_type:
        raise SignedTokenInvalidError("El token no es del tipo esperado")
    return payload
