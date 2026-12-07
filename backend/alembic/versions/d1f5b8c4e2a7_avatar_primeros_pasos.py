"""Fase 9: el avatar de regalo pasa a llamarse «primeros pasos».

Revision ID: d1f5b8c4e2a7
Revises: c8e4a6b2d9f1

La migración de avatares pudo aplicarse en una base con el código anterior
(`avatar_regalo`). Este paso lo renombra sin tocar el UUID, de modo que las
compras y el inventario ya entregados siguen apuntando al mismo artículo.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d1f5b8c4e2a7"
down_revision: str | Sequence[str] | None = "c8e4a6b2d9f1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE store_items
            SET code = 'avatar_primeros_pasos',
                name = 'Lumi de primeros pasos'
            WHERE code = 'avatar_regalo'
              AND NOT EXISTS (
                  SELECT 1
                  FROM store_items
                  WHERE code = 'avatar_primeros_pasos'
              )
            """
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE store_items
            SET code = 'avatar_regalo',
                name = 'Avatar de regalo'
            WHERE code = 'avatar_primeros_pasos'
              AND NOT EXISTS (
                  SELECT 1
                  FROM store_items
                  WHERE code = 'avatar_regalo'
              )
            """
        )
    )
