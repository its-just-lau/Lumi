"""Idempotencia de las operaciones que crean o cambian estado.

El contrato exige `Idempotency-Key` en completar y reabrir tareas, registrar
sesiones de estudio y, más adelante, comprar en la tienda. La primera petición
guarda su respuesta; repetir la misma llave con el mismo cuerpo devuelve esa
respuesta sin volver a ejecutar la acción. La misma llave con otro cuerpo es un
`409 CONFLICT`.

La fila se guarda en la misma transacción que el cambio, para que no exista una
ventana en la que el efecto esté aplicado pero la llave no.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    select,
)
from sqlalchemy import Uuid as SAUuid
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.core.config import get_settings
from app.core.database import Base
from app.core.errors import ApiError


class IdempotencyKey(Base):
    """Respuesta guardada de una operación idempotente."""

    __tablename__ = "idempotency_keys"
    __table_args__ = (
        UniqueConstraint("user_id", "key", name="uq_idempotency_keys_user_key"),
        Index("ix_idempotency_keys_expires_at", "expires_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(SAUuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    key: Mapped[str] = mapped_column(String(36), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    response: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


@dataclass(frozen=True)
class StoredResponse:
    """Respuesta que se devuelve al repetir una llave idempotente."""

    status_code: int
    body: dict[str, Any]


def fingerprint(scope: str, payload: dict[str, Any]) -> str:
    """Hash estable del alcance y el cuerpo de la petición."""
    canonical = json.dumps(
        {"scope": scope, "payload": payload},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class IdempotencyRepository:
    """Acceso a `idempotency_keys`."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, user_id: uuid.UUID, key: str) -> IdempotencyKey | None:
        return self.session.scalar(
            select(IdempotencyKey).where(
                IdempotencyKey.user_id == user_id,
                IdempotencyKey.key == key,
            )
        )

    def create(
        self,
        *,
        user_id: uuid.UUID,
        key: str,
        request_hash: str,
        status_code: int,
        response: dict[str, Any],
        expires_at: datetime,
    ) -> IdempotencyKey:
        row = IdempotencyKey(
            user_id=user_id,
            key=key,
            request_hash=request_hash,
            status_code=status_code,
            response=response,
            expires_at=expires_at,
        )
        self.session.add(row)
        return row


class IdempotencyService:
    """Replay y registro de respuestas idempotentes."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = IdempotencyRepository(session)

    def replay(
        self,
        user_id: uuid.UUID,
        key: uuid.UUID,
        *,
        scope: str,
        payload: dict[str, Any],
    ) -> StoredResponse | None:
        """Devuelve la respuesta guardada o `None` si la llave es nueva.

        Una llave vencida se descarta y se trata como nueva. Si el cuerpo cambió,
        se responde `409` para no ejecutar dos operaciones distintas con la misma
        llave.
        """
        row = self.repository.get(user_id, str(key))
        if row is None:
            return None

        now = datetime.now(UTC)
        if row.expires_at <= now:
            self.session.delete(row)
            self.session.flush()
            return None

        if row.request_hash != fingerprint(scope, payload):
            raise ApiError(
                409,
                "CONFLICT",
                details={
                    "reason": "IDEMPOTENCY_KEY_REUSED",
                    "idempotencyKey": str(key),
                },
            )
        return StoredResponse(status_code=row.status_code, body=row.response)

    def run(
        self,
        *,
        user_id: uuid.UUID,
        key: uuid.UUID,
        scope: str,
        payload: dict[str, Any],
        status_code: int,
        action: Callable[[], dict[str, Any]],
    ) -> StoredResponse:
        """Ejecuta la acción una sola vez y guarda su respuesta en la transacción."""
        stored = self.replay(user_id, key, scope=scope, payload=payload)
        if stored is not None:
            return stored

        body = action()
        self.repository.create(
            user_id=user_id,
            key=str(key),
            request_hash=fingerprint(scope, payload),
            status_code=status_code,
            response=body,
            expires_at=datetime.now(UTC) + timedelta(hours=get_settings().idempotency_hours),
        )
        try:
            self.session.commit()
        except IntegrityError:
            # Otra petición con la misma llave ganó la carrera: su respuesta ya
            # está guardada. Se descarta esta transacción y se devuelve la suya.
            self.session.rollback()
            stored = self.replay(user_id, key, scope=scope, payload=payload)
            if stored is not None:
                return stored
            raise
        return StoredResponse(status_code=status_code, body=body)
