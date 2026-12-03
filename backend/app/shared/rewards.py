"""Esquemas de recompensas compartidos por tareas y sesiones de estudio.

En la Fase 4 las respuestas devuelven `rewardResult: null`; la Fase 5 calculará
el premio y reutilizará estos esquemas.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.core.schemas import CamelResponse

RewardReason = Literal[
    "ALREADY_REWARDED",
    "OUTSIDE_OFFLINE_WINDOW",
    "DAILY_LIMIT_REACHED",
    "NOT_ELIGIBLE",
    "SESSION_TOO_SHORT",
    "SESSION_INCOMPLETE",
    "SESSION_OVERLAP",
]


class WalletOut(CamelResponse):
    """Esquema `Wallet` del contrato."""

    xp: int = 0
    gems: int = 0


class StreakOut(CamelResponse):
    """Esquema `Streak` del contrato."""

    current: int = 0
    longest: int = 0


class RewardResultOut(CamelResponse):
    """Esquema `RewardResult` del contrato."""

    status: Literal["confirmed", "not_granted"]
    reason: RewardReason | None = None
    xp_awarded: int = Field(default=0, ge=0)
    gems_awarded: int = Field(default=0, ge=0)
    wallet: WalletOut | None = None
    streak: StreakOut | None = None
