"""Reglas de negocio de recompensas, billetera, racha, progreso y logros."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.auth.entities import User
from app.modules.gamification.entities import WalletTransactionType
from app.modules.gamification.repositories import (
    AchievementRepository,
    ProgressRepository,
    StreakRepository,
    WalletRepository,
)
from app.modules.gamification.rewards import (
    DAILY_GEMS_CAP,
    DAILY_XP_CAP,
    MIN_SESSION_MINUTES,
    QUIZ_PERFECT_GEMS,
    QUIZ_PERFECT_XP,
    Reward,
    compute_streak,
    lesson_reward,
    level_for,
    local_date,
    quiz_reward,
    session_reward,
    task_reward,
    user_zone,
)
from app.modules.gamification.schemas import (
    AchievementOut,
    AchievementPage,
    AchievementProgress,
    ProgressSummary,
    StreakResponse,
    WalletTransactionOut,
    WalletTransactionPage,
    WeeklyDay,
    WeeklyProgress,
)
from app.modules.learning.entities import LessonProgress, QuizAttempt
from app.modules.store.entities import Inventory, StoreItem
from app.modules.study.entities import StudySession
from app.modules.tasks.entities import Task
from app.modules.users.entities import UserPreference
from app.shared.rewards import RewardReason, RewardResultOut, StreakOut, WalletOut

# Cada logro puede entregar su propio avatar. Los avatares regalados no se
# venden: viven en el inventario y no aparecen en el catálogo de la tienda.
AVATAR_POR_LOGRO: dict[str, str] = {
    "first_task": "avatar_primeros_pasos",
}


def _wallet_out(wallet: Any) -> WalletOut:
    if wallet is None:
        return WalletOut(xp=0, gems=0)
    return WalletOut(xp=wallet.xp, gems=wallet.gems)


class WalletService:
    """Consulta del saldo y de los movimientos."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.wallets = WalletRepository(session)

    def get(self, user: User) -> WalletOut:
        return _wallet_out(self.wallets.get(user.id))

    def transactions(
        self,
        user: User,
        *,
        cursor: str | None,
        limit: int,
    ) -> WalletTransactionPage:
        items, next_cursor, has_more = self.wallets.transactions(
            user.id,
            cursor=cursor,
            limit=limit,
        )
        return WalletTransactionPage(
            items=[WalletTransactionOut.model_validate(item) for item in items],
            next_cursor=next_cursor,
            has_more=has_more,
        )


class RewardService:
    """Otorga recompensas y mantiene la racha y los logros al día."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.wallets = WalletRepository(session)
        self.streaks = StreakRepository(session)
        self.progress = ProgressRepository(session)
        self.achievement_repo = AchievementRepository(session)

    # ----- Racha -----

    def _active_dates(self, user: User) -> set[date]:
        dates = {
            local_date(study_session.started_at, user.time_zone)
            for study_session in self.progress.active_sessions(user.id)
            if study_session.duration_minutes > 0
        }
        return dates

    def _recompute_streak(self, user: User, *, persist: bool = True) -> StreakOut:
        today = datetime.now(UTC).astimezone(user_zone(user.time_zone)).date()
        active_dates = self._active_dates(user)
        current, longest = compute_streak(active_dates, today)
        last_active = max(active_dates) if active_dates else None

        if persist:
            self.streaks.save(
                user.id,
                current=current,
                longest=longest,
                last_active_date=last_active,
                updated_at=datetime.now(UTC),
            )
        return StreakOut(current=current, longest=longest)

    def streak(self, user: User) -> StreakResponse:
        """Racha calculada al vuelo (no escribe en la base)."""
        streak = self._recompute_streak(user, persist=False)
        return StreakResponse(current=streak.current, longest=streak.longest)

    # ----- Resultado común -----

    def _result(
        self,
        user: User,
        *,
        status: Literal["confirmed", "not_granted"],
        reason: RewardReason | None = None,
        xp: int = 0,
        gems: int = 0,
        streak: StreakOut | None = None,
    ) -> RewardResultOut:
        return RewardResultOut(
            status=status,
            reason=reason,
            xp_awarded=xp,
            gems_awarded=gems,
            wallet=_wallet_out(self.wallets.get(user.id)),
            streak=streak or self._recompute_streak(user, persist=False),
        )

    def _grant(
        self,
        user: User,
        *,
        xp: int,
        gems: int,
        transaction_type: WalletTransactionType,
        reference_id: uuid.UUID | None,
    ) -> None:
        wallet = self.wallets.ensure(user.id)
        wallet.xp += xp
        wallet.gems += gems
        self.wallets.add_transaction(
            user_id=user.id,
            transaction_type=transaction_type,
            xp=xp,
            gems=gems,
            reference_id=reference_id,
        )
        self.session.flush()

    def _daily_awarded(self, user: User) -> tuple[int, int]:
        today = datetime.now(UTC).astimezone(user_zone(user.time_zone)).date()
        start = datetime.combine(today, time.min, tzinfo=user_zone(user.time_zone))
        return self.wallets.awarded_since(user.id, start.astimezone(UTC))

    # ----- Recompensas -----

    def award_task(self, user: User, task: Task) -> RewardResultOut:
        """Premia la primera finalización de una tarea."""
        if task.rewarded_at is not None:
            self._evaluate_achievements(user)
            return self._result(user, status="not_granted", reason="ALREADY_REWARDED")

        reward = task_reward()
        task.rewarded_at = datetime.now(UTC)
        self._grant(
            user,
            xp=reward.xp,
            gems=reward.gems,
            transaction_type=WalletTransactionType.TASK_REWARD,
            reference_id=task.id,
        )
        streak = self._recompute_streak(user)
        self._evaluate_achievements(user)
        return self._result(
            user,
            status="confirmed",
            xp=reward.xp,
            gems=reward.gems,
            streak=streak,
        )

    def award_session(self, user: User, study_session: StudySession) -> RewardResultOut:
        """Premia una sesión de estudio válida y actualiza racha y logros."""
        now = datetime.now(UTC)
        streak = self._recompute_streak(user)

        if study_session.duration_minutes < MIN_SESSION_MINUTES:
            self._evaluate_achievements(user)
            return self._result(
                user,
                status="not_granted",
                reason="SESSION_TOO_SHORT",
                streak=streak,
            )

        if study_session.ended_at > now + timedelta(minutes=5):
            self._evaluate_achievements(user)
            return self._result(
                user,
                status="not_granted",
                reason="SESSION_INCOMPLETE",
                streak=streak,
            )

        if self.progress.overlapping_session(
            user.id,
            session_id=study_session.id,
            started_at=study_session.started_at,
            ended_at=study_session.ended_at,
        ):
            self._evaluate_achievements(user)
            return self._result(
                user,
                status="not_granted",
                reason="SESSION_OVERLAP",
                streak=streak,
            )

        reward = session_reward(study_session.duration_minutes)
        if reward is None:  # pragma: no cover - cubierto por MIN_SESSION_MINUTES
            return self._result(
                user,
                status="not_granted",
                reason="SESSION_TOO_SHORT",
                streak=streak,
            )

        awarded_xp, awarded_gems = self._daily_awarded(user)
        if awarded_xp >= DAILY_XP_CAP or awarded_gems >= DAILY_GEMS_CAP:
            self._evaluate_achievements(user)
            return self._result(
                user,
                status="not_granted",
                reason="DAILY_LIMIT_REACHED",
                streak=streak,
            )

        xp = min(reward.xp, DAILY_XP_CAP - awarded_xp)
        gems = min(reward.gems, DAILY_GEMS_CAP - awarded_gems)
        self._grant(
            user,
            xp=xp,
            gems=gems,
            transaction_type=WalletTransactionType.STUDY_REWARD,
            reference_id=study_session.id,
        )
        streak = self._recompute_streak(user)
        self._evaluate_achievements(user)
        return self._result(
            user,
            status="confirmed",
            xp=xp,
            gems=gems,
            streak=streak,
        )

    # ----- Aprendizaje -----

    def award_lesson(self, user: User, progress: LessonProgress) -> RewardResultOut:
        """Premia la primera finalización de una lección."""
        if progress.rewarded_at is not None:
            self._evaluate_achievements(user)
            return self._result(user, status="not_granted", reason="ALREADY_REWARDED")

        reward = lesson_reward()
        progress.rewarded_at = datetime.now(UTC)
        self._grant(
            user,
            xp=reward.xp,
            gems=reward.gems,
            transaction_type=WalletTransactionType.LESSON_REWARD,
            reference_id=progress.lesson_id,
        )
        self._evaluate_achievements(user)
        return self._result(
            user,
            status="confirmed",
            xp=reward.xp,
            gems=reward.gems,
        )

    def award_quiz(
        self,
        user: User,
        attempt: QuizAttempt,
        *,
        passed: bool,
        first_pass: bool,
        first_perfect: bool,
    ) -> RewardResultOut:
        """Premia el primer aprobado y el primer cuestionario perfecto."""
        if not first_pass and not first_perfect:
            self._evaluate_achievements(user)
            reason = "ALREADY_REWARDED" if passed else "NOT_ELIGIBLE"
            return self._result(user, status="not_granted", reason=reason)

        if first_pass:
            reward = quiz_reward(perfect=first_perfect)
            attempt.rewarded_at = datetime.now(UTC)
            if first_perfect:
                attempt.perfect_rewarded_at = attempt.rewarded_at
        else:
            reward = Reward(xp=QUIZ_PERFECT_XP, gems=QUIZ_PERFECT_GEMS)
            attempt.perfect_rewarded_at = datetime.now(UTC)

        self._grant(
            user,
            xp=reward.xp,
            gems=reward.gems,
            transaction_type=WalletTransactionType.QUIZ_REWARD,
            reference_id=attempt.quiz_id,
        )
        self._evaluate_achievements(user)
        return self._result(
            user,
            status="confirmed",
            xp=reward.xp,
            gems=reward.gems,
        )

    # ----- Logros -----

    def _achievement_current(
        self,
        code: str,
        *,
        completed: int,
        longest: int,
        minutes: int,
        materials: int = 0,
        lessons: int = 0,
        quizzes_passed: int = 0,
        quizzes_perfect: int = 0,
    ) -> int:
        if code in ("first_task", "tasks_10"):
            return completed
        if code in ("streak_3", "streak_7"):
            return longest
        if code == "study_60":
            return minutes
        if code == "first_material":
            return materials
        if code == "first_lesson":
            return lessons
        if code == "quiz_pass":
            return quizzes_passed
        if code == "quiz_perfect":
            return quizzes_perfect
        return 0

    def evaluate(self, user: User) -> None:
        """Desbloquea logros pendientes (lo llaman otros módulos)."""
        self._evaluate_achievements(user)

    def _counters(self, user: User) -> dict[str, int]:
        return {
            "materials": self.progress.materials_count(user.id),
            "lessons": self.progress.completed_lessons(user.id),
            "quizzes_passed": self.progress.passed_quizzes(user.id),
            "quizzes_perfect": self.progress.perfect_quizzes(user.id),
        }

    def _evaluate_achievements(self, user: User) -> None:
        """Desbloquea los logros que ya cumplen su condición (idempotente)."""
        catalog = self.achievement_repo.catalog()
        if not catalog:
            return

        streak = self._recompute_streak(user, persist=False)
        minutes = self.progress.total_study_minutes(user.id)
        completed = self.progress.completed_tasks(user.id)
        counters = self._counters(user)
        unlocked = self.achievement_repo.unlocked(user.id)
        now = datetime.now(UTC)

        for achievement in catalog:
            if achievement.id in unlocked:
                continue
            current = self._achievement_current(
                achievement.code,
                completed=completed,
                longest=streak.longest,
                minutes=minutes,
                **counters,
            )
            if current >= achievement.target:
                self.achievement_repo.save_unlock(user.id, achievement.id, now)
                avatar_code = AVATAR_POR_LOGRO.get(achievement.code)
                if avatar_code is not None:
                    regalo = self.session.scalar(
                        select(StoreItem).where(StoreItem.code == avatar_code)
                    )
                    if regalo is not None:
                        owned = self.session.scalar(
                            select(Inventory).where(
                                Inventory.user_id == user.id,
                                Inventory.item_id == regalo.id,
                            )
                        )
                        if owned is None:
                            self.session.add(
                                Inventory(user_id=user.id, item_id=regalo.id, quantity=1)
                            )
        self.session.flush()

    def achievements(self, user: User) -> AchievementPage:
        streak = self._recompute_streak(user, persist=False)
        minutes = self.progress.total_study_minutes(user.id)
        completed = self.progress.completed_tasks(user.id)
        counters = self._counters(user)
        unlocked = self.achievement_repo.unlocked(user.id)
        rows = self.achievement_repo.catalog()

        items: list[AchievementOut] = []
        for achievement in rows:
            row = unlocked.get(achievement.id)
            current = self._achievement_current(
                achievement.code,
                completed=completed,
                longest=streak.longest,
                minutes=minutes,
                **counters,
            )
            items.append(
                AchievementOut(
                    code=achievement.code,
                    title=achievement.title,
                    description=achievement.description,
                    unlocked=row is not None,
                    unlocked_at=row.unlocked_at if row is not None else None,
                    progress=AchievementProgress(
                        current=current,
                        target=achievement.target,
                    ),
                )
            )
        return AchievementPage(items=items)


class ProgressService:
    """Resumen de progreso y actividad semanal."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.progress = ProgressRepository(session)
        self.wallets = WalletRepository(session)
        self.rewards = RewardService(session)

    def summary(self, user: User) -> ProgressSummary:
        streak = self.rewards._recompute_streak(user, persist=False)
        wallet = self.wallets.get(user.id)
        xp = wallet.xp if wallet is not None else 0
        return ProgressSummary(
            total_study_minutes=self.progress.total_study_minutes(user.id),
            completed_tasks=self.progress.completed_tasks(user.id),
            current_streak=streak.current,
            longest_streak=streak.longest,
            level=level_for(xp),
            xp=xp,
            completed_lessons=self.progress.completed_lessons(user.id),
        )

    def weekly(self, user: User) -> WeeklyProgress:
        zone = user_zone(user.time_zone)
        today = datetime.now(UTC).astimezone(zone).date()
        window = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
        window_set = set(window)

        since = datetime.combine(window[0], time.min, tzinfo=zone).astimezone(UTC)
        minutes_by_day: dict[date, int] = {day: 0 for day in window}
        for study_session in self.progress.sessions_since(user.id, since):
            day = local_date(study_session.started_at, user.time_zone)
            if day in window_set:
                minutes_by_day[day] += study_session.duration_minutes

        xp_by_day: dict[date, int] = {day: 0 for day in window}
        for transaction in self.progress.transactions_since(user.id, since):
            day = local_date(transaction.created_at, user.time_zone)
            if day in window_set and transaction.xp > 0:
                xp_by_day[day] += transaction.xp

        preference = self.session.get(UserPreference, user.id)
        daily_goal = (preference.daily_goal_minutes if preference is not None else 60) or 60

        days = [
            WeeklyDay(date=day, minutes=minutes_by_day[day], xp=xp_by_day[day]) for day in window
        ]
        return WeeklyProgress(
            days=days,
            total_minutes=sum(minutes_by_day.values()),
            goal_minutes=daily_goal * 7,
            weekly_xp=sum(xp_by_day.values()),
        )


def ensure_wallet(session: Session, user_id: uuid.UUID) -> None:
    """Crea la billetera de una cuenta nueva (registro o semilla)."""
    WalletRepository(session).ensure(user_id)


__all__ = [
    "ProgressService",
    "RewardService",
    "WalletService",
    "ensure_wallet",
]
