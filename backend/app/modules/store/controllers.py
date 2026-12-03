"""Rutas de la tienda, el inventario y las compras."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Path

from app.modules.auth.dependencies import CurrentUser, SessionDep
from app.modules.store.schemas import (
    InventoryResponse,
    PurchaseRequest,
    PurchaseResponse,
    PurchasesResponse,
    StoreItemsResponse,
    UseItemRequest,
    UseItemResponse,
)
from app.modules.store.services import StoreService

router = APIRouter(prefix="/store", tags=["Store"])

ItemId = Annotated[uuid.UUID, Path(alias="itemId")]
IdempotencyKey = Annotated[uuid.UUID, Header(alias="Idempotency-Key")]


@router.get(
    "/items",
    response_model=StoreItemsResponse,
    summary="Consultar catálogo",
    operation_id="listStoreItems",
)
def list_store_items(user: CurrentUser, session: SessionDep) -> StoreItemsResponse:
    return StoreService(session).list_items()


@router.get(
    "/purchases",
    response_model=PurchasesResponse,
    summary="Consultar historial de compras",
    operation_id="listStorePurchases",
)
def list_store_purchases(user: CurrentUser, session: SessionDep) -> PurchasesResponse:
    return StoreService(session).list_purchases(user)


@router.post(
    "/purchases",
    response_model=PurchaseResponse,
    summary="Comprar artículo",
    description=(
        "Requiere `Idempotency-Key`. Si las gemas no alcanzan responde "
        "`422 INSUFFICIENT_GEMS` y no descuenta nada."
    ),
    operation_id="purchaseStoreItem",
)
def purchase_store_item(
    payload: PurchaseRequest,
    idempotency_key: IdempotencyKey,
    user: CurrentUser,
    session: SessionDep,
) -> PurchaseResponse:
    return StoreService(session).purchase(user, payload, idempotency_key)


@router.get(
    "/inventory",
    response_model=InventoryResponse,
    summary="Consultar inventario",
    operation_id="getInventory",
)
def get_inventory(user: CurrentUser, session: SessionDep) -> InventoryResponse:
    return StoreService(session).get_inventory(user)


@router.post(
    "/inventory/{itemId}/use",
    response_model=UseItemResponse,
    summary="Usar artículo del inventario",
    description=(
        "Requiere `Idempotency-Key`. Descuenta la cantidad del inventario y "
        "registra el uso con el efecto del artículo."
    ),
    operation_id="useInventoryItem",
)
def use_inventory_item(
    item_id: ItemId,
    payload: UseItemRequest,
    idempotency_key: IdempotencyKey,
    user: CurrentUser,
    session: SessionDep,
) -> UseItemResponse:
    return StoreService(session).use_item(user, item_id, payload, idempotency_key)
