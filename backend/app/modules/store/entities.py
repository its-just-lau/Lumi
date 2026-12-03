"""Entidades del catálogo de la tienda."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from enum import StrEnum

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy import Uuid as SAUuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, enum_type


class StoreItemType(StrEnum):
    """Tipos de artículo que admite el contrato."""

    AVATAR = "avatar"
    THEME = "theme"
    BOOST = "boost"
    STREAK_FREEZE = "streak_freeze"
    COSMETIC = "cosmetic"


class StoreItem(Base, TimestampMixin):
    """Artículo del catálogo de la tienda.

    `code` es un identificador estable para que el script de semilla pueda
    actualizar el catálogo sin duplicarlo entre ejecuciones.
    """

    __tablename__ = "store_items"

    id: Mapped[uuid.UUID] = mapped_column(SAUuid, primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(60), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    price_gems: Mapped[int] = mapped_column(Integer, nullable=False)
    type: Mapped[StoreItemType] = mapped_column(
        enum_type(StoreItemType, "store_item_type", 20), nullable=False
    )
    effects: Mapped[dict[str, object]] = mapped_column(
        JSON, nullable=False, default=dict, server_default=text("'{}'::json")
    )
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )


class Inventory(Base, TimestampMixin):
    """Cantidad de cada artículo que posee el usuario."""

    __tablename__ = "store_inventory"
    __table_args__ = (CheckConstraint("quantity >= 0", name="cantidad_no_negativa"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        SAUuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        SAUuid, ForeignKey("store_items.id", ondelete="CASCADE"), primary_key=True
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")


class Purchase(Base):
    """Compra registrada; conserva el precio unitario del momento."""

    __tablename__ = "store_purchases"

    id: Mapped[uuid.UUID] = mapped_column(SAUuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("store_items.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price_gems: Mapped[int] = mapped_column(Integer, nullable=False)
    total_gems: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class InventoryUse(Base):
    """Uso de un artículo del inventario (boost, congelador, cosmético...)."""

    __tablename__ = "inventory_uses"

    id: Mapped[uuid.UUID] = mapped_column(SAUuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("store_items.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    activity_date: Mapped[date | None] = mapped_column(Date)
    used_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
