"""Configuración de la aplicación leída desde variables de entorno y `.env`."""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Variables de entorno del API.

    Las variables de fases posteriores (base de datos, cola, IA, JWT) se agregan
    cuando esas fases las necesiten. Mientras tanto se ignoran si aparecen en `.env`.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: str = "development"
    app_base_url: str = "http://localhost:8000"
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:8000"]
    database_url: str = ""

    # Autenticación (Fase 3). `jwt_secret` nunca se versiona: en producción es
    # obligatoria y el arranque falla si falta.
    jwt_secret: str = ""
    jwt_access_minutes: int = 15
    jwt_refresh_days: int = 30
    password_reset_minutes: int = 30
    google_web_client_id: str = ""

    # Sincronización e idempotencia (Fase 4). Son valores de operación, no secretos.
    sync_run_minutes: int = 30
    sync_token_days: int = 30
    cursor_hours: int = 24
    idempotency_hours: int = 24

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> object:
        """Acepta `CORS_ORIGINS` como lista separada por comas, no como JSON."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    """Devuelve la configuración una sola vez por proceso."""
    return Settings()
