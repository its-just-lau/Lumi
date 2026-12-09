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
    # Correo de recuperación de contraseña con la API HTTP de Brevo (Render gratis
    # bloquea SMTP). Sin `brevo_api_key` no se envía y el código solo se registra
    # en los logs fuera de producción.
    brevo_api_key: str = ""
    mail_from: str = "lumi.app.soporte.tecnico@gmail.com"
    mail_from_name: str = "Lumi"
    google_web_client_id: str = ""

    # Sincronización e idempotencia (Fase 4). Son valores de operación, no secretos.
    sync_run_minutes: int = 30
    sync_token_days: int = 30
    cursor_hours: int = 24
    idempotency_hours: int = 24

    # Materiales con IA (Fase 6). MongoDB guarda el contenido generado y los PDF
    # originales (GridFS); RabbitMQ transporta los trabajos y Gemini los genera.
    mongodb_uri: str = ""
    mongodb_db: str = "lumi"
    rabbitmq_url: str = ""
    rabbitmq_queue: str = "lumi.materials"
    rabbitmq_dlq: str = "lumi.materials.dlq"
    worker_enabled: bool = False
    worker_max_attempts: int = 3

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    ai_daily_limit_per_user: int = 20
    ai_max_attempts: int = 3
    ai_retry_base_seconds: float = 2.0
    ai_timeout_seconds: int = 60
    ai_max_source_chars: int = 40_000

    material_max_bytes: int = 20 * 1024 * 1024
    material_max_text_chars: int = 200_000
    material_max_pending_jobs: int = 5

    # Notificaciones (Fase 7). El token compartido activa el cron interno y la
    # El cron evalúa cada aviso en su hora y minuto local configurados.
    reminder_cron_token: str = ""
    fcm_service_account_json_path: str = ""
    reminder_quiet_from_hour: int = 8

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
