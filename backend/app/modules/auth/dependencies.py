"""Dependencias de autenticación para las rutas protegidas."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.core.errors import ApiError
from app.modules.auth.entities import User
from app.modules.auth.services import AuthService

# `auto_error=False` permite responder con el formato de error del contrato en
# lugar del 403 por defecto de FastAPI.
bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="bearerAuth",
    bearerFormat="JWT",
    description="Access token JWT obtenido en /auth/login o /auth/register.",
)

SessionDep = Annotated[Session, Depends(get_session)]


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: SessionDep,
) -> User:
    """Devuelve la cuenta autenticada o lanza el 401 del contrato."""
    if credentials is None or not credentials.credentials:
        raise ApiError(
            401,
            "UNAUTHORIZED",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return AuthService(session).user_from_access_token(credentials.credentials)


CurrentUser = Annotated[User, Depends(get_current_user)]
