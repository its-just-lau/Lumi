"""Consumidor de RabbitMQ que ejecuta el pipeline de materiales.

Se activa con `WORKER_ENABLED=true`. Corre en un hilo aparte para no bloquear el
event loop de FastAPI. El `ack` se envía solo cuando el pipeline termina; los
fallos se reencolan con un contador y, al agotar los intentos, van a la cola de
mensajes muertos.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from contextlib import suppress
from typing import Any

import pika
from pika.exceptions import AMQPError

from app.core.config import get_settings
from app.core.database import get_session_factory
from app.integrations.dependencies import get_ai_provider, get_blob_store, get_content_store
from app.integrations.rabbitmq import CONTENT_TYPE, open_consumer_channel
from app.workers.material_pipeline import PipelineError, run_from_message

LOGGER = logging.getLogger("lumi.worker")

_consumer: MaterialConsumer | None = None
_lock = threading.Lock()


class MaterialConsumer(threading.Thread):
    """Hilo que consume trabajos con reconexión automática."""

    def __init__(self) -> None:
        super().__init__(name="lumi-material-worker", daemon=True)
        self.settings = get_settings()
        self._stop_event = threading.Event()
        self._connection: pika.BlockingConnection | None = None

    # ----- Ciclo -----

    def stop(self) -> None:
        self._stop_event.set()
        connection = self._connection
        if connection is not None and connection.is_open:
            with suppress(AMQPError):
                connection.close()

    def run(self) -> None:
        backoff = 1
        while not self._stop_event.is_set():
            try:
                self._consume()
                backoff = 1
            except (AMQPError, OSError):
                LOGGER.exception("Conexión de RabbitMQ perdida; reintentando en %s s", backoff)
                self._stop_event.wait(backoff)
                backoff = min(backoff * 2, 30)

    def _consume(self) -> None:
        connection, channel = open_consumer_channel(
            self.settings.rabbitmq_url, self.settings.rabbitmq_queue
        )
        self._connection = connection
        try:
            channel.queue_declare(queue=self.settings.rabbitmq_dlq, durable=True)
            channel.basic_qos(prefetch_count=1)
            channel.basic_consume(
                queue=self.settings.rabbitmq_queue,
                on_message_callback=self._on_message,
                auto_ack=False,
            )
            LOGGER.info("Worker escuchando la cola %s", self.settings.rabbitmq_queue)
            while not self._stop_event.is_set():
                connection.process_data_events(time_limit=1)
        finally:
            self._connection = None
            if connection.is_open:
                connection.close()

    # ----- Mensajes -----

    def _on_message(
        self,
        channel: pika.adapters.blocking_connection.BlockingChannel,
        method: pika.spec.Basic.Deliver,
        properties: pika.spec.BasicProperties,
        body: bytes,
    ) -> None:
        message: dict[str, Any]
        try:
            decoded = json.loads(body)
            if not isinstance(decoded, dict):
                raise ValueError("El mensaje no es un objeto.")
            message = decoded
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
            LOGGER.exception("Mensaje inválido; se envía a la cola de muertos")
            self._publish(channel, self.settings.rabbitmq_dlq, {"raw": body.decode("utf-8")})
            channel.basic_ack(delivery_tag=method.delivery_tag)
            return

        try:
            run_from_message(
                message,
                session_factory=get_session_factory(),
                blob_store=get_blob_store(),
                content_store=get_content_store(),
                ai_provider=get_ai_provider(),
            )
        except PipelineError as exc:
            attempts = int(message.get("attempts", 0))
            retryable = exc.retryable and attempts + 1 < self.settings.worker_max_attempts
            LOGGER.warning(
                "Trabajo %s falló (%s, intento %s): %s",
                message.get("jobId"),
                exc.code,
                attempts + 1,
                exc.message,
            )
            if retryable:
                message["attempts"] = attempts + 1
                self._publish(channel, self.settings.rabbitmq_queue, message)
                time.sleep(min(2**attempts, 30))
            else:
                self._publish(channel, self.settings.rabbitmq_dlq, message)
        except Exception:
            LOGGER.exception("Error no controlado procesando %s", message.get("jobId"))
            self._publish(channel, self.settings.rabbitmq_dlq, message)
        finally:
            channel.basic_ack(delivery_tag=method.delivery_tag)

    def _publish(
        self,
        channel: pika.adapters.blocking_connection.BlockingChannel,
        queue: str,
        message: dict[str, Any],
    ) -> None:
        channel.basic_publish(
            exchange="",
            routing_key=queue,
            body=json.dumps(message).encode("utf-8"),
            properties=pika.BasicProperties(content_type=CONTENT_TYPE, delivery_mode=2),
        )


def start_consumer() -> MaterialConsumer | None:
    """Arranca el worker si está habilitado y hay cola configurada."""
    global _consumer
    settings = get_settings()
    if not settings.worker_enabled:
        return None
    if not settings.rabbitmq_url:
        LOGGER.warning("WORKER_ENABLED=true pero RABBITMQ_URL está vacía; no se inicia.")
        return None
    with _lock:
        if _consumer is None or not _consumer.is_alive():
            _consumer = MaterialConsumer()
            _consumer.start()
        return _consumer


def stop_consumer() -> None:
    global _consumer
    with _lock:
        if _consumer is not None:
            _consumer.stop()
            _consumer = None
