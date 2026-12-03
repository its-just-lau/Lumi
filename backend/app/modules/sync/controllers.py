"""Ruta del estado de sincronización."""

from __future__ import annotations

from fastapi import APIRouter

from app.modules.auth.dependencies import CurrentUser, SessionDep
from app.modules.sync.schemas import SyncCollection, SyncState
from app.shared.sync import SYNC_COLLECTIONS, issue_sync_state

router = APIRouter(tags=["Sync"])


@router.get(
    "/sync/state",
    response_model=SyncState,
    summary="Obtener punto de lectura y orden de sincronización",
    description=(
        "Entrega la hora del servidor, un `syncRunToken` de vida corta y el orden "
        "en que deben recorrerse las colecciones."
    ),
    operation_id="getSyncState",
)
def get_sync_state(user: CurrentUser, session: SessionDep) -> SyncState:
    run = issue_sync_state(session, user.id)
    return SyncState(
        server_time=run.server_time,
        sync_run_token=run.sync_run_token,
        expires_at=run.expires_at,
        collections=[SyncCollection(name=name, order=order) for name, order in SYNC_COLLECTIONS],
    )
