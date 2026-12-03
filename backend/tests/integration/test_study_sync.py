"""Pruebas de integración de sesiones de estudio y del estado de sincronización."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient

from app.core.signing import encode_signed_token
from app.shared.sync import SYNC_TOKEN_TYPE


def _session(session_id: str, **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": session_id,
        "mode": "pomodoro",
        "plannedMinutes": 25,
        "pausedSeconds": 60,
        "startedAt": "2026-12-03T01:00:00Z",
        "endedAt": "2026-12-03T01:26:00Z",
        "timeZone": "America/Monterrey",
    }
    payload.update(overrides)
    return payload


def _create_session(
    client: TestClient,
    headers: dict[str, str],
    session_id: str,
    **overrides: Any,
) -> Any:
    return client.post(
        "/api/v1/study-sessions",
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
        json=_session(session_id, **overrides),
    )


def test_crear_sesion_calcula_la_duracion_neta(
    client: TestClient,
    usuario: dict[str, Any],
) -> None:
    headers = usuario["headers"]
    session_id = str(uuid.uuid4())
    key = str(uuid.uuid4())

    created = client.post(
        "/api/v1/study-sessions",
        headers={**headers, "Idempotency-Key": key},
        json=_session(session_id),
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["session"]["durationMinutes"] == 25
    assert body["session"]["status"] == "accepted"
    assert body["session"]["version"] == 1
    assert body["rewardResult"]["status"] == "confirmed"
    assert body["rewardResult"]["xpAwarded"] == 50
    assert body["rewardResult"]["gemsAwarded"] == 25
    assert body["rewardResult"]["wallet"] == {"xp": 50, "gems": 25}

    replay = client.post(
        "/api/v1/study-sessions",
        headers={**headers, "Idempotency-Key": key},
        json=_session(session_id),
    )
    assert replay.status_code == 201
    assert replay.json() == body

    detail = client.get(f"/api/v1/study-sessions/{session_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["id"] == session_id

    listing = client.get("/api/v1/study-sessions", headers=headers)
    assert [item["id"] for item in listing.json()["items"]] == [session_id]


def test_una_sesion_sin_materia_valida_es_valida(
    client: TestClient, usuario: dict[str, Any]
) -> None:
    headers = usuario["headers"]

    created = _create_session(
        client,
        headers,
        str(uuid.uuid4()),
        subjectId=str(uuid.uuid4()),
    )

    assert created.status_code == 422
    assert created.json()["details"]["errors"][0]["field"] == "subjectId"


def test_el_intervalo_invalido_se_rechaza(client: TestClient, usuario: dict[str, Any]) -> None:
    headers = usuario["headers"]

    negative = _create_session(
        client,
        headers,
        str(uuid.uuid4()),
        startedAt="2026-12-03T02:00:00Z",
        endedAt="2026-12-03T01:00:00Z",
    )
    assert negative.status_code == 422
    assert negative.json()["code"] == "VALIDATION_ERROR"

    paused = _create_session(client, headers, str(uuid.uuid4()), pausedSeconds=7200)
    assert paused.status_code == 422

    missing_key = client.post(
        "/api/v1/study-sessions",
        headers=headers,
        json=_session(str(uuid.uuid4())),
    )
    assert missing_key.status_code == 422


def test_las_estadisticas_agrupan_por_modo_materia_y_dia(
    client: TestClient,
    usuario: dict[str, Any],
) -> None:
    headers = usuario["headers"]
    subject_id = str(uuid.uuid4())
    client.post(
        "/api/v1/subjects",
        headers=headers,
        json={"id": subject_id, "name": "Historia"},
    )

    _create_session(client, headers, str(uuid.uuid4()), subjectId=subject_id)
    _create_session(
        client,
        headers,
        str(uuid.uuid4()),
        mode="free",
        plannedMinutes=None,
        pausedSeconds=0,
        startedAt="2026-12-04T01:00:00Z",
        endedAt="2026-12-04T01:30:00Z",
    )

    stats = client.get("/api/v1/study-sessions/statistics", headers=headers)
    assert stats.status_code == 200, stats.text
    body = stats.json()
    assert body["totalSessions"] == 2
    assert body["totalMinutes"] == 55
    assert body["averageMinutes"] == 27.5
    assert body["byMode"] == {
        "pomodoro": {"sessions": 1, "minutes": 25},
        "free": {"sessions": 1, "minutes": 30},
    }
    assert body["bySubject"] == [
        {"subjectId": None, "sessions": 1, "minutes": 30},
        {"subjectId": subject_id, "sessions": 1, "minutes": 25},
    ]
    # `startedAt` es UTC; en America/Monterrey (UTC-6) la primera sesión es del día 2.
    assert body["daily"] == [
        {"date": "2026-12-02", "sessions": 1, "minutes": 25},
        {"date": "2026-12-03", "sessions": 1, "minutes": 30},
    ]


def test_las_sesiones_estan_aisladas_por_usuario(
    client: TestClient,
    usuario: dict[str, Any],
    otro_usuario: dict[str, Any],
) -> None:
    session_id = str(uuid.uuid4())
    assert _create_session(client, usuario["headers"], session_id).status_code == 201

    assert (
        client.get(
            f"/api/v1/study-sessions/{session_id}",
            headers=otro_usuario["headers"],
        ).status_code
        == 404
    )

    stats = client.get("/api/v1/study-sessions/statistics", headers=otro_usuario["headers"])
    assert stats.status_code == 200
    assert stats.json()["totalSessions"] == 0

    assert (
        client.get("/api/v1/study-sessions", headers=otro_usuario["headers"]).json()["items"] == []
    )


def test_el_estado_de_sincronizacion_ordena_las_colecciones(
    client: TestClient,
    usuario: dict[str, Any],
) -> None:
    headers = usuario["headers"]

    response = client.get("/api/v1/sync/state", headers=headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert [item["name"] for item in body["collections"]] == [
        "semesters",
        "subjects",
        "tasks",
        "study-sessions",
        "materials",
    ]
    assert [item["order"] for item in body["collections"]] == [1, 2, 3, 4, 5]
    assert body["syncRunToken"]
    assert body["expiresAt"] > body["serverTime"]

    # El token de corrida sirve como parámetro de las listas.
    tasks = client.get(
        "/api/v1/tasks",
        headers=headers,
        params={"syncRun": body["syncRunToken"]},
    )
    assert tasks.status_code == 200, tasks.text


def test_la_sincronizacion_incremental_devuelve_lapidas(
    client: TestClient,
    usuario: dict[str, Any],
) -> None:
    headers = usuario["headers"]
    subject_id = str(uuid.uuid4())
    task_id = str(uuid.uuid4())
    client.post(
        "/api/v1/subjects",
        headers=headers,
        json={"id": subject_id, "name": "Química"},
    )
    client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "id": task_id,
            "title": "Leer capítulo",
            "subjectId": subject_id,
            "allDay": True,
            "timeZone": "UTC",
            "priority": "medium",
        },
    )

    full_tasks = client.get("/api/v1/tasks", headers=headers).json()
    full_subjects = client.get("/api/v1/subjects", headers=headers).json()
    assert full_tasks["items"][0]["deletedAt"] is None

    client.delete(f"/api/v1/tasks/{task_id}", headers=headers)
    client.delete(f"/api/v1/subjects/{subject_id}", headers=headers)

    delta_tasks = client.get(
        "/api/v1/tasks",
        headers=headers,
        params={"syncToken": full_tasks["syncToken"]},
    ).json()
    assert [item["id"] for item in delta_tasks["items"]] == [task_id]
    assert delta_tasks["items"][0]["deletedAt"] is not None

    delta_subjects = client.get(
        "/api/v1/subjects",
        headers=headers,
        params={"syncToken": full_subjects["syncToken"]},
    ).json()
    assert [item["id"] for item in delta_subjects["items"]] == [subject_id]
    assert delta_subjects["items"][0]["deletedAt"] is not None

    # La lista completa ya no los muestra.
    assert client.get("/api/v1/tasks", headers=headers).json()["items"] == []
    assert client.get("/api/v1/subjects", headers=headers).json()["items"] == []


def test_un_sync_token_vencido_responde_gone(
    client: TestClient,
    usuario: dict[str, Any],
) -> None:
    expired = encode_signed_token(
        subject=uuid.UUID(usuario["id"]),
        token_type=SYNC_TOKEN_TYPE,
        issued_at=datetime.now(UTC) - timedelta(days=60),
        expires_at=datetime.now(UTC) - timedelta(days=30),
    )

    response = client.get(
        "/api/v1/tasks",
        headers=usuario["headers"],
        params={"syncToken": expired},
    )

    assert response.status_code == 410
    assert response.json()["code"] == "SYNC_EXPIRED"
    assert response.json()["details"]["reason"] == "SYNC_TOKEN_EXPIRED"
