"""Publicación y consumo de trabajos de materiales en RabbitMQ.

La cola desacopla la petición HTTP (que responde 202) del trabajo pesado de
extracción y generación con IA. Solo se confirma (`ack`) el mensaje cuando el
pipeline termina; los fallos se reencolan con un contador y, tras agotar los
intentos, se envían a la cola de mensajes muertos.
"""

from __future__ import annotations

import json
import logging
import threading
import uuid
from typing import Any, Protocol

import pika
from pika.exceptions import AMQPError
from pika.spec import BasicProperties

LOGGER = logging.getLogger("lumi.rabbitmq")

CONTENT_TYPE = "application/json"


class JobPublisher(Protocol):
    """Publicador mínimo que usan los servicios."""

    def publish(self, message: dict[str, Any]) -> None: ...


def job_message(
    *,
    job_id: uuid.UUID,
    material_id: uuid.UUID,
    user_id: uuid.UUID,
    language: str,
    attempts: int = 0,
) -> dict[str, Any]:
    """Cuerpo acordado del mensaje; `attempts` cuenta reencolados."""
    return {
        "jobId": str(job_id),
        "materialId": str(material_id),
        "userId": str(user_id),
        "language": language,
        "attempts": attempts,
    }


def _parameters(url: str) -> pika.URLParameters:
    parameters = pika.URLParameters(url)
    parameters.heartbeat = 60
    parameters.blocked_connection_timeout = 30
    return parameters


class RabbitMQPublisher:
    """Conexión persistente con reconexión y publicación duradera."""

    def __init__(self, url: str, queue: str, dead_letter_queue: str) -> None:
        self.url = url
        self.queue = queue
        self.dead_letter_queue = dead_letter_queue
        self._lock = threading.Lock()
        self._connection: pika.BlockingConnection | None = None
        self._channel: pika.adapters.blocking_connection.BlockingChannel | None = None

    def _connect(self) -> None:
        self._connection = pika.BlockingConnection(_parameters(self.url))
        self._channel = self._connection.channel()
        self._channel.queue_declare(queue=self.queue, durable=True)
        self._channel.queue_declare(queue=self.dead_letter_queue, durable=True)

    def _close(self) -> None:
        try:
            if self._connection is not None and self._connection.is_open:
                self._connection.close()
        except AMQPError:
            pass
        self._connection = None
        self._channel = None

    def _publish_once(self, body: str) -> None:
        assert self._channel is not None
        self._channel.basic_publish(
            exchange="",
            routing_key=self.queue,
            body=body,
            properties=BasicProperties(
                content_type=CONTENT_TYPE,
                delivery_mode=2,
                message_id=json.loads(body).get("jobId"),
            ),
        )

    def publish(self, message: dict[str, Any]) -> None:
        body = json.dumps(message, separators=(",", ":"))
        with self._lock:
            try:
                if self._channel is None or not self._connection.is_open:
                    self._connect()
                self._publish_once(body)
            except (AMQPError, OSError):
                LOGGER.exception("Se perdió la conexión con RabbitMQ; reintentando")
                self._close()
                self._connect()
                self._publish_once(body)

    def publish_raw(self, queue: str, message: dict[str, Any]) -> None:
        """Publica en una cola concreta (reintentos y mensajes muertos)."""
        body = json.dumps(message, separators=(",", ":"))
        with self._lock:
            try:
                if self._channel is None or not self._connection.is_open:
                    self._connect()
                assert self._channel is not None
                self._channel.basic_publish(
                    exchange="",
                    routing_key=queue,
                    body=body,
                    properties=BasicProperties(
                        content_type=CONTENT_TYPE,
                        delivery_mode=2,
                        message_id=json.loads(body).get("jobId"),
                    ),
                )
            except (AMQPError, OSError):
                LOGGER.exception("Se perdió la conexión con RabbitMQ; reintentando")
                self._close()
                self._connect()
                self.publish_raw(queue, message)

    def close(self) -> None:
        with self._lock:
            self._close()


def open_consumer_channel(
    url: str, queue: str
) -> tuple[
    pika.BlockingConnection,
    pika.adapters.blocking_connection.BlockingChannel,
]:
    """Abre una conexión de consumo y declara las colas necesarias."""
    connection = pika.BlockingConnection(_parameters(url))
    channel = connection.channel()
    channel.queue_declare(queue=queue, durable=True)
    return connection, channel
