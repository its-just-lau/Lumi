"""Envío de notificaciones push con Firebase Cloud Messaging (Fase 7).

`firebase-admin` se importa de forma perezosa: las pruebas y los entornos sin
FCM no necesitan credenciales ni inicializar el SDK. La cuenta de servicio se
lee de `FCM_SERVICE_ACCOUNT_JSON_PATH` y nunca se versiona.
"""

from __future__ import annotations

import logging
import threading
from typing import Protocol

LOGGER = logging.getLogger("lumi.fcm")


class PushError(RuntimeError):
    """Fallo al entregar un aviso a FCM."""


class InvalidPushToken(PushError):
    """El token ya no es válido (dispositivo desinstalado o token rotado)."""


class PushSender(Protocol):
    """Contrato mínimo que usa el servicio de recordatorios."""

    def send(self, *, token: str, title: str, body: str, data: dict[str, str]) -> None: ...


class LoggingPushSender:
    """Alternativa de desarrollo: registra el aviso sin enviarlo.

    Permite ejercitar el cron localmente sin credenciales de Firebase. En
    producción no se usa: sin credenciales el endpoint responde 503.
    """

    def __init__(self) -> None:
        self.sent: list[dict[str, object]] = []

    def send(self, *, token: str, title: str, body: str, data: dict[str, str]) -> None:
        LOGGER.info("Push simulado (%s): %s — %s", data.get("type", "?"), title, body)
        self.sent.append({"token": token, "title": title, "body": body, "data": dict(data)})


class FirebasePushSender:
    """Envía mensajes con la API HTTP v1 de FCM mediante `firebase-admin`."""

    def __init__(self, credentials_path: str) -> None:
        self.credentials_path = credentials_path
        self._app: object | None = None
        self._lock = threading.Lock()

    def _firebase_app(self) -> object:
        with self._lock:
            if self._app is not None:
                return self._app
            from firebase_admin import credentials, get_app, initialize_app

            try:
                self._app = get_app("lumi")
            except ValueError:
                self._app = initialize_app(
                    credentials.Certificate(self.credentials_path),
                    name="lumi",
                )
            return self._app

    def send(self, *, token: str, title: str, body: str, data: dict[str, str]) -> None:
        from firebase_admin import messaging

        # Mensaje data-only: así Android no lo dibuja automáticamente en
        # segundo plano con el icono de la aplicación. La app construye todas
        # las notificaciones y puede aplicar su icono grande local.
        payload = {**data, "title": title, "body": body}
        message = messaging.Message(
            token=token,
            data=payload,
            android=messaging.AndroidConfig(priority="high"),
        )
        try:
            messaging.send(message, app=self._firebase_app())
        except (
            messaging.UnregisteredError,
            messaging.SenderIdMismatchError,
            ValueError,
        ) as exc:
            raise InvalidPushToken(str(exc)) from exc
        except Exception as exc:  # pragma: no cover - depende del SDK y la red
            raise PushError(str(exc)) from exc
