"""Publicador local para desarrollo sin RabbitMQ.

Ejecuta el pipeline en un hilo al publicar, de modo que `POST /materials/{id}/process`
sigue funcionando en una máquina sin CloudAMQP. En producción esta ruta no se
usa: el publicador real es `RabbitMQPublisher`.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

from app.core.database import get_session_factory
from app.integrations.dependencies import get_ai_provider, get_blob_store, get_content_store
from app.workers.material_pipeline import run_from_message

LOGGER = logging.getLogger("lumi.worker")


class LocalPublisher:
    """Ejecuta el pipeline en segundo plano sin cola externa."""

    def publish(self, message: dict[str, Any]) -> None:
        threading.Thread(
            target=self._run,
            args=(message,),
            name=f"lumi-local-{message.get('jobId')}",
            daemon=True,
        ).start()

    def _run(self, message: dict[str, Any]) -> None:
        try:
            run_from_message(
                message,
                session_factory=get_session_factory(),
                blob_store=get_blob_store(),
                content_store=get_content_store(),
                ai_provider=get_ai_provider(),
            )
        except Exception:
            LOGGER.exception("Fallo el procesamiento local del trabajo %s", message.get("jobId"))
