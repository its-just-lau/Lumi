"""Paginación por cursor y metadatos comunes de las listas sincronizables.

El cursor es un token firmado que apunta al último elemento entregado, de modo
que el cliente no puede fabricar uno ni reutilizar el de otra colección o
usuario. El orden es siempre `(updated_at, id)`, que coincide con el índice
`(user_id, updated_at, id)`.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Select, and_, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.signing import (
    SignedTokenExpiredError,
    SignedTokenInvalidError,
    decode_signed_token,
    encode_signed_token,
)

CURSOR_TYPE = "pagination_cursor"


@dataclass(frozen=True)
class Cursor:
    """Posición del último elemento de una página."""

    updated_at: datetime
    id: uuid.UUID


@dataclass(frozen=True)
class Page:
    """Resultado de una página ya paginada."""

    items: list[Any]
    next_cursor: str | None
    has_more: bool
    sync_token: str
    server_time: datetime


def _invalid_cursor() -> ApiError:
    return ApiError(
        422,
        "VALIDATION_ERROR",
        details={
            "errors": [
                {
                    "field": "cursor",
                    "message": "El cursor no es válido o expiró. Vuelve a pedir la primera página.",
                }
            ]
        },
    )


def encode_cursor(
    *,
    user_id: uuid.UUID,
    collection: str,
    cursor: Cursor,
    now: datetime | None = None,
) -> str:
    """Firma un cursor para el usuario y la colección indicados."""
    issued_at = now or datetime.now(UTC)
    expires_at = issued_at + timedelta(hours=get_settings().cursor_hours)
    return encode_signed_token(
        subject=user_id,
        token_type=CURSOR_TYPE,
        issued_at=issued_at,
        expires_at=expires_at,
        extra={
            "col": collection,
            "updatedAt": cursor.updated_at.astimezone(UTC).isoformat(),
            "id": str(cursor.id),
        },
    )


def decode_cursor(token: str, *, user_id: uuid.UUID, collection: str) -> Cursor:
    """Valida el cursor y devuelve la posición que representa."""
    try:
        payload = decode_signed_token(token, expected_type=CURSOR_TYPE)
        if payload.get("sub") != str(user_id) or payload.get("col") != collection:
            raise _invalid_cursor()
        updated_at = datetime.fromisoformat(str(payload["updatedAt"]))
        return Cursor(updated_at=updated_at.astimezone(UTC), id=uuid.UUID(str(payload["id"])))
    except (SignedTokenExpiredError, SignedTokenInvalidError, KeyError, ValueError) as exc:
        raise _invalid_cursor() from exc


def apply_cursor(statement: Select[Any], model: Any, cursor: Cursor | None) -> Select[Any]:
    """Agrega la condición `(updated_at, id) > cursor` cuando hay cursor."""
    if cursor is None:
        return statement
    return statement.where(
        or_(
            model.updated_at > cursor.updated_at,
            and_(model.updated_at == cursor.updated_at, model.id > cursor.id),
        )
    )


def fetch_page(
    session: Session,
    statement: Select[Any],
    model: Any,
    *,
    user_id: uuid.UUID,
    collection: str,
    cursor: Cursor | None,
    limit: int,
    sync_token: str,
    server_time: datetime,
) -> Page:
    """Ordena, aplica el cursor y arma la página con un elemento de más.

    Se pide `limit + 1` para saber si hay más páginas sin contar toda la tabla.
    """
    statement = apply_cursor(statement.order_by(model.updated_at, model.id), model, cursor)
    rows = list(session.scalars(statement.limit(limit + 1)))
    has_more = len(rows) > limit
    items = rows[:limit]
    next_cursor = None
    if has_more and items:
        last = items[-1]
        next_cursor = encode_cursor(
            user_id=user_id,
            collection=collection,
            cursor=Cursor(updated_at=last.updated_at, id=last.id),
            now=server_time,
        )
    return Page(
        items=items,
        next_cursor=next_cursor,
        has_more=has_more,
        sync_token=sync_token,
        server_time=server_time,
    )


def select_for_user(model: Any, user_id: uuid.UUID) -> Select[Any]:
    """Consulta base de una colección del usuario autenticado."""
    return select(model).where(model.user_id == user_id)
