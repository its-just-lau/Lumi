"""Fábricas de los servicios externos de la Fase 6.

En pruebas de integración se reemplazan con `app.dependency_overrides`. Sin
MongoDB ni RabbitMQ configurados se usan implementaciones en memoria solo fuera
de producción; en producción esas rutas responden `503 SERVICE_UNAVAILABLE`.
"""

from __future__ import annotations

import threading

from app.core.config import get_settings
from app.core.errors import ApiError
from app.integrations.ai import AiProvider, GeminiProvider
from app.integrations.interfaces import BlobStore, ContentStore
from app.integrations.memory import InMemoryBlobStore, InMemoryContentStore
from app.integrations.mongodb import MongoBlobStore, MongoContentStore
from app.integrations.rabbitmq import JobPublisher, RabbitMQPublisher

_PLACEHOLDERS = ("USUARIO", "CONTRASENA", "CONTRASEÑA", "@HOST", "TU_CLIENT_ID")
_lock = threading.Lock()
_blob_store: BlobStore | None = None
_content_store: ContentStore | None = None
_publisher: JobPublisher | None = None
_ai_provider: AiProvider | None = None


def _configured(value: str) -> bool:
    return bool(value) and not any(token in value for token in _PLACEHOLDERS)


def _unavailable_service() -> ApiError:
    return ApiError(503, "SERVICE_UNAVAILABLE")


def get_blob_store() -> BlobStore:
    """Almacén de archivos originales (GridFS en producción)."""
    global _blob_store
    with _lock:
        if _blob_store is None:
            settings = get_settings()
            if _configured(settings.mongodb_uri):
                _blob_store = MongoBlobStore()
            elif settings.app_env == "production":
                raise _unavailable_service()
            else:
                _blob_store = InMemoryBlobStore()
        return _blob_store


def get_content_store() -> ContentStore:
    """Almacén del texto y del contenido generado (MongoDB en producción)."""
    global _content_store
    with _lock:
        if _content_store is None:
            settings = get_settings()
            if _configured(settings.mongodb_uri):
                _content_store = MongoContentStore()
            elif settings.app_env == "production":
                raise _unavailable_service()
            else:
                _content_store = InMemoryContentStore()
        return _content_store


def get_job_publisher() -> JobPublisher:
    """Publicador de trabajos; en desarrollo sin RabbitMQ corre en un hilo."""
    global _publisher
    with _lock:
        if _publisher is None:
            settings = get_settings()
            if _configured(settings.rabbitmq_url):
                _publisher = RabbitMQPublisher(
                    settings.rabbitmq_url,
                    settings.rabbitmq_queue,
                    settings.rabbitmq_dlq,
                )
            elif settings.app_env == "production":
                raise _unavailable_service()
            else:
                from app.workers.local_publisher import LocalPublisher

                _publisher = LocalPublisher()
        return _publisher


def get_ai_provider() -> AiProvider:
    """Proveedor de IA. Si no hay clave, el trabajo falla con AI_NOT_CONFIGURED."""
    global _ai_provider
    with _lock:
        if _ai_provider is None:
            _ai_provider = GeminiProvider()
        return _ai_provider


def reset_integrations() -> None:
    """Cierra conexiones y olvida singletons (pruebas y apagado)."""
    global _blob_store, _content_store, _publisher, _ai_provider
    with _lock:
        from app.integrations.mongodb import reset_client

        if isinstance(_publisher, RabbitMQPublisher):
            _publisher.close()
        reset_client()
        _blob_store = None
        _content_store = None
        _publisher = None
        _ai_provider = None
