"""Acceso a datos de la billetera, la racha y el progreso."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session

from app.modules.achievements.entities import Achievement, UserAchievement
from app.modules.gamification.entities import (
    Streak,
    Wallet,
    WalletTransaction,
    WalletTransactionType,
)
from app.modules.learning.entities import LessonProgress, QuizAttempt
from app.modules.materials.entities import Material
from app.modules.study.entities import StudySession
from app.modules.tasks.entities import Task, TaskStatus
from app.shared.pagination import Cursor, decode_cursor, encode_cursor


class WalletRepository:
    """Saldo y libro mayor del usuario."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, user_id: uuid.UUID, *, for_update: bool = False) -> Wallet | None:
        statement = select(Wallet).where(Wallet.user_id == user_id)
        if for_update:
            statement = statement.with_for_update()
        return self.session.scalar(statement)

    def ensure(self, user_id: uuid.UUID) -> Wallet:
        """Devuelve la billetera y la crea si la cuenta es anterior a la Fase 5."""
        wallet = self.get(user_id, for_update=True)
        if wallet is None:
            wallet = self.create(user_id)
        return wallet

    def create(self, user_id: uuid.UUID) -> Wallet:
        wallet = Wallet(user_id=user_id, xp=0, gems=0)
        self.session.add(wallet)
        self.session.flush()
        return wallet

    def add_transaction(
        self,
        *,
        user_id: uuid.UUID,
        transaction_type: WalletTransactionType,
        xp: int = 0,
        gems: int = 0,
        reference_id: uuid.UUID | None = None,
        created_at: datetime | None = None,
    ) -> WalletTransaction:
        transaction = WalletTransaction(
            user_id=user_id,
            type=transaction_type,
            xp=xp,
            gems=gems,
            reference_id=reference_id,
            **({"created_at": created_at} if created_at is not None else {}),
        )
        self.session.add(transaction)
        return transaction

    def transactions(
        self,
        user_id: uuid.UUID,
        *,
        cursor: str | None,
        limit: int,
    ) -> tuple[list[WalletTransaction], str | None, bool]:
        decoded = (
            decode_cursor(cursor, user_id=user_id, collection="wallet-transactions")
            if cursor
            else None
        )
        statement: Select[object] = select(WalletTransaction).where(
            WalletTransaction.user_id == user_id
        )
        if decoded is not None:
            statement = statement.where(
                or_(
                    WalletTransaction.created_at < decoded.updated_at,
                    and_(
                        WalletTransaction.created_at == decoded.updated_at,
                        WalletTransaction.id < decoded.id,
                    ),
                )
            )
        rows = list(
            self.session.scalars(
                statement.order_by(
                    WalletTransaction.created_at.desc(),
                    WalletTransaction.id.desc(),
                ).limit(limit + 1)
            )
        )
        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor = None
        if has_more and items:
            last = items[-1]
            next_cursor = encode_cursor(
                user_id=user_id,
                collection="wallet-transactions",
                cursor=Cursor(updated_at=last.created_at, id=last.id),
            )
        return items, next_cursor, has_more

    def awarded_since(self, user_id: uuid.UUID, since: datetime) -> tuple[int, int]:
        """XP y gemas positivas otorgadas desde un instante."""
        row = self.session.execute(
            select(
                func.coalesce(func.sum(WalletTransaction.xp), 0),
                func.coalesce(func.sum(WalletTransaction.gems), 0),
            ).where(
                WalletTransaction.user_id == user_id,
                WalletTransaction.created_at >= since,
                WalletTransaction.type == WalletTransactionType.STUDY_REWARD,
            )
        ).one()
        return int(row[0]), int(row[1])


class StreakRepository:
    """Racha persistida del usuario."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, user_id: uuid.UUID) -> Streak | None:
        return self.session.scalar(select(Streak).where(Streak.user_id == user_id))

    def save(
        self,
        user_id: uuid.UUID,
        *,
        current: int,
        longest: int,
        last_active_date: date | None,
        updated_at: datetime,
    ) -> Streak:
        streak = self.get(user_id)
        if streak is None:
            streak = Streak(user_id=user_id)
            self.session.add(streak)
        streak.current = current
        streak.longest = longest
        streak.last_active_date = last_active_date
        streak.updated_at = updated_at
        self.session.flush()
        return streak


class ProgressRepository:
    """Consultas agregadas para el progreso y los logros."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def active_sessions(self, user_id: uuid.UUID) -> list[StudySession]:
        return list(
            self.session.scalars(
                select(StudySession).where(
                    StudySession.user_id == user_id,
                    StudySession.deleted_at.is_(None),
                )
            )
        )

    def sessions_since(self, user_id: uuid.UUID, since: datetime) -> list[StudySession]:
        return list(
            self.session.scalars(
                select(StudySession).where(
                    StudySession.user_id == user_id,
                    StudySession.deleted_at.is_(None),
                    StudySession.started_at >= since,
                )
            )
        )

    def total_study_minutes(self, user_id: uuid.UUID) -> int:
        value = self.session.scalar(
            select(func.coalesce(func.sum(StudySession.duration_minutes), 0)).where(
                StudySession.user_id == user_id,
                StudySession.deleted_at.is_(None),
            )
        )
        return int(value or 0)

    def completed_tasks(self, user_id: uuid.UUID) -> int:
        value = self.session.scalar(
            select(func.count())
            .select_from(Task)
            .where(
                Task.user_id == user_id,
                Task.deleted_at.is_(None),
                Task.status == TaskStatus.COMPLETED,
            )
        )
        return int(value or 0)

    def overlapping_session(
        self,
        user_id: uuid.UUID,
        *,
        session_id: uuid.UUID,
        started_at: datetime,
        ended_at: datetime,
    ) -> bool:
        """Indica si otra sesión vigente se cruza con el intervalo dado."""
        found = self.session.scalar(
            select(StudySession.id).where(
                StudySession.user_id == user_id,
                StudySession.deleted_at.is_(None),
                StudySession.id != session_id,
                StudySession.started_at < ended_at,
                StudySession.ended_at > started_at,
            )
        )
        return found is not None

    def transactions_since(self, user_id: uuid.UUID, since: datetime) -> list[WalletTransaction]:
        return list(
            self.session.scalars(
                select(WalletTransaction).where(
                    WalletTransaction.user_id == user_id,
                    WalletTransaction.created_at >= since,
                )
            )
        )

    def materials_count(self, user_id: uuid.UUID) -> int:
        value = self.session.scalar(
            select(func.count())
            .select_from(Material)
            .where(Material.user_id == user_id, Material.deleted_at.is_(None))
        )
        return int(value or 0)

    def completed_lessons(self, user_id: uuid.UUID) -> int:
        value = self.session.scalar(
            select(func.count())
            .select_from(LessonProgress)
            .where(
                LessonProgress.user_id == user_id,
                LessonProgress.completed_at.is_not(None),
            )
        )
        return int(value or 0)

    def passed_quizzes(self, user_id: uuid.UUID) -> int:
        value = self.session.scalar(
            select(func.count(func.distinct(QuizAttempt.quiz_id))).where(
                QuizAttempt.user_id == user_id,
                QuizAttempt.passed.is_(True),
            )
        )
        return int(value or 0)

    def perfect_quizzes(self, user_id: uuid.UUID) -> int:
        value = self.session.scalar(
            select(func.count(func.distinct(QuizAttempt.quiz_id))).where(
                QuizAttempt.user_id == user_id,
                QuizAttempt.perfect.is_(True),
            )
        )
        return int(value or 0)


class AchievementRepository:
    """Catálogo de logros y desbloqueos del usuario."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def catalog(self) -> list[Achievement]:
        return list(self.session.scalars(select(Achievement).order_by(Achievement.target)))

    def unlocked(self, user_id: uuid.UUID) -> dict[uuid.UUID, UserAchievement]:
        rows = self.session.scalars(
            select(UserAchievement).where(UserAchievement.user_id == user_id)
        )
        return {row.achievement_id: row for row in rows}

    def save_unlock(
        self,
        user_id: uuid.UUID,
        achievement_id: uuid.UUID,
        unlocked_at: datetime,
    ) -> None:
        self.session.add(
            UserAchievement(
                user_id=user_id,
                achievement_id=achievement_id,
                unlocked_at=unlocked_at,
            )
        )


__all__ = [
    "AchievementRepository",
    "ProgressRepository",
    "StreakRepository",
    "WalletRepository",
]
