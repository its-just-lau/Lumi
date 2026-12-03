"""Esquemas del estado de sincronización."""

from __future__ import annotations

from typing import Literal

from app.core.schemas import CamelResponse, Instant

SyncCollectionName = Literal["semesters", "subjects", "tasks", "study-sessions", "materials"]


class SyncCollection(CamelResponse):
    """Una colección y su orden de recorrido."""

    name: SyncCollectionName
    order: int


class SyncState(CamelResponse):
    """Esquema `SyncState` del contrato."""

    server_time: Instant
    sync_run_token: str
    expires_at: Instant
    collections: list[SyncCollection]
