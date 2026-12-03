"""Pruebas de los esquemas de la Fase 4: tareas, estudio y académicos."""

from __future__ import annotations

import uuid

import pytest
from pydantic import ValidationError

from app.modules.academics.schemas import SemesterInput
from app.modules.study.schemas import StudySessionInput
from app.modules.tasks.schemas import SubtaskInput, TaskInput

TASK_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")


def _task(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "id": str(TASK_ID),
        "title": "Resolver ejercicios",
        "allDay": False,
        "dueTime": "18:30",
        "timeZone": "America/Monterrey",
        "priority": "high",
    }
    payload.update(overrides)
    return payload


def test_la_tarea_acepta_camel_case_y_guarda_hora_local() -> None:
    task = TaskInput.model_validate(_task())

    assert task.title == "Resolver ejercicios"
    assert task.due_time == "18:30"
    assert task.subtasks == []


def test_una_tarea_de_todo_el_dia_no_admite_due_time() -> None:
    with pytest.raises(ValidationError, match="dueTime"):
        TaskInput.model_validate(_task(allDay=True))


def test_due_time_debe_tener_formato_de_24_horas() -> None:
    with pytest.raises(ValidationError):
        TaskInput.model_validate(_task(dueTime="25:00"))

    with pytest.raises(ValidationError):
        TaskInput.model_validate(_task(dueTime="7:05"))


def test_no_se_repiten_ids_de_subtareas_en_la_misma_tarea() -> None:
    subtask = {"id": str(uuid.uuid4()), "title": "Capítulo 1"}

    with pytest.raises(ValidationError, match="subtarea"):
        TaskInput.model_validate(_task(subtasks=[subtask, subtask]))


def test_el_titulo_no_puede_quedar_en_blanco() -> None:
    with pytest.raises(ValidationError):
        SubtaskInput.model_validate({"id": str(uuid.uuid4()), "title": "   "})


def test_el_semestre_exige_fechas_en_orden() -> None:
    with pytest.raises(ValidationError):
        SemesterInput.model_validate(
            {
                "id": str(uuid.uuid4()),
                "name": "Semestre",
                "startDate": "2026-06-01",
                "endDate": "2026-01-01",
            }
        )


def test_la_sesion_de_estudio_exige_un_intervalo_positivo() -> None:
    base = {
        "id": str(uuid.uuid4()),
        "mode": "pomodoro",
        "pausedSeconds": 0,
        "startedAt": "2026-12-03T01:00:00Z",
        "endedAt": "2026-12-03T01:25:00Z",
        "timeZone": "America/Monterrey",
    }
    assert StudySessionInput.model_validate(base).planned_minutes is None

    with pytest.raises(ValidationError, match="endedAt"):
        StudySessionInput.model_validate(
            {**base, "startedAt": "2026-12-03T02:00:00Z", "endedAt": "2026-12-03T01:00:00Z"}
        )

    with pytest.raises(ValidationError, match="pausedSeconds"):
        StudySessionInput.model_validate({**base, "pausedSeconds": 7200})


def test_la_zona_horaria_debe_ser_iana() -> None:
    with pytest.raises(ValidationError):
        TaskInput.model_validate(_task(timeZone="Marte/Olympus"))

    # Caracteres de control: en Windows `zoneinfo` intenta abrir una ruta
    # inválida y lanza OSError. Debe traducirse a un error de validación (422).
    with pytest.raises(ValidationError):
        TaskInput.model_validate(_task(timeZone="\x1b?,??4"))

    with pytest.raises(ValidationError):
        StudySessionInput.model_validate(
            {
                "id": str(uuid.uuid4()),
                "mode": "free",
                "pausedSeconds": 0,
                "startedAt": "2026-12-03T01:00:00Z",
                "endedAt": "2026-12-03T01:25:00Z",
                "timeZone": "Marte/Olympus",
            }
        )
