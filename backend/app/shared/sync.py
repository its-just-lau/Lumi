"""Tokens de sincronización incremental.

`GET /sync/state` entrega un `syncRunToken` de vida corta y el orden en que el
cliente debe recorrer las colecciones. Las listas aceptan un `syncToken` que
marca el punto hasta el que el cliente ya sincronizó: con él se devuelven solo
los elementos cambiados, incluidos los borrados lógicos (`deletedAt`).

Los tokens son JWT firmados y llevan el usuario en `sub`; si están vencidos o
manipulados se responde `410 SYNC_EXPIRED`, como pide el contrato.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.signing import (
    SignedTokenExpiredError,
    SignedTokenInvalidError,
    decode_signed_token,
    encode_signed_token,
)

SYNC_RUN_TYPE = "sync_run"
SYNC_TOKEN_TYPE = "sync_token"

# Orden acordado en el contrato (`SyncState.collections`).
SYNC_COLLECTIONS: tuple[tuple[str, int], ...] = (
    ("semesters", 1),
    ("subjects", 2),
    ("tasks", 3),
    ("study-sessions", 4),
    ("materials", 5),
)


@dataclass(frozen=True)
class SyncRun:
    """Resultado de `GET /sync/state`."""

    server_time: datetime
    sync_run_token: str
    expires_at: datetime


@dataclass(frozen=True)
class SyncContext:
    """Punto de sincronización resuelto para una lista."""

    watermark: datetime
    token: str
    server_time: datetime
    incremental: bool


def db_now(session: Session) -> datetime:
    """Hora del servidor de base de datos, que es la que usan `updated_at`."""
    value = session.scalar(select(func.now()))
    if value is None:
        return datetime.now(UTC)
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _sync_expired(message: str) -> ApiError:
    return ApiError(
        410,
        "SYNC_EXPIRED",
        details={"reason": message},
    )


def encode_sync_token(
    user_id: uuid.UUID,
    watermark: datetime,
    *,
    now: datetime | None = None,
) -> str:
    """Firma un token cuyo `iat` es el punto de sincronización."""
    issued_at = now or datetime.now(UTC)
    return encode_signed_token(
        subject=user_id,
        token_type=SYNC_TOKEN_TYPE,
        issued_at=watermark,
        expires_at=issued_at + timedelta(days=get_settings().sync_token_days),
    )


def issue_sync_state(session: Session, user_id: uuid.UUID) -> SyncRun:
    """Crea el estado de sincronización con un token de corrida de vida corta."""
    server_time = db_now(session)
    expires_at = server_time + timedelta(minutes=get_settings().sync_run_minutes)
    token = encode_signed_token(
        subject=user_id,
        token_type=SYNC_RUN_TYPE,
        issued_at=server_time,
        expires_at=expires_at,
    )
    return SyncRun(server_time=server_time, sync_run_token=token, expires_at=expires_at)


def _validate_run(user_id: uuid.UUID, sync_run: str) -> None:
    try:
        payload = decode_signed_token(sync_run, expected_type=SYNC_RUN_TYPE)
    except (SignedTokenExpiredError, SignedTokenInvalidError) as exc:
        raise _sync_expired("SYNC_RUN_EXPIRED") from exc
    if payload.get("sub") != str(user_id):
        raise _sync_expired("SYNC_RUN_INVALID")


def _decode_watermark(user_id: uuid.UUID, sync_token: str) -> datetime:
    try:
        payload = decode_signed_token(sync_token, expected_type=SYNC_TOKEN_TYPE)
    except (SignedTokenExpiredError, SignedTokenInvalidError) as exc:
        raise _sync_expired("SYNC_TOKEN_EXPIRED") from exc
    if payload.get("sub") != str(user_id):
        raise _sync_expired("SYNC_TOKEN_INVALID")
    try:
        return datetime.fromtimestamp(int(payload["iat"]), tz=UTC)
    except (KeyError, TypeError, ValueError) as exc:
        raise _sync_expired("SYNC_TOKEN_INVALID") from exc


def resolve_sync(
    session: Session,
    user_id: uuid.UUID,
    *,
    sync_token: str | None,
    sync_run: str | None,
) -> SyncContext:
    """Resuelve el punto de sincronización de una lista.

    Sin `syncToken` la lista es completa (solo elementos activos). Con
    `syncToken` es incremental y también devuelve los borrados lógicos.
    """
    server_time = db_now(session)
    if sync_run:
        _validate_run(user_id, sync_run)

    incremental = bool(sync_token)
    watermark = _decode_watermark(user_id, sync_token) if sync_token else server_time

    return SyncContext(
        watermark=watermark,
        token=encode_sync_token(user_id, watermark, now=server_time),
        server_time=server_time,
        incremental=incremental,
    )
