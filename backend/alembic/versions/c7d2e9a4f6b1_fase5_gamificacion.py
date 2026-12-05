"""Fase 5: billetera, libro mayor, racha, inventario y compras.

Crea las tablas de gamificación y tienda. Los catálogos de logros y artículos
ya existían desde el esquema inicial; aquí solo se agrega el estado por usuario.

Revision ID: c7d2e9a4f6b1
Revises: b1f4c7d2e9a3
Create Date: 2026-12-03 00:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c7d2e9a4f6b1"
down_revision: str | Sequence[str] | None = "b1f4c7d2e9a3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WALLET_TRANSACTION_TYPE = sa.Enum(
    "task_reward",
    "study_reward",
    "purchase",
    "admin_adjustment",
    "welcome_bonus",
    name="wallet_transaction_type",
    native_enum=False,
    create_constraint=True,
    length=30,
)


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "wallets",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("xp", sa.Integer(), server_default="0", nullable=False),
        sa.Column("gems", sa.Integer(), server_default="0", nullable=False),
        *_timestamps(),
        sa.CheckConstraint("xp >= 0", name=op.f("ck_wallets_xp_no_negativo")),
        sa.CheckConstraint("gems >= 0", name=op.f("ck_wallets_gems_no_negativas")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_wallets_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_wallets")),
    )

    op.create_table(
        "wallet_transactions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("type", WALLET_TRANSACTION_TYPE, nullable=False),
        sa.Column("xp", sa.Integer(), server_default="0", nullable=False),
        sa.Column("gems", sa.Integer(), server_default="0", nullable=False),
        sa.Column("reference_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_wallet_transactions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_wallet_transactions")),
    )
    op.create_index(
        op.f("ix_wallet_transactions_user_id"),
        "wallet_transactions",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_wallet_transactions_user_created_id",
        "wallet_transactions",
        ["user_id", "created_at", "id"],
        unique=False,
    )

    op.create_table(
        "streaks",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("current", sa.Integer(), server_default="0", nullable=False),
        sa.Column("longest", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_active_date", sa.Date(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_streaks_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_streaks")),
    )

    op.create_table(
        "store_inventory",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Integer(), server_default="0", nullable=False),
        *_timestamps(),
        sa.CheckConstraint("quantity >= 0", name=op.f("ck_store_inventory_cantidad_no_negativa")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_store_inventory_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["store_items.id"],
            name=op.f("fk_store_inventory_item_id_store_items"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "item_id", name=op.f("pk_store_inventory")),
    )

    op.create_table(
        "store_purchases",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price_gems", sa.Integer(), nullable=False),
        sa.Column("total_gems", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_store_purchases_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["store_items.id"],
            name=op.f("fk_store_purchases_item_id_store_items"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_store_purchases")),
    )
    op.create_index(
        op.f("ix_store_purchases_user_id"),
        "store_purchases",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_store_purchases_item_id"),
        "store_purchases",
        ["item_id"],
        unique=False,
    )

    op.create_table(
        "inventory_uses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("activity_date", sa.Date(), nullable=True),
        sa.Column(
            "used_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_inventory_uses_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["store_items.id"],
            name=op.f("fk_inventory_uses_item_id_store_items"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_inventory_uses")),
    )
    op.create_index(
        op.f("ix_inventory_uses_user_id"),
        "inventory_uses",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_inventory_uses_item_id"),
        "inventory_uses",
        ["item_id"],
        unique=False,
    )

    # Las cuentas creadas antes de la Fase 5 necesitan una billetera en cero.
    op.execute(
        "INSERT INTO wallets (user_id, xp, gems) SELECT id, 0, 0 FROM users "
        "ON CONFLICT (user_id) DO NOTHING"
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_inventory_uses_item_id"), table_name="inventory_uses")
    op.drop_index(op.f("ix_inventory_uses_user_id"), table_name="inventory_uses")
    op.drop_table("inventory_uses")

    op.drop_index(op.f("ix_store_purchases_item_id"), table_name="store_purchases")
    op.drop_index(op.f("ix_store_purchases_user_id"), table_name="store_purchases")
    op.drop_table("store_purchases")

    op.drop_table("store_inventory")

    op.drop_table("streaks")

    op.drop_index(
        "ix_wallet_transactions_user_created_id",
        table_name="wallet_transactions",
    )
    op.drop_index(
        op.f("ix_wallet_transactions_user_id"),
        table_name="wallet_transactions",
    )
    op.drop_table("wallet_transactions")

    op.drop_table("wallets")
