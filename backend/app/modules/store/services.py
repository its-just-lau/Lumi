"""Reglas de negocio de la tienda, el inventario y las compras."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.modules.auth.entities import User
from app.modules.gamification.entities import WalletTransactionType
from app.modules.gamification.repositories import WalletRepository
from app.modules.store.repositories import (
    InventoryRepository,
    InventoryUseRepository,
    PurchaseRepository,
    StoreItemRepository,
)
from app.modules.store.schemas import (
    InventoryItemOut,
    InventoryResponse,
    InventoryUseOut,
    PurchaseOut,
    PurchaseRequest,
    PurchaseResponse,
    PurchasesResponse,
    StoreItemOut,
    StoreItemsResponse,
    UseItemRequest,
    UseItemResponse,
)
from app.shared.idempotency import IdempotencyService
from app.shared.rewards import WalletOut


def _not_found() -> ApiError:
    return ApiError(404, "NOT_FOUND")


def _wallet_out(wallet: Any) -> WalletOut:
    if wallet is None:
        return WalletOut(xp=0, gems=0)
    return WalletOut(xp=wallet.xp, gems=wallet.gems)


class StoreService:
    """Catálogo, inventario, compras y uso de artículos."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.items = StoreItemRepository(session)
        self.inventory = InventoryRepository(session)
        self.purchases = PurchaseRepository(session)
        self.uses = InventoryUseRepository(session)
        self.wallets = WalletRepository(session)
        self.idempotency = IdempotencyService(session)

    def list_items(self) -> StoreItemsResponse:
        return StoreItemsResponse(
            items=[StoreItemOut.model_validate(item) for item in self.items.list_active()]
        )

    def get_inventory(self, user: User) -> InventoryResponse:
        return InventoryResponse(
            items=[
                InventoryItemOut(item_id=item_id, code=code, quantity=quantity)
                for item_id, code, quantity in self.inventory.list_for_user_with_code(user.id)
            ]
        )

    def list_purchases(self, user: User) -> PurchasesResponse:
        return PurchasesResponse(
            items=[
                PurchaseOut.model_validate(purchase)
                for purchase in self.purchases.list_for_user(user.id)
            ]
        )

    def purchase(
        self,
        user: User,
        payload: PurchaseRequest,
        idempotency_key: uuid.UUID,
    ) -> PurchaseResponse:
        body = payload.model_dump(mode="json", by_alias=True)
        stored = self.idempotency.run(
            user_id=user.id,
            key=idempotency_key,
            scope="store.purchases",
            payload=body,
            status_code=200,
            action=lambda: self._purchase_action(user, payload),
        )
        return PurchaseResponse.model_validate(stored.body)

    def _purchase_action(self, user: User, payload: PurchaseRequest) -> dict[str, Any]:
        item = self.items.get_active(payload.item_id)
        if item is None:
            raise _not_found()

        required = item.price_gems * payload.quantity
        wallet = self.wallets.ensure(user.id)
        available = wallet.gems
        if required > available:
            raise ApiError(
                422,
                "INSUFFICIENT_GEMS",
                details={"required": required, "available": available},
            )

        wallet.gems -= required

        purchase = self.purchases.create(
            user_id=user.id,
            item_id=item.id,
            quantity=payload.quantity,
            unit_price_gems=item.price_gems,
        )
        self.session.flush()

        inventory = self.inventory.add(user.id, item.id, payload.quantity)
        self.wallets.add_transaction(
            user_id=user.id,
            transaction_type=WalletTransactionType.PURCHASE,
            gems=-required,
            reference_id=purchase.id,
        )
        self.session.flush()

        return {
            "purchase": PurchaseOut.model_validate(purchase).model_dump(mode="json", by_alias=True),
            "wallet": _wallet_out(wallet).model_dump(mode="json", by_alias=True),
            "inventory": InventoryItemOut(
                item_id=inventory.item_id, code=item.code, quantity=inventory.quantity
            ).model_dump(mode="json", by_alias=True),
        }

    def use_item(
        self,
        user: User,
        item_id: uuid.UUID,
        payload: UseItemRequest,
        idempotency_key: uuid.UUID,
    ) -> UseItemResponse:
        body = payload.model_dump(mode="json", by_alias=True)
        stored = self.idempotency.run(
            user_id=user.id,
            key=idempotency_key,
            scope=f"store.use:{item_id}",
            payload=body,
            status_code=200,
            action=lambda: self._use_action(user, item_id, payload),
        )
        return UseItemResponse.model_validate(stored.body)

    def _use_action(
        self,
        user: User,
        item_id: uuid.UUID,
        payload: UseItemRequest,
    ) -> dict[str, Any]:
        item = self.items.get(item_id)
        if item is None:
            raise _not_found()

        inventory = self.inventory.get(user.id, item_id, for_update=True)
        available = inventory.quantity if inventory is not None else 0
        if available < payload.quantity:
            raise ApiError(
                422,
                "VALIDATION_ERROR",
                details={
                    "errors": [
                        {
                            "field": "quantity",
                            "message": (
                                "No tienes suficientes unidades de este artículo "
                                f"(disponibles: {available})."
                            ),
                        }
                    ]
                },
            )

        assert inventory is not None
        inventory.quantity -= payload.quantity
        activity_date = payload.context.activity_date if payload.context else None
        use = self.uses.create(
            user_id=user.id,
            item_id=item_id,
            quantity=payload.quantity,
            activity_date=activity_date,
        )
        self.session.flush()

        return {
            "use": InventoryUseOut.model_validate(use).model_dump(mode="json", by_alias=True),
            "inventory": InventoryItemOut(
                item_id=inventory.item_id, code=item.code, quantity=inventory.quantity
            ).model_dump(mode="json", by_alias=True),
            "effect": {"type": item.type.value, **item.effects},
        }
