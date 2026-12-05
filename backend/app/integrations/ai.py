"""Interfaz del proveedor de IA y su implementación con Gemini.

El contrato exige lecciones, tarjetas y cuestionarios con `origin` y
`sourceReferences` (página y cita). Se pide a Gemini JSON estricto, se valida
con Pydantic y se asignan identificadores propios: nunca se confía en los que
devuelva el modelo.
"""

from __future__ import annotations

import json
import logging
import time
import uuid
from dataclasses import dataclass
from typing import Any, Literal, Protocol

import requests
from pydantic import BaseModel, Field, ValidationError, field_validator

from app.core.config import get_settings

LOGGER = logging.getLogger("lumi.ai")

MAX_LESSONS = 5
MAX_FLASHCARDS = 10
MAX_QUESTIONS = 5

Origin = Literal["extracted", "generated"]


class AiError(Exception):
    """Fallo del proveedor; `retryable` decide si el pipeline reintenta."""

    def __init__(self, code: str, message: str, *, retryable: bool) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


class AiSourceReference(BaseModel):
    page: int | None = Field(default=None, ge=1)
    quote: str = Field(min_length=1, max_length=500)
    origin: Literal["extracted"] = "extracted"

    @field_validator("quote")
    @classmethod
    def _clean_quote(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("La cita no puede estar vacía.")
        return value


class AiExample(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=2000)
    origin: Origin = "generated"


class AiLesson(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    explanation: str = Field(min_length=1, max_length=8000)
    origin: Origin = "generated"
    source_references: list[AiSourceReference] = Field(
        default_factory=list, alias="sourceReferences"
    )
    examples: list[AiExample] = Field(default_factory=list)


class AiFlashcard(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    answer: str = Field(min_length=1, max_length=2000)
    origin: Origin = "generated"
    source_references: list[AiSourceReference] = Field(
        default_factory=list, alias="sourceReferences"
    )
    source_page: int | None = Field(default=None, alias="sourcePage", ge=1)


class AiQuizOption(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class AiQuizQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    options: list[AiQuizOption] = Field(min_length=2, max_length=6)
    correct_option_index: int = Field(alias="correctOptionIndex", ge=0)
    explanation: str = Field(min_length=1, max_length=2000)


class AiQuiz(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    questions: list[AiQuizQuestion] = Field(min_length=1, max_length=MAX_QUESTIONS)


class AiOutput(BaseModel):
    topics: list[str] = Field(default_factory=list, max_length=MAX_LESSONS)
    lessons: list[AiLesson] = Field(min_length=1, max_length=MAX_LESSONS)
    flashcards: list[AiFlashcard] = Field(min_length=1, max_length=MAX_FLASHCARDS)
    quizzes: list[AiQuiz] = Field(min_length=1, max_length=1)


@dataclass(frozen=True)
class GeneratedContent:
    """Contenido ya validado y con identificadores estables."""

    topics: list[dict[str, Any]]
    lessons: list[dict[str, Any]]
    flashcards: list[dict[str, Any]]
    quizzes: list[dict[str, Any]]

    def as_payload(self) -> dict[str, Any]:
        return {
            "topics": self.topics,
            "lessons": self.lessons,
            "flashcards": self.flashcards,
            "quizzes": self.quizzes,
        }


class AiProvider(Protocol):
    """Contrato mínimo que el pipeline necesita de cualquier proveedor."""

    def generate(self, *, title: str, text: str, language: str) -> GeneratedContent: ...


def _topic(title: str, index: int) -> dict[str, Any]:
    return {"id": str(uuid.uuid4()), "title": title, "order": index}


def build_generated_content(data: dict[str, Any]) -> GeneratedContent:
    """Valida la salida del modelo, aplica los límites y asigna UUIDs.

    Lanza `ValueError` si la estructura no sirve para el contrato; el proveedor
    lo trata como salida inválida y reintenta.
    """
    try:
        output = AiOutput.model_validate(data)
    except ValidationError as exc:
        raise ValueError(f"Salida de IA inválida: {exc}") from exc

    lessons: list[dict[str, Any]] = []
    for lesson in output.lessons[:MAX_LESSONS]:
        lessons.append(
            {
                "id": str(uuid.uuid4()),
                "title": lesson.title.strip(),
                "explanation": lesson.explanation.strip(),
                "origin": lesson.origin,
                "sourceReferences": [
                    reference.model_dump(mode="json") for reference in lesson.source_references[:5]
                ],
                "examples": [example.model_dump(mode="json") for example in lesson.examples[:3]],
            }
        )

    flashcards: list[dict[str, Any]] = []
    for flashcard in output.flashcards[:MAX_FLASHCARDS]:
        # El contrato pide que cada tarjeta cite su fragmento.
        references = [
            reference.model_dump(mode="json") for reference in flashcard.source_references[:3]
        ]
        if not references:
            raise ValueError("Cada tarjeta debe citar al menos un fragmento del material.")
        source_page = flashcard.source_page or references[0].get("page")
        flashcards.append(
            {
                "id": str(uuid.uuid4()),
                "question": flashcard.question.strip(),
                "answer": flashcard.answer.strip(),
                "origin": flashcard.origin,
                "sourceReferences": references,
                "sourcePage": source_page,
            }
        )

    quizzes: list[dict[str, Any]] = []
    for quiz in output.quizzes[:1]:
        questions: list[dict[str, Any]] = []
        for question in quiz.questions[:MAX_QUESTIONS]:
            options = [
                {
                    "optionId": chr(ord("a") + index),
                    "text": option.text.strip(),
                }
                for index, option in enumerate(question.options)
            ]
            if question.correct_option_index >= len(options):
                raise ValueError("La respuesta correcta no está entre las opciones.")
            questions.append(
                {
                    "id": str(uuid.uuid4()),
                    "type": "multiple_choice",
                    "question": question.question.strip(),
                    "options": options,
                    "correctOptionIds": [options[question.correct_option_index]["optionId"]],
                    "explanation": question.explanation.strip(),
                }
            )
        quizzes.append(
            {
                "id": str(uuid.uuid4()),
                "title": quiz.title.strip(),
                "questions": questions,
            }
        )

    topics = [
        _topic(title.strip(), index)
        for index, title in enumerate(output.topics[:MAX_LESSONS])
        if title.strip()
    ]
    if not topics:
        topics = [_topic(lesson["title"], index) for index, lesson in enumerate(lessons)]

    return GeneratedContent(
        topics=topics,
        lessons=lessons,
        flashcards=flashcards,
        quizzes=quizzes,
    )


def _prompt(*, title: str, text: str, language: str) -> str:
    instructions = (
        "Genera material de estudio en español."
        if language == "es"
        else "Generate study material in English."
    )
    schema = {
        "topics": ["tema"],
        "lessons": [
            {
                "title": "título",
                "explanation": "explicación",
                "origin": "extracted",
                "sourceReferences": [
                    {"page": 1, "quote": "fragmento literal del material", "origin": "extracted"}
                ],
                "examples": [{"title": "ejemplo", "content": "texto", "origin": "generated"}],
            }
        ],
        "flashcards": [
            {
                "question": "pregunta",
                "answer": "respuesta",
                "origin": "extracted",
                "sourceReferences": [
                    {"page": 1, "quote": "fragmento literal del material", "origin": "extracted"}
                ],
                "sourcePage": 1,
            }
        ],
        "quizzes": [
            {
                "title": "título del cuestionario",
                "questions": [
                    {
                        "question": "pregunta",
                        "options": [{"text": "opción A"}, {"text": "opción B"}],
                        "correctOptionIndex": 0,
                        "explanation": "por qué es correcta",
                    }
                ],
            }
        ],
    }
    return (
        f"{instructions}\n"
        "Devuelve únicamente un objeto JSON válido, sin texto adicional ni bloques "
        "de código. Prohibido inventar datos que no aparezcan en el material. "
        "Cada lección y cada tarjeta deben incluir al menos una cita literal del "
        "material en sourceReferences; si el material no indica la página, usa 1.\n"
        f"Límites: máximo {MAX_LESSONS} lecciones, {MAX_FLASHCARDS} tarjetas y "
        f"{MAX_QUESTIONS} preguntas en un solo cuestionario. Cada pregunta debe "
        "tener entre 2 y 6 opciones y exactamente una correcta.\n"
        f"Material: {title}\n"
        f"Esquema exacto:\n{json.dumps(schema, ensure_ascii=False)}\n"
        f"Contenido:\n{text}"
    )


class GeminiProvider:
    """Cliente REST de Gemini con reintentos y salida JSON validada."""

    def __init__(self, session: requests.Session | None = None) -> None:
        self.settings = get_settings()
        self.session = session or requests.Session()

    def _call(self, prompt: str) -> str:
        if not self.settings.gemini_api_key:
            raise AiError(
                "AI_NOT_CONFIGURED",
                "GEMINI_API_KEY no está configurada.",
                retryable=False,
            )
        url = (
            f"{self.settings.gemini_base_url.rstrip('/')}/models/"
            f"{self.settings.gemini_model}:generateContent"
        )
        payload = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
                "maxOutputTokens": 8192,
            },
        }
        try:
            response = self.session.post(
                url,
                params={"key": self.settings.gemini_api_key},
                json=payload,
                timeout=self.settings.ai_timeout_seconds,
            )
        except requests.RequestException as exc:
            raise AiError(
                "AI_UNAVAILABLE",
                "No se pudo contactar al proveedor de IA.",
                retryable=True,
            ) from exc

        if response.status_code == 429:
            raise AiError(
                "AI_RATE_LIMITED",
                "El proveedor de IA limitó las solicitudes.",
                retryable=True,
            )
        if response.status_code >= 500:
            raise AiError(
                "AI_UNAVAILABLE",
                "El proveedor de IA no está disponible.",
                retryable=True,
            )
        if response.status_code >= 400:
            LOGGER.error("Gemini respondió %s: %s", response.status_code, response.text[:500])
            raise AiError(
                "AI_UNAVAILABLE",
                "El proveedor de IA rechazó la solicitud.",
                retryable=False,
            )

        try:
            body = response.json()
            parts = body["candidates"][0]["content"]["parts"]
            return "".join(str(part.get("text", "")) for part in parts)
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise AiError(
                "AI_INVALID_OUTPUT",
                "El proveedor de IA devolvió una respuesta vacía.",
                retryable=True,
            ) from exc

    def generate(self, *, title: str, text: str, language: str) -> GeneratedContent:
        prompt = _prompt(title=title, text=text, language=language)
        last_error: AiError | None = None
        for attempt in range(self.settings.ai_max_attempts):
            try:
                raw = self._call(prompt).strip()
                if raw.startswith("```"):
                    raw = raw.strip("`")
                    raw = raw.removeprefix("json").strip()
                return build_generated_content(json.loads(raw))
            except AiError as exc:
                last_error = exc
                if not exc.retryable:
                    raise
                LOGGER.warning("Fallo temporal de IA (%s), intento %s", exc.code, attempt + 1)
            except (json.JSONDecodeError, ValueError) as exc:
                last_error = AiError(
                    "AI_INVALID_OUTPUT",
                    "El proveedor de IA devolvió un JSON que no cumple el esquema.",
                    retryable=True,
                )
                LOGGER.warning("Salida de IA inválida en el intento %s: %s", attempt + 1, exc)
            if attempt + 1 < self.settings.ai_max_attempts:
                time.sleep(self.settings.ai_retry_base_seconds * (2**attempt))
        assert last_error is not None
        raise last_error
