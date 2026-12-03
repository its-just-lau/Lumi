"""Rutas del módulo Auth."""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from app.modules.auth.dependencies import CurrentUser, SessionDep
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
from app.modules.auth.services import AuthService

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=AuthResponse,
    summary="Registrar usuario",
    description="Crea la cuenta con contraseña argon2id y devuelve una sesión iniciada.",
    operation_id="register",
)
def register(payload: RegisterRequest, session: SessionDep) -> AuthResponse:
    return AuthService(session).register(payload)


@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Iniciar sesión",
    description="Valida el correo y la contraseña y entrega access y refresh token.",
    operation_id="login",
)
def login(payload: LoginRequest, session: SessionDep) -> AuthResponse:
    return AuthService(session).login(payload)


@router.post(
    "/google",
    response_model=AuthResponse,
    summary="Iniciar sesión o registrarse con Google",
    description=(
        "Verifica el ID token de Google (firma, emisor, expiración, email_verified y "
        "audiencia igual al ID de cliente Web de Lumi). Si el correo no existe se crea "
        "la cuenta; si existe, se vincula. Responde igual que /auth/login."
    ),
    operation_id="loginWithGoogle",
)
def login_with_google(payload: GoogleLoginRequest, session: SessionDep) -> AuthResponse:
    return AuthService(session).login_with_google(payload)


@router.post(
    "/refresh",
    response_model=AuthResponse,
    summary="Renovar tokens",
    description=(
        "Rota el refresh token: el anterior queda revocado y se entrega uno nuevo. "
        "Si se reutiliza uno revocado, se revoca toda la familia de tokens."
    ),
    operation_id="refreshTokens",
)
def refresh(payload: RefreshRequest, session: SessionDep) -> AuthResponse:
    return AuthService(session).refresh(payload)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Cerrar sesión",
    description="Revoca el refresh token recibido.",
    operation_id="logout",
)
def logout(payload: RefreshRequest, session: SessionDep) -> Response:
    AuthService(session).logout(payload)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Consultar usuario autenticado",
    description="Devuelve la cuenta dueña del access token.",
    operation_id="getAuthenticatedUser",
)
def get_authenticated_user(user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(user)


@router.post(
    "/password/forgot",
    status_code=status.HTTP_202_ACCEPTED,
    response_class=Response,
    summary="Solicitar recuperación de contraseña",
    description=(
        "Responde siempre 202 para no revelar si el correo existe. El envío de correo "
        "no está implementado en el plan base: en desarrollo el token se registra en "
        "los logs."
    ),
    operation_id="requestPasswordReset",
)
def request_password_reset(payload: ForgotPasswordRequest, session: SessionDep) -> Response:
    AuthService(session).request_password_reset(payload)
    return Response(status_code=status.HTTP_202_ACCEPTED)


@router.post(
    "/password/reset",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Restablecer contraseña",
    description="Consume el token de un solo uso y cierra todas las sesiones de la cuenta.",
    operation_id="resetPassword",
)
def reset_password(payload: ResetPasswordRequest, session: SessionDep) -> Response:
    AuthService(session).reset_password(payload)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
