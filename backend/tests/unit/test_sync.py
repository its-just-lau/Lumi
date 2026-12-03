"""Pruebas de los tokens de sincronización incremental.

No tocan PostgreSQL: `db_now` se sustituye con una sesión falsa que devuelve una
hora fija, porque las dos funciones bajo prueba solo consultan `now()`.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.core.errors import ApiError
from app.core.signing import encode_signed_token
from app.shared.sync import (
    SYNC_COLLECTIONS,
    SYNC_RUN_TYPE,
    SYNC_TOKEN_TYPE,
    resolve_sync,
)

USER_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")
OTHER_USER = uuid.UUID("22222222-2222-4222-8222-222222222222")
SERVER_TIME = datetime(2026, 12, 3, 2, 0, tzinfo=UTC)


class FakeSession:
    """Sesión mínima que responde a la consulta de `now()`."""

    def __init__(self, now: datetime = SERVER_TIME) -> None:
        self.now = now

    def scalar(self, statement: object) -> datetime:
        return self.now


def _sync_token(
    user_id: uuid.UUID = USER_ID,
    *,
    watermark: datetime = SERVER_TIME - timedelta(hours=1),
    expires_in: timedelta = timedelta(days=30),
) -> str:
    return encode_signed_token(
        subject=user_id,
        token_type=SYNC_TOKEN_TYPE,
        issued_at=watermark,
        expires_at=datetime.now(UTC) + expires_in,
    )


def test_sin_token_la_lista_es_completa_y_el_token_apunta_al_presente() -> None:
    context = resolve_sync(FakeSession(), USER_ID, sync_token=None, sync_run=None)

    assert context.incremental is False
    assert context.watermark == SERVER_TIME
    assert context.server_time == SERVER_TIME
    assert context.token


def test_el_token_devuelto_sirve_para_la_siguiente_sincronizacion() -> None:
    first = resolve_sync(FakeSession(), USER_ID, sync_token=None, sync_run=None)

    second = resolve_sync(FakeSession(), USER_ID, sync_token=first.token, sync_run=None)

    assert second.incremental is True
    # El agua no avanza: la siguiente lista empieza donde terminó la anterior.
    assert second.watermark == SERVER_TIME


def test_el_agua_del_token_es_su_fecha_de_emision() -> None:
    watermark = SERVER_TIME - timedelta(hours=3)

    context = resolve_sync(
        FakeSession(),
        USER_ID,
        sync_token=_sync_token(watermark=watermark),
        sync_run=None,
    )

    assert context.watermark == watermark


def test_un_token_de_otro_usuario_responde_sync_expirado() -> None:
    token = _sync_token(OTHER_USER)

    with pytest.raises(ApiError) as excinfo:
        resolve_sync(FakeSession(), USER_ID, sync_token=token, sync_run=None)

    assert excinfo.value.status_code == 410
    assert excinfo.value.code == "SYNC_EXPIRED"
    assert excinfo.value.details == {"reason": "SYNC_TOKEN_INVALID"}


def test_un_token_vencido_responde_sync_expirado() -> None:
    token = _sync_token(expires_in=timedelta(seconds=-1))

    with pytest.raises(ApiError) as excinfo:
        resolve_sync(FakeSession(), USER_ID, sync_token=token, sync_run=None)

    assert excinfo.value.status_code == 410
    assert excinfo.value.details == {"reason": "SYNC_TOKEN_EXPIRED"}


def test_el_sync_run_valido_se_acepta_y_el_ajeno_se_rechaza() -> None:
    run = encode_signed_token(
        subject=USER_ID,
        token_type=SYNC_RUN_TYPE,
        issued_at=datetime.now(UTC),
        expires_at=datetime.now(UTC) + timedelta(minutes=30),
    )
    resolve_sync(FakeSession(), USER_ID, sync_token=None, sync_run=run)

    with pytest.raises(ApiError) as excinfo:
        resolve_sync(FakeSession(), OTHER_USER, sync_token=None, sync_run=run)

    assert excinfo.value.details == {"reason": "SYNC_RUN_INVALID"}


def test_el_orden_de_las_colecciones_coincide_con_el_contrato() -> None:
    assert SYNC_COLLECTIONS == (
        ("semesters", 1),
        ("subjects", 2),
        ("tasks", 3),
        ("study-sessions", 4),
        ("materials", 5),
    )
