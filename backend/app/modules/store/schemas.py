"""Esquemas de la tienda, el inventario y las compras."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from pydantic import Field

from app.core.schemas import CamelModel, CamelResponse, Instant
from app.modules.store.entities import StoreItemType
from app.shared.rewards import WalletOut


class StoreItemOut(CamelResponse):
    """Artículo del catálogo."""

    id: uuid.UUID
    code: str
    name: str
    description: str | None = None
    price_gems: int = Field(ge=0)
    type: StoreItemType
    effects: dict[str, Any] = Field(default_factory=dict)


class StoreItemsResponse(CamelResponse):
    """Respuesta de `GET /store/items`."""

    items: list[StoreItemOut]


class InventoryItemOut(CamelResponse):
    """Cantidad poseída de un artículo.

    `code` permite a la app reconocer el artículo sin depender de su UUID
    (por ejemplo, para los avatares que no se venden en la tienda).
    """

    item_id: uuid.UUID
    code: str
    quantity: int = Field(ge=0)


class InventoryResponse(CamelResponse):
    """Respuesta de `GET /store/inventory`."""

    items: list[InventoryItemOut]


class PurchaseRequest(CamelModel):
    """Cuerpo de `POST /store/purchases`."""

    item_id: uuid.UUID
    quantity: int = Field(ge=1, le=100)


class PurchaseOut(CamelResponse):
    """Compra registrada."""

    id: uuid.UUID
    item_id: uuid.UUID
    quantity: int
    unit_price_gems: int
    total_gems: int
    created_at: Instant


class PurchaseResponse(CamelResponse):
    """Respuesta de `POST /store/purchases`."""

    purchase: PurchaseOut
    wallet: WalletOut
    inventory: InventoryItemOut


class PurchasesResponse(CamelResponse):
    """Respuesta de `GET /store/purchases`."""

    items: list[PurchaseOut]


class UseItemContext(CamelModel):
    """Contexto opcional del uso (por ejemplo, el día que se congela)."""

    activity_date: date | None = None


class UseItemRequest(CamelModel):
    """Cuerpo de `POST /store/inventory/{itemId}/use`."""

    quantity: int = Field(ge=1, le=100)
    context: UseItemContext | None = None


class InventoryUseOut(CamelResponse):
    """Uso registrado de un artículo."""

    id: uuid.UUID
    item_id: uuid.UUID
    quantity: int
    used_at: Instant


class UseItemResponse(CamelResponse):
    """Respuesta de `POST /store/inventory/{itemId}/use`."""

    use: InventoryUseOut
    inventory: InventoryItemOut
    effect: dict[str, Any] = Field(default_factory=dict)
