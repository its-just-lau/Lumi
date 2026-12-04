"""Pruebas unitarias del contenido de IA y del mensaje de la cola."""

from __future__ import annotations

import uuid

import pytest

from app.integrations.ai import build_generated_content
from app.integrations.rabbitmq import job_message
from app.modules.materials.entities import ProcessingStage
from app.workers.material_pipeline import stage_progress


def _payload() -> dict:
    reference = {"page": 1, "quote": "La célula es la unidad de la vida.", "origin": "extracted"}
    return {
        "topics": ["La célula"],
        "lessons": [
            {
                "title": "La célula",
                "explanation": "Es la unidad básica.",
                "origin": "extracted",
                "sourceReferences": [reference],
                "examples": [],
            }
        ],
        "flashcards": [
            {
                "question": "¿Qué es la célula?",
                "answer": "La unidad básica.",
                "origin": "extracted",
                "sourceReferences": [reference],
                "sourcePage": 1,
            }
        ],
        "quizzes": [
            {
                "title": "Cuestionario",
                "questions": [
                    {
                        "question": "¿Cuál es la unidad básica?",
                        "options": [{"text": "La célula"}, {"text": "El átomo"}],
                        "correctOptionIndex": 0,
                        "explanation": "El material lo indica.",
                    }
                ],
            }
        ],
    }


def test_contenido_valido_asigna_identificadores_y_opciones() -> None:
    content = build_generated_content(_payload())

    assert len(content.lessons) == 1
    assert len(content.flashcards) == 1
    assert len(content.quizzes) == 1
    uuid.UUID(content.lessons[0]["id"])
    uuid.UUID(content.flashcards[0]["id"])
    uuid.UUID(content.quizzes[0]["id"])
    assert content.quizzes[0]["questions"][0]["correctOptionIds"] == ["a"]
    assert [option["optionId"] for option in content.quizzes[0]["questions"][0]["options"]] == [
        "a",
        "b",
    ]


def test_tarjeta_sin_cita_es_invalida() -> None:
    payload = _payload()
    payload["flashcards"][0]["sourceReferences"] = []

    with pytest.raises(ValueError, match="citar"):
        build_generated_content(payload)


def test_respuesta_correcta_fuera_de_rango_es_invalida() -> None:
    payload = _payload()
    payload["quizzes"][0]["questions"][0]["correctOptionIndex"] = 5

    with pytest.raises(ValueError, match="respuesta correcta"):
        build_generated_content(payload)


def test_salida_vacia_es_invalida() -> None:
    with pytest.raises(ValueError, match="Salida de IA inválida"):
        build_generated_content({})


def test_mensaje_de_cola_tiene_los_campos_acordados() -> None:
    message = job_message(
        job_id=uuid.uuid4(),
        material_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        language="es",
    )

    assert set(message) == {"jobId", "materialId", "userId", "language", "attempts"}
    assert message["attempts"] == 0


def test_progreso_por_etapa() -> None:
    assert stage_progress(ProcessingStage.FILE_VALIDATION) == 10
    assert stage_progress(ProcessingStage.CONTENT_GENERATION) == 70
    assert stage_progress(ProcessingStage.INDEXING) == 90
