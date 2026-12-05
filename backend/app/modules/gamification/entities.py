"""Entidades de la billetera, el libro mayor y la racha."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer
from sqlalchemy import Uuid as SAUuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, enum_type


class WalletTransactionType(StrEnum):
    """Motivos por los que cambia el saldo del usuario."""

    TASK_REWARD = "task_reward"
    STUDY_REWARD = "study_reward"
    LESSON_REWARD = "lesson_reward"
    QUIZ_REWARD = "quiz_reward"
    PURCHASE = "purchase"
    ADMIN_ADJUSTMENT = "admin_adjustment"
    WELCOME_BONUS = "welcome_bonus"


class Wallet(Base, TimestampMixin):
    """Saldo vigente de XP y gemas.

    El saldo se actualiza en la misma transacción que inserta el movimiento en
    `wallet_transactions`, para que el libro mayor y el total nunca se separen.
    """

    __tablename__ = "wallets"
    __table_args__ = (
        CheckConstraint("xp >= 0", name="xp_no_negativo"),
        CheckConstraint("gems >= 0", name="gems_no_negativas"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        SAUuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    xp: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    gems: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")


class WalletTransaction(Base):
    """Movimiento del libro mayor; solo se inserta, nunca se actualiza."""

    __tablename__ = "wallet_transactions"
    __table_args__ = (
        Index("ix_wallet_transactions_user_created_id", "user_id", "created_at", "id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(SAUuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    type: Mapped[WalletTransactionType] = mapped_column(
        enum_type(WalletTransactionType, "wallet_transaction_type", 30),
        nullable=False,
    )
    xp: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    gems: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    reference_id: Mapped[uuid.UUID | None] = mapped_column(SAUuid)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class Streak(Base):
    """Racha de días consecutivos con actividad de estudio."""

    __tablename__ = "streaks"

    user_id: Mapped[uuid.UUID] = mapped_column(
        SAUuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    current: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    longest: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    last_active_date: Mapped[date | None] = mapped_column(Date)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
