"""Fase 9: avatares de perfil y catálogo de la tienda.

Revision ID: c8e4a6b2d9f1
Revises: b7d9f3a2c5e8
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c8e4a6b2d9f1"
down_revision: str | Sequence[str] | None = "b7d9f3a2c5e8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AVATARS = (
    ("11111111-1111-4111-8111-000000000101", "Lumi de fiesta", "avatar_fiesta"),
    ("11111111-1111-4111-8111-000000000102", "Lumi con lentes de sol", "avatar_lentes_sol"),
    ("11111111-1111-4111-8111-000000000103", "Lumi con audífonos", "avatar_audifonos"),
    ("11111111-1111-4111-8111-000000000104", "Lumi con gorro", "avatar_gorro"),
    ("11111111-1111-4111-8111-000000000105", "Lumi detective", "avatar_detective"),
    ("11111111-1111-4111-8111-000000000106", "Lumi con gorra", "avatar_gorra"),
    ("11111111-1111-4111-8111-000000000107", "Lumi con moño", "avatar_mono"),
    ("11111111-1111-4111-8111-000000000108", "Lumi pirata", "avatar_pirata"),
    ("11111111-1111-4111-8111-000000000109", "Lumi con lentes redondos", "avatar_lentes_redondos"),
    ("11111111-1111-4111-8111-000000000100", "Lumi", "avatar_default"),
    ("11111111-1111-4111-8111-000000000110", "Lumi de primeros pasos", "avatar_primeros_pasos"),
)


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "avatar_id",
            sa.String(length=60),
            server_default="avatar_default",
            nullable=False,
        ),
    )
    connection = op.get_bind()
    for item_id, name, code in AVATARS:
        connection.execute(
            sa.text(
                """
                INSERT INTO store_items
                    (id, code, name, price_gems, type, effects, active)
                VALUES
                    (:id, :code, :name, :price, 'avatar', '{}'::json, :active)
                ON CONFLICT (code) DO NOTHING
                """
            ),
            {
                "id": item_id,
                "code": code,
                "name": name,
                "price": 5 if code not in {"avatar_default", "avatar_primeros_pasos"} else 0,
                "active": code not in {"avatar_default", "avatar_primeros_pasos"},
            },
        )


def downgrade() -> None:
    # Los artículos pueden tener compras o inventario; no se eliminan durante
    # un downgrade para no romper las referencias históricas.
    op.drop_column("users", "avatar_id")
