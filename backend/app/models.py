"""Registro central de todas las entidades.

Alembic y el script de semilla importan este módulo para que `Base.metadata`
contenga todas las tablas, sin depender de qué controladores estén cargados.
"""

from __future__ import annotations

from app.modules.academics.entities import Semester, Subject
from app.modules.achievements.entities import Achievement, UserAchievement
from app.modules.auth.entities import PasswordReset, RefreshToken, User
from app.modules.gamification.entities import Streak, Wallet, WalletTransaction
from app.modules.learning.entities import FlashcardReview, LessonProgress, QuizAttempt
from app.modules.materials.entities import Material, ProcessingJob
from app.modules.notifications.entities import (
    Device,
    NotificationDelivery,
    NotificationSetting,
)
from app.modules.store.entities import Inventory, InventoryUse, Purchase, StoreItem
from app.modules.study.entities import StudySession
from app.modules.tasks.entities import Subtask, Task
from app.modules.users.entities import UserPreference
from app.shared.idempotency import IdempotencyKey

__all__ = [
    "Achievement",
    "Device",
    "FlashcardReview",
    "IdempotencyKey",
    "Inventory",
    "InventoryUse",
    "LessonProgress",
    "Material",
    "NotificationDelivery",
    "NotificationSetting",
    "PasswordReset",
    "ProcessingJob",
    "Purchase",
    "QuizAttempt",
    "RefreshToken",
    "Semester",
    "StoreItem",
    "Streak",
    "StudySession",
    "Subject",
    "Subtask",
    "Task",
    "User",
    "UserAchievement",
    "UserPreference",
    "Wallet",
    "WalletTransaction",
]
