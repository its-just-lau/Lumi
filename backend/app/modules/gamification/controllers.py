"""Rutas de billetera, progreso, racha y logros."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.modules.auth.dependencies import CurrentUser, SessionDep
from app.modules.gamification.schemas import (
    AchievementPage,
    ProgressSummary,
    StreakResponse,
    WalletTransactionPage,
    WeeklyProgress,
)
from app.modules.gamification.services import ProgressService, RewardService, WalletService
from app.shared.rewards import WalletOut

router = APIRouter(tags=["Progress"])

Cursor = Annotated[str | None, Query()]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.get(
    "/wallet",
    response_model=WalletOut,
    summary="Consultar saldo",
    operation_id="getWallet",
)
def get_wallet(user: CurrentUser, session: SessionDep) -> WalletOut:
    return WalletService(session).get(user)


@router.get(
    "/wallet/transactions",
    response_model=WalletTransactionPage,
    summary="Consultar movimientos",
    description=(
        "Libro mayor paginado, del más reciente al más antiguo. Incluye premios "
        "de tareas, sesiones de estudio y compras de la tienda."
    ),
    operation_id="listWalletTransactions",
)
def list_wallet_transactions(
    user: CurrentUser,
    session: SessionDep,
    cursor: Cursor = None,
    limit: Limit = 50,
) -> WalletTransactionPage:
    return WalletService(session).transactions(user, cursor=cursor, limit=limit)


@router.get(
    "/progress",
    response_model=ProgressSummary,
    summary="Consultar progreso general",
    operation_id="getProgress",
)
def get_progress(user: CurrentUser, session: SessionDep) -> ProgressSummary:
    return ProgressService(session).summary(user)


@router.get(
    "/progress/weekly",
    response_model=WeeklyProgress,
    summary="Consultar actividad semanal",
    description=(
        "Ventana móvil de 7 días hasta hoy en la zona horaria del usuario. "
        "`goalMinutes` es la meta diaria de las preferencias por 7."
    ),
    operation_id="getWeeklyProgress",
)
def get_weekly_progress(user: CurrentUser, session: SessionDep) -> WeeklyProgress:
    return ProgressService(session).weekly(user)


@router.get(
    "/progress/streak",
    response_model=StreakResponse,
    summary="Consultar racha",
    operation_id="getStreak",
)
def get_streak(user: CurrentUser, session: SessionDep) -> StreakResponse:
    return RewardService(session).streak(user)


@router.get(
    "/progress/achievements",
    response_model=AchievementPage,
    summary="Consultar logros",
    description=(
        "Catálogo completo con el avance del usuario. Los logros de materiales, "
        "lecciones y cuestionarios se desbloquean en la Fase 6."
    ),
    operation_id="getAchievements",
)
def get_achievements(user: CurrentUser, session: SessionDep) -> AchievementPage:
    return RewardService(session).achievements(user)
