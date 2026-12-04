"""Dobles de prueba para MongoDB, Gemini y RabbitMQ."""

from __future__ import annotations

import threading
import uuid
from contextlib import suppress
from typing import Any

from app.core.database import get_session_factory
from app.integrations.ai import GeneratedContent, build_generated_content
from app.integrations.fcm import InvalidPushToken, PushError
from app.integrations.memory import InMemoryBlobStore, InMemoryContentStore
from app.workers.material_pipeline import PipelineError, run_from_message


class FakeAiProvider:
    """Genera contenido determinista y cuenta cuántas veces se llamó."""

    def __init__(self) -> None:
        self.calls: list[dict[str, str]] = []
        self._lock = threading.Lock()

    def generate(self, *, title: str, text: str, language: str) -> GeneratedContent:
        with self._lock:
            self.calls.append({"title": title, "language": language})
        quote = (text.strip() or title)[:80]
        payload = {
            "topics": ["Tema principal", "Tema secundario"],
            "lessons": [
                {
                    "title": f"Lección de {title}",
                    "explanation": "Explicación generada a partir del material.",
                    "origin": "extracted",
                    "sourceReferences": [{"page": 1, "quote": quote, "origin": "extracted"}],
                    "examples": [
                        {
                            "title": "Ejemplo",
                            "content": "Ejemplo generado.",
                            "origin": "generated",
                        }
                    ],
                }
            ],
            "flashcards": [
                {
                    "question": "¿De qué trata el material?",
                    "answer": "De lo que dice el texto de origen.",
                    "origin": "extracted",
                    "sourceReferences": [{"page": 1, "quote": quote, "origin": "extracted"}],
                    "sourcePage": 1,
                },
                {
                    "question": "¿Qué idea se repite?",
                    "answer": "La idea principal del material.",
                    "origin": "generated",
                    "sourceReferences": [{"page": 1, "quote": quote, "origin": "extracted"}],
                    "sourcePage": 1,
                },
            ],
            "quizzes": [
                {
                    "title": "Cuestionario del material",
                    "questions": [
                        {
                            "question": "¿Cuál es el tema principal?",
                            "options": [
                                {"text": "El contenido del material"},
                                {"text": "Un tema inventado"},
                            ],
                            "correctOptionIndex": 0,
                            "explanation": "El material trata sobre su propio contenido.",
                        },
                        {
                            "question": "¿De dónde sale la información?",
                            "options": [
                                {"text": "De Internet"},
                                {"text": "Del material de estudio"},
                            ],
                            "correctOptionIndex": 1,
                            "explanation": "Todo se basa en el material proporcionado.",
                        },
                    ],
                }
            ],
        }
        return build_generated_content(payload)


class ImmediatePublisher:
    """Publicador falso que ejecuta el pipeline antes de responder."""

    def __init__(
        self,
        *,
        blob_store: InMemoryBlobStore,
        content_store: InMemoryContentStore,
        ai_provider: FakeAiProvider,
    ) -> None:
        self.blob_store = blob_store
        self.content_store = content_store
        self.ai_provider = ai_provider
        self.messages: list[dict[str, Any]] = []

    def publish(self, message: dict[str, Any]) -> None:
        self.messages.append(message)
        # En producción el fallo ocurre en el worker; aquí se refleja en el
        # estado del trabajo para que la prueba pueda consultarlo.
        with suppress(PipelineError):
            run_from_message(
                message,
                session_factory=get_session_factory(),
                blob_store=self.blob_store,
                content_store=self.content_store,
                ai_provider=self.ai_provider,
            )


class LocalPublisherFake:
    """Publicador que solo guarda mensajes (para probar el encolado)."""

    def __init__(self) -> None:
        self.messages: list[dict[str, Any]] = []

    def publish(self, message: dict[str, Any]) -> None:
        self.messages.append(message)


class FakePushSender:
    """Registra los avisos enviados y permite simular tokens muertos."""

    def __init__(self) -> None:
        self.messages: list[dict[str, Any]] = []
        self.invalid_tokens: set[str] = set()

    def send(self, *, token: str, title: str, body: str, data: dict[str, str]) -> None:
        if token in self.invalid_tokens:
            raise InvalidPushToken(token)
        if token == "fallo-temporal":
            raise PushError("fallo simulado de FCM")
        self.messages.append({"token": token, "title": title, "body": body, "data": dict(data)})


def material_id() -> uuid.UUID:
    return uuid.uuid4()
