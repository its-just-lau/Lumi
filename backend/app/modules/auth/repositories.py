"""Acceso a datos de autenticación: usuarios, refresh tokens y resets."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.modules.auth.entities import AuthProvider, PasswordReset, RefreshToken, User


class UserRepository:
    """Consultas de la tabla `users` que necesita la autenticación."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_email(self, email: str) -> User | None:
        """Busca una cuenta activa por correo, sin distinguir mayúsculas."""
        return self.session.scalar(
            select(User).where(
                func.lower(User.email) == email.lower(),
                User.deleted_at.is_(None),
            )
        )

    def get_by_id(self, user_id: uuid.UUID) -> User | None:
        """Devuelve la cuenta activa o `None` si no existe o fue eliminada."""
        user = self.session.get(User, user_id)
        if user is None or user.deleted_at is not None:
            return None
        return user

    def email_exists(self, email: str) -> bool:
        """Indica si el correo ya está ocupado, incluso por una cuenta eliminada."""
        return (
            self.session.scalar(select(User.id).where(func.lower(User.email) == email.lower()))
            is not None
        )

    def create(
        self,
        *,
        name: str,
        email: str,
        password_hash: str | None,
        auth_provider: AuthProvider,
        time_zone: str,
        locale: str = "es",
    ) -> User:
        """Agrega una cuenta nueva a la sesión (sin confirmar)."""
        user = User(
            name=name,
            email=email,
            password_hash=password_hash,
            auth_provider=auth_provider,
            time_zone=time_zone,
            locale=locale,
        )
        self.session.add(user)
        return user


class RefreshTokenRepository:
    """Persistencia de los refresh tokens opacos y su rotación."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_hash(self, token_hash: str) -> RefreshToken | None:
        return self.session.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        )

    def create(
        self,
        *,
        user_id: uuid.UUID,
        token_hash: str,
        expires_at: datetime,
    ) -> RefreshToken:
        token = RefreshToken(user_id=user_id, token_hash=token_hash, expires_at=expires_at)
        self.session.add(token)
        return token

    def revoke(self, token: RefreshToken, now: datetime) -> None:
        if token.revoked_at is None:
            token.revoked_at = now

    def revoke_all_for_user(self, user_id: uuid.UUID, now: datetime) -> int:
        """Revoca toda la familia de tokens activos de una cuenta."""
        result = self.session.execute(
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        return result.rowcount or 0


class PasswordResetRepository:
    """Persistencia de los tokens de restablecimiento de contraseña."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_hash(self, token_hash: str) -> PasswordReset | None:
        return self.session.scalar(
            select(PasswordReset).where(PasswordReset.token_hash == token_hash)
        )

    def create(
        self,
        *,
        user_id: uuid.UUID,
        token_hash: str,
        expires_at: datetime,
    ) -> PasswordReset:
        reset = PasswordReset(user_id=user_id, token_hash=token_hash, expires_at=expires_at)
        self.session.add(reset)
        return reset

    def invalidate_active_for_user(self, user_id: uuid.UUID, now: datetime) -> int:
        """Marca como usados los tokens anteriores que aún no expiraban."""
        result = self.session.execute(
            update(PasswordReset)
            .where(
                PasswordReset.user_id == user_id,
                PasswordReset.used_at.is_(None),
            )
            .values(used_at=now)
        )
        return result.rowcount or 0
