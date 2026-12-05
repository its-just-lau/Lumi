"""Rutas del perfil y las preferencias del usuario."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header, Response, status

from app.core.etag import build_etag
from app.modules.auth.dependencies import CurrentUser, SessionDep
from app.modules.auth.schemas import UserResponse
from app.modules.users.schemas import (
    PreferencesResponse,
    UpdatePreferencesRequest,
    UpdateProfileRequest,
)
from app.modules.users.services import UserService

router = APIRouter(prefix="/users", tags=["Profile"])

IfMatch = Annotated[str, Header(alias="If-Match")]


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Consultar perfil",
    description="Devuelve el perfil y el ETag que exige `PUT /users/me`.",
    operation_id="getProfile",
)
def get_profile(response: Response, user: CurrentUser) -> UserResponse:
    response.headers["ETag"] = build_etag(user.version)
    return UserResponse.model_validate(user)


@router.put(
    "/me",
    response_model=UserResponse,
    summary="Actualizar perfil",
    description="Requiere `If-Match` con el ETag de una lectura previa.",
    operation_id="updateProfile",
)
def update_profile(
    payload: UpdateProfileRequest,
    response: Response,
    if_match: IfMatch,
    user: CurrentUser,
    session: SessionDep,
) -> UserResponse:
    updated = UserService(session).update_profile(user, payload, if_match)
    response.headers["ETag"] = build_etag(updated.version)
    return UserResponse.model_validate(updated)


@router.delete(
    "/me",
    status_code=status.HTTP_202_ACCEPTED,
    response_class=Response,
    summary="Solicitar eliminación de cuenta y datos",
    description=(
        "Marca la cuenta para eliminación y revoca sus sesiones. El periodo de "
        "gracia sigue pendiente de confirmación."
    ),
    operation_id="deleteAccount",
)
def delete_account(user: CurrentUser, session: SessionDep) -> Response:
    UserService(session).delete_account(user.id)
    return Response(status_code=status.HTTP_202_ACCEPTED)


@router.get(
    "/me/preferences",
    response_model=PreferencesResponse,
    summary="Consultar preferencias",
    operation_id="getPreferences",
)
def get_preferences(user: CurrentUser, session: SessionDep) -> PreferencesResponse:
    return UserService(session).get_preferences(user.id)


@router.put(
    "/me/preferences",
    response_model=PreferencesResponse,
    summary="Actualizar preferencias",
    description=(
        "Sin `If-Match`, como define `api/openapi.yaml` v1.5.0. Los campos omitidos "
        "conservan su valor actual."
    ),
    operation_id="updatePreferences",
)
def update_preferences(
    payload: UpdatePreferencesRequest,
    user: CurrentUser,
    session: SessionDep,
) -> PreferencesResponse:
    return UserService(session).update_preferences(user.id, payload)
