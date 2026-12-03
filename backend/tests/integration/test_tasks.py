"""Pruebas de integración de tareas, subtareas y sus cambios de estado."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi.testclient import TestClient


def _task(task_id: str, **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": task_id,
        "title": "Resolver ejercicios",
        "allDay": False,
        "dueDate": "2026-12-10",
        "dueTime": "18:30",
        "timeZone": "America/Monterrey",
        "priority": "high",
    }
    payload.update(overrides)
    return payload


def _subtask(title: str = "Capítulo 1") -> dict[str, Any]:
    return {"id": str(uuid.uuid4()), "title": title, "completed": False}


def _complete(
    client: TestClient,
    headers: dict[str, str],
    task_id: str,
    key: str,
    *,
    completed_at: str = "2026-12-03T02:00:00Z",
) -> Any:
    return client.patch(
        f"/api/v1/tasks/{task_id}/complete",
        headers={**headers, "Idempotency-Key": key},
        json={"completedAt": completed_at, "timeZone": "America/Monterrey"},
    )


def test_crud_de_tarea_con_subtareas(client: TestClient, usuario: dict[str, Any]) -> None:
    headers = usuario["headers"]
    task_id = str(uuid.uuid4())
    subtask = _subtask()

    created = client.post("/api/v1/tasks", headers=headers, json=_task(task_id, subtasks=[subtask]))
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["status"] == "pending"
    assert body["dueTime"] == "18:30"
    assert [item["id"] for item in body["subtasks"]] == [subtask["id"]]
    assert body["rewardedAt"] is None

    detail = client.get(f"/api/v1/tasks/{task_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.headers["ETag"] == '"1"'

    # La lista enviada reemplaza la guardada: la subtarea ausente se borra.
    updated = client.put(
        f"/api/v1/tasks/{task_id}",
        headers={**headers, "If-Match": detail.headers["ETag"]},
        json=_task(task_id, allDay=True, dueTime=None, subtasks=[]),
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["allDay"] is True
    assert updated.json()["dueTime"] is None
    assert updated.json()["subtasks"] == []
    assert updated.json()["version"] == 2

    stale = client.put(
        f"/api/v1/tasks/{task_id}",
        headers={**headers, "If-Match": detail.headers["ETag"]},
        json=_task(task_id, subtasks=[]),
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "VERSION_CONFLICT"
    assert stale.json()["details"]["resource"]["id"] == task_id

    assert client.delete(f"/api/v1/tasks/{task_id}", headers=headers).status_code == 204
    assert client.get(f"/api/v1/tasks/{task_id}", headers=headers).status_code == 404


def test_completar_y_reabrir_son_idempotentes(
    client: TestClient,
    usuario: dict[str, Any],
) -> None:
    headers = usuario["headers"]
    task_id = str(uuid.uuid4())
    client.post("/api/v1/tasks", headers=headers, json=_task(task_id))

    key = str(uuid.uuid4())
    completed = _complete(client, headers, task_id, key)
    assert completed.status_code == 200, completed.text
    assert completed.json()["task"]["status"] == "completed"
    assert completed.json()["task"]["completedAt"] == "2026-12-03T02:00:00Z"
    assert completed.json()["task"]["rewardedAt"] is not None
    reward = completed.json()["rewardResult"]
    assert reward["status"] == "confirmed"
    assert reward["xpAwarded"] == 20
    assert reward["gemsAwarded"] == 10
    assert reward["wallet"] == {"xp": 20, "gems": 10}

    replay = _complete(client, headers, task_id, key)
    assert replay.status_code == 200
    assert replay.json() == completed.json()

    reused = _complete(client, headers, task_id, key, completed_at="2026-12-04T02:00:00Z")
    assert reused.status_code == 409
    assert reused.json()["code"] == "CONFLICT"
    assert reused.json()["details"]["reason"] == "IDEMPOTENCY_KEY_REUSED"

    missing_key = client.patch(
        f"/api/v1/tasks/{task_id}/complete",
        headers=headers,
        json={"completedAt": "2026-12-03T02:00:00Z", "timeZone": "UTC"},
    )
    assert missing_key.status_code == 422

    reopened = client.patch(
        f"/api/v1/tasks/{task_id}/reopen",
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
    )
    assert reopened.status_code == 200, reopened.text
    assert reopened.json()["task"]["status"] == "pending"
    assert reopened.json()["task"]["completedAt"] is None
    assert reopened.json()["task"]["rewardedAt"] is not None

    # Volver a completar no duplica el premio.
    second = _complete(client, headers, task_id, str(uuid.uuid4()))
    assert second.status_code == 200
    assert second.json()["rewardResult"]["status"] == "not_granted"
    assert second.json()["rewardResult"]["reason"] == "ALREADY_REWARDED"
    assert second.json()["rewardResult"]["wallet"] == {"xp": 20, "gems": 10}


def test_completar_una_tarea_eliminada_responde_gone(
    client: TestClient,
    usuario: dict[str, Any],
) -> None:
    headers = usuario["headers"]
    task_id = str(uuid.uuid4())
    client.post("/api/v1/tasks", headers=headers, json=_task(task_id))
    client.delete(f"/api/v1/tasks/{task_id}", headers=headers)

    response = _complete(client, headers, task_id, str(uuid.uuid4()))

    assert response.status_code == 410
    assert response.json()["code"] == "RESOURCE_DELETED"
    assert response.json()["details"]["resourceId"] == task_id


def test_las_subtareas_tienen_ruta_propia(client: TestClient, usuario: dict[str, Any]) -> None:
    headers = usuario["headers"]
    task_id = str(uuid.uuid4())
    client.post("/api/v1/tasks", headers=headers, json=_task(task_id))

    subtask_id = str(uuid.uuid4())
    created = client.post(
        f"/api/v1/tasks/{task_id}/subtasks",
        headers=headers,
        json={"id": subtask_id, "title": "Capítulo 2"},
    )
    assert created.status_code == 201, created.text
    assert created.json()["version"] == 1

    updated = client.put(
        f"/api/v1/tasks/{task_id}/subtasks/{subtask_id}",
        headers={**headers, "If-Match": '"1"'},
        json={"id": subtask_id, "title": "Capítulo 2", "completed": True},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["completed"] is True
    assert updated.json()["version"] == 2

    stale = client.put(
        f"/api/v1/tasks/{task_id}/subtasks/{subtask_id}",
        headers={**headers, "If-Match": '"1"'},
        json={"id": subtask_id, "title": "Otra vez", "completed": False},
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "VERSION_CONFLICT"

    assert (
        client.delete(
            f"/api/v1/tasks/{task_id}/subtasks/{subtask_id}",
            headers=headers,
        ).status_code
        == 204
    )
    assert client.get(f"/api/v1/tasks/{task_id}", headers=headers).json()["subtasks"] == []


def test_las_listas_filtran_por_estado_y_materia(
    client: TestClient,
    usuario: dict[str, Any],
) -> None:
    headers = usuario["headers"]
    subject_id = str(uuid.uuid4())
    client.post(
        "/api/v1/subjects",
        headers=headers,
        json={"id": subject_id, "name": "Álgebra"},
    )

    pending_id = str(uuid.uuid4())
    completed_id = str(uuid.uuid4())
    client.post(
        "/api/v1/tasks",
        headers=headers,
        json=_task(pending_id, subjectId=subject_id),
    )
    client.post("/api/v1/tasks", headers=headers, json=_task(completed_id))
    _complete(client, headers, completed_id, str(uuid.uuid4()))

    pending = client.get("/api/v1/tasks", headers=headers, params={"status": "pending"})
    assert [item["id"] for item in pending.json()["items"]] == [pending_id]

    completed = client.get("/api/v1/tasks", headers=headers, params={"status": "completed"})
    assert [item["id"] for item in completed.json()["items"]] == [completed_id]

    by_subject = client.get("/api/v1/tasks", headers=headers, params={"subjectId": subject_id})
    assert [item["id"] for item in by_subject.json()["items"]] == [pending_id]


def test_la_paginacion_por_cursor_recorre_todas_las_tareas(
    client: TestClient,
    usuario: dict[str, Any],
) -> None:
    headers = usuario["headers"]
    created = []
    for index in range(3):
        task_id = str(uuid.uuid4())
        created.append(task_id)
        response = client.post(
            "/api/v1/tasks",
            headers=headers,
            json=_task(task_id, title=f"Tarea {index}"),
        )
        assert response.status_code == 201, response.text

    first = client.get("/api/v1/tasks", headers=headers, params={"limit": 2})
    first_body = first.json()
    assert len(first_body["items"]) == 2
    assert first_body["hasMore"] is True
    assert first_body["nextCursor"]

    second = client.get(
        "/api/v1/tasks",
        headers=headers,
        params={"limit": 2, "cursor": first_body["nextCursor"]},
    )
    second_body = second.json()
    assert len(second_body["items"]) == 1
    assert second_body["hasMore"] is False
    assert second_body["nextCursor"] is None

    assert {item["id"] for item in first_body["items"] + second_body["items"]} == set(created)


def test_el_cursor_no_sirve_para_otra_coleccion(
    client: TestClient,
    usuario: dict[str, Any],
) -> None:
    headers = usuario["headers"]
    for index in range(3):
        client.post(
            "/api/v1/tasks",
            headers=headers,
            json=_task(str(uuid.uuid4()), title=f"Tarea {index}"),
        )

    tasks = client.get("/api/v1/tasks", headers=headers, params={"limit": 1}).json()
    reused = client.get(
        "/api/v1/subjects",
        headers=headers,
        params={"cursor": tasks["nextCursor"]},
    )

    assert reused.status_code == 422
    assert reused.json()["code"] == "VALIDATION_ERROR"


def test_una_tarea_no_puede_usar_la_materia_de_otro_usuario(
    client: TestClient,
    usuario: dict[str, Any],
    otro_usuario: dict[str, Any],
) -> None:
    subject_id = str(uuid.uuid4())
    client.post(
        "/api/v1/subjects",
        headers=usuario["headers"],
        json={"id": subject_id, "name": "Privada"},
    )

    response = client.post(
        "/api/v1/tasks",
        headers=otro_usuario["headers"],
        json=_task(str(uuid.uuid4()), subjectId=subject_id),
    )

    assert response.status_code == 422
    assert response.json()["details"]["errors"][0]["field"] == "subjectId"

    assert client.get("/api/v1/tasks", headers=otro_usuario["headers"]).json()["items"] == []
