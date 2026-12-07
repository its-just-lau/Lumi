"""Acceso a datos del catálogo, el inventario y las compras."""

from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.store.entities import Inventory, InventoryUse, Purchase, StoreItem


class StoreItemRepository:
    """Catálogo de artículos."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def list_active(self) -> list[StoreItem]:
        return list(
            self.session.scalars(
                select(StoreItem)
                .where(StoreItem.active.is_(True))
                .order_by(StoreItem.price_gems, StoreItem.name)
            )
        )

    def get_active(self, item_id: uuid.UUID) -> StoreItem | None:
        return self.session.scalar(
            select(StoreItem).where(
                StoreItem.id == item_id,
                StoreItem.active.is_(True),
            )
        )

    def get(self, item_id: uuid.UUID) -> StoreItem | None:
        return self.session.get(StoreItem, item_id)


class InventoryRepository:
    """Inventario del usuario."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(
        self,
        user_id: uuid.UUID,
        item_id: uuid.UUID,
        *,
        for_update: bool = False,
    ) -> Inventory | None:
        statement = select(Inventory).where(
            Inventory.user_id == user_id,
            Inventory.item_id == item_id,
        )
        if for_update:
            statement = statement.with_for_update()
        return self.session.scalar(statement)

    def list_for_user(self, user_id: uuid.UUID) -> list[Inventory]:
        return list(
            self.session.scalars(
                select(Inventory)
                .where(Inventory.user_id == user_id, Inventory.quantity > 0)
                .order_by(Inventory.item_id)
            )
        )

    def list_for_user_with_code(self, user_id: uuid.UUID) -> list[tuple[uuid.UUID, str, int]]:
        """Inventario con el código estable del artículo, ordenado por código."""
        rows = self.session.execute(
            select(Inventory.item_id, StoreItem.code, Inventory.quantity)
            .join(StoreItem, StoreItem.id == Inventory.item_id)
            .where(Inventory.user_id == user_id, Inventory.quantity > 0)
            .order_by(StoreItem.code)
        )
        return [(row[0], row[1], row[2]) for row in rows]

    def add(
        self,
        user_id: uuid.UUID,
        item_id: uuid.UUID,
        quantity: int,
    ) -> Inventory:
        inventory = self.get(user_id, item_id, for_update=True)
        if inventory is None:
            inventory = Inventory(user_id=user_id, item_id=item_id, quantity=quantity)
            self.session.add(inventory)
        else:
            inventory.quantity += quantity
        return inventory


class PurchaseRepository:
    """Historial de compras."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        user_id: uuid.UUID,
        item_id: uuid.UUID,
        quantity: int,
        unit_price_gems: int,
    ) -> Purchase:
        purchase = Purchase(
            user_id=user_id,
            item_id=item_id,
            quantity=quantity,
            unit_price_gems=unit_price_gems,
            total_gems=unit_price_gems * quantity,
        )
        self.session.add(purchase)
        return purchase

    def list_for_user(self, user_id: uuid.UUID, limit: int = 100) -> list[Purchase]:
        return list(
            self.session.scalars(
                select(Purchase)
                .where(Purchase.user_id == user_id)
                .order_by(Purchase.created_at.desc())
                .limit(limit)
            )
        )


class InventoryUseRepository:
    """Registro de artículos usados."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        user_id: uuid.UUID,
        item_id: uuid.UUID,
        quantity: int,
        activity_date: date | None,
    ) -> InventoryUse:
        use = InventoryUse(
            user_id=user_id,
            item_id=item_id,
            quantity=quantity,
            activity_date=activity_date,
        )
        self.session.add(use)
        return use
