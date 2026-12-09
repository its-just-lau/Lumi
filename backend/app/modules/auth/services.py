"""Reglas de negocio de autenticación."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.security import hash_password, verify_password
from app.core.tokens import (
    TokenExpiredError,
    TokenInvalidError,
    create_access_token,
    decode_access_token,
    hash_token,
    new_refresh_token,
    new_reset_code,
    normalize_reset_code,
)
from app.integrations.google import GoogleTokenError, verify_google_id_token
from app.integrations.mailer import MailError, reset_code_mail, send_mail
from app.modules.auth.entities import AuthProvider, User
from app.modules.auth.repositories import (
    PasswordResetRepository,
    RefreshTokenRepository,
    UserRepository,
)
from app.modules.auth.schemas import (
    AuthResponse,
    ForgotPasswordRequest,
    GoogleLoginRequest,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    UserResponse,
)
from app.modules.gamification.repositories import WalletRepository
from app.modules.users.repositories import PreferenceRepository

LOGGER = logging.getLogger("lumi.auth")

# El correo de restablecimiento no se envía en el plan base: el token se registra
# en los logs durante el desarrollo y en producción solo se avisa que falta el
# servicio de correo. Se documenta como provisional en backend/README.md.
_RESET_VALIDATION_DETAILS = {
    "errors": [
        {
            "field": "token",
            "message": "El token de restablecimiento no es válido o expiró.",
        }
    ]
}


class AuthService:
    """Registro, inicio de sesión y ciclo de vida de los tokens."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.users = UserRepository(session)
        self.refresh_tokens = RefreshTokenRepository(session)
        self.password_resets = PasswordResetRepository(session)
        self.preferences = PreferenceRepository(session)
        self.wallets = WalletRepository(session)

    def register(self, payload: RegisterRequest) -> AuthResponse:
        """Crea la cuenta, sus preferencias y devuelve una sesión iniciada."""
        if self.users.email_exists(payload.email):
            raise ApiError(409, "EMAIL_ALREADY_EXISTS")

        user = self.users.create(
            name=payload.name,
            email=payload.email,
            password_hash=hash_password(payload.password),
            auth_provider=AuthProvider.LOCAL,
            time_zone=payload.time_zone,
        )
        try:
            self.session.flush()
            self.preferences.create(
                user_id=user.id,
                selected_goals=payload.selected_goals,
                daily_goal_minutes=payload.daily_goal_minutes,
            )
            self.wallets.create(user.id)
            response = self._issue_tokens(user)
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            # El índice único `uq_users_email_lower` decide quién gana si dos
            # registros simultáneos usan el mismo correo.
            if "uq_users_email_lower" in str(exc.orig):
                raise ApiError(409, "EMAIL_ALREADY_EXISTS") from exc
            raise
        return response

    def login(self, payload: LoginRequest) -> AuthResponse:
        """Valida correo y contraseña con el mismo error para ambos fallos."""
        user = self.users.get_by_email(payload.email)
        if (
            user is None
            or not user.password_hash
            or not verify_password(payload.password, user.password_hash)
        ):
            raise ApiError(401, "INVALID_CREDENTIALS")

        response = self._issue_tokens(user)
        self.session.commit()
        return response

    def login_with_google(self, payload: GoogleLoginRequest) -> AuthResponse:
        """Verifica el ID token y crea o vincula la cuenta."""
        settings = get_settings()
        try:
            identity = verify_google_id_token(payload.id_token, settings.google_web_client_id)
        except GoogleTokenError as exc:
            raise ApiError(
                401,
                "UNAUTHORIZED",
                details={"reason": "invalid_google_token"},
            ) from exc

        user = self.users.get_by_email(identity.email)
        if user is None:
            if self.users.email_exists(identity.email):
                raise ApiError(
                    401,
                    "UNAUTHORIZED",
                    details={"reason": "account_deleted"},
                )
            # Google no entrega zona horaria: se usa UTC hasta que el cliente
            # actualice el perfil. Se documenta en backend/README.md.
            user = self.users.create(
                name=identity.name,
                email=identity.email,
                password_hash=None,
                auth_provider=AuthProvider.GOOGLE,
                time_zone="UTC",
            )
            self.session.flush()
            self.preferences.create(user_id=user.id)
            self.wallets.create(user.id)
        elif user.auth_provider == AuthProvider.LOCAL:
            # Vinculación: conserva la contraseña local y permite ambos accesos.
            user.auth_provider = AuthProvider.GOOGLE

        response = self._issue_tokens(user)
        self.session.commit()
        return response

    def refresh(self, payload: RefreshRequest) -> AuthResponse:
        """Rota el refresh token y detecta la reutilización de uno revocado."""
        now = datetime.now(UTC)
        record = self.refresh_tokens.get_by_hash(hash_token(payload.refresh_token))
        if record is None:
            raise ApiError(401, "REFRESH_TOKEN_INVALID")

        if record.revoked_at is not None:
            # Reutilización: se revoca toda la familia para cortar el robo.
            self.refresh_tokens.revoke_all_for_user(record.user_id, now)
            self.session.commit()
            raise ApiError(401, "REFRESH_TOKEN_INVALID")

        if record.expires_at <= now:
            self.refresh_tokens.revoke(record, now)
            self.session.commit()
            raise ApiError(401, "REFRESH_TOKEN_INVALID")

        user = self.users.get_by_id(record.user_id)
        if user is None:
            self.refresh_tokens.revoke_all_for_user(record.user_id, now)
            self.session.commit()
            raise ApiError(401, "REFRESH_TOKEN_INVALID")

        settings = get_settings()
        raw_token = new_refresh_token()
        replacement = self.refresh_tokens.create(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=now + timedelta(days=settings.jwt_refresh_days),
        )
        self.session.flush()
        self.refresh_tokens.revoke(record, now)
        record.replaced_by_id = replacement.id
        self.session.commit()

        access_token, expires_in = create_access_token(user.id)
        return AuthResponse(
            access_token=access_token,
            refresh_token=raw_token,
            expires_in=expires_in,
            user=UserResponse.model_validate(user),
        )

    def logout(self, payload: RefreshRequest) -> None:
        """Revoca el refresh token recibido; es idempotente con tokens conocidos."""
        record = self.refresh_tokens.get_by_hash(hash_token(payload.refresh_token))
        if record is None:
            raise ApiError(401, "REFRESH_TOKEN_INVALID")
        self.refresh_tokens.revoke(record, datetime.now(UTC))
        self.session.commit()

    def request_password_reset(self, payload: ForgotPasswordRequest) -> None:
        """Genera un token de un solo uso sin revelar si el correo existe."""
        user = self.users.get_by_email(payload.email)
        if user is None:
            return

        settings = get_settings()
        now = datetime.now(UTC)
        code = new_reset_code()
        self.password_resets.invalidate_active_for_user(user.id, now)
        self.password_resets.create(
            user_id=user.id,
            token_hash=hash_token(normalize_reset_code(code)),
            expires_at=now + timedelta(minutes=settings.password_reset_minutes),
        )
        self.session.commit()

        if settings.brevo_api_key:
            try:
                send_mail(
                    reset_code_mail(
                        to=user.email,
                        name=user.name,
                        code=code,
                        minutes=settings.password_reset_minutes,
                    )
                )
            except MailError:
                # La respuesta sigue siendo 202 para no revelar si el correo existe.
                LOGGER.exception(
                    "No se pudo enviar el correo de recuperación (usuario %s)",
                    user.id,
                )
        elif settings.app_env == "production":
            LOGGER.warning(
                "Solicitud de restablecimiento para el usuario %s: falta BREVO_API_KEY, "
                "no se envió el correo.",
                user.id,
            )
        else:
            LOGGER.warning(
                "Código de restablecimiento (solo desarrollo, sin BREVO_API_KEY): %s",
                code,
            )

    def reset_password(self, payload: ResetPasswordRequest) -> None:
        """Cambia la contraseña, invalida el token y cierra todas las sesiones."""
        now = datetime.now(UTC)
        record = self.password_resets.get_by_hash(
            hash_token(normalize_reset_code(payload.token))
        )
        if record is None or record.used_at is not None or record.expires_at <= now:
            raise ApiError(422, "VALIDATION_ERROR", details=_RESET_VALIDATION_DETAILS)

        user = self.users.get_by_id(record.user_id)
        if user is None:
            raise ApiError(422, "VALIDATION_ERROR", details=_RESET_VALIDATION_DETAILS)

        user.password_hash = hash_password(payload.new_password)
        record.used_at = now
        self.refresh_tokens.revoke_all_for_user(user.id, now)
        self.session.commit()

    def user_from_access_token(self, token: str) -> User:
        """Valida un access token y devuelve la cuenta activa."""
        try:
            user_id = decode_access_token(token)
        except TokenExpiredError as exc:
            raise ApiError(401, "TOKEN_EXPIRED", headers=_bearer_challenge()) from exc
        except TokenInvalidError as exc:
            raise ApiError(401, "UNAUTHORIZED", headers=_bearer_challenge()) from exc

        user = self.users.get_by_id(user_id)
        if user is None:
            raise ApiError(401, "UNAUTHORIZED", headers=_bearer_challenge())
        return user

    def _issue_tokens(self, user: User) -> AuthResponse:
        """Crea un refresh token persistido y firma el access token."""
        settings = get_settings()
        raw_token = new_refresh_token()
        self.refresh_tokens.create(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=datetime.now(UTC) + timedelta(days=settings.jwt_refresh_days),
        )
        access_token, expires_in = create_access_token(user.id)
        return AuthResponse(
            access_token=access_token,
            refresh_token=raw_token,
            expires_in=expires_in,
            user=UserResponse.model_validate(user),
        )


def _bearer_challenge() -> dict[str, str]:
    return {"WWW-Authenticate": "Bearer"}
