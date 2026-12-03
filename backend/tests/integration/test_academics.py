"""Pruebas de integración de semestres y materias.

Requieren `TEST_DATABASE_URL`; el fixture de `tests/integration/conftest.py`
borra y recrea el esquema.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi.testclient import TestClient


def _semester(semester_id: str, name: str = "Semestre 2026") -> dict[str, Any]:
    return {
        "id": semester_id,
        "name": name,
        "startDate": "2026-08-01",
        "endDate": "2026-12-15",
    }


def test_crud_de_semestre_con_etag(client: TestClient, usuario: dict[str, Any]) -> None:
    headers = usuario["headers"]
    semester_id = str(uuid.uuid4())

    created = client.post("/api/v1/semesters", headers=headers, json=_semester(semester_id))
    assert created.status_code == 201, created.text
    assert created.json()["name"] == "Semestre 2026"
    assert created.json()["version"] == 1

    detail = client.get(f"/api/v1/semesters/{semester_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.headers["ETag"] == '"1"'

    updated = client.put(
        f"/api/v1/semesters/{semester_id}",
        headers={**headers, "If-Match": detail.headers["ETag"]},
        json=_semester(semester_id, "Semestre actualizado"),
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "Semestre actualizado"
    assert updated.json()["version"] == 2
    assert updated.headers["ETag"] == '"2"'

    stale = client.put(
        f"/api/v1/semesters/{semester_id}",
        headers={**headers, "If-Match": detail.headers["ETag"]},
        json=_semester(semester_id, "Otra versión"),
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "VERSION_CONFLICT"
    assert stale.json()["details"]["resource"]["name"] == "Semestre actualizado"

    listing = client.get("/api/v1/semesters", headers=headers)
    assert listing.status_code == 200
    body = listing.json()
    assert [item["id"] for item in body["items"]] == [semester_id]
    assert body["hasMore"] is False
    assert body["nextCursor"] is None
    assert body["syncToken"]

    deleted = client.delete(f"/api/v1/semesters/{semester_id}", headers=headers)
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/semesters/{semester_id}", headers=headers).status_code == 404
    # El borrado lógico es idempotente.
    assert client.delete(f"/api/v1/semesters/{semester_id}", headers=headers).status_code == 204


def test_un_id_repetido_devuelve_conflicto(client: TestClient, usuario: dict[str, Any]) -> None:
    headers = usuario["headers"]
    semester_id = str(uuid.uuid4())

    assert (
        client.post("/api/v1/semesters", headers=headers, json=_semester(semester_id)).status_code
        == 201
    )
    duplicated = client.post("/api/v1/semesters", headers=headers, json=_semester(semester_id))

    assert duplicated.status_code == 409
    assert duplicated.json()["code"] == "CONFLICT"
    assert duplicated.json()["details"]["reason"] == "ID_ALREADY_EXISTS"


def test_la_materia_valida_el_semestre_y_el_color(
    client: TestClient,
    usuario: dict[str, Any],
) -> None:
    headers = usuario["headers"]
    semester_id = str(uuid.uuid4())
    client.post("/api/v1/semesters", headers=headers, json=_semester(semester_id))

    subject_id = str(uuid.uuid4())
    created = client.post(
        "/api/v1/subjects",
        headers=headers,
        json={
            "id": subject_id,
            "name": "Cálculo",
            "description": "Límites y derivadas",
            "color": "#00B894",
            "semesterId": semester_id,
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "active"
    assert created.json()["semesterId"] == semester_id

    unknown_semester = client.post(
        "/api/v1/subjects",
        headers=headers,
        json={"id": str(uuid.uuid4()), "name": "Física", "semesterId": str(uuid.uuid4())},
    )
    assert unknown_semester.status_code == 422
    assert unknown_semester.json()["code"] == "VALIDATION_ERROR"
    assert unknown_semester.json()["details"]["errors"][0]["field"] == "semesterId"

    bad_color = client.post(
        "/api/v1/subjects",
        headers=headers,
        json={"id": str(uuid.uuid4()), "name": "Física", "color": ""},
    )
    assert bad_color.status_code == 422


def test_las_materias_y_semestres_estan_aislados_por_usuario(
    client: TestClient,
    usuario: dict[str, Any],
    otro_usuario: dict[str, Any],
) -> None:
    semester_id = str(uuid.uuid4())
    client.post(
        "/api/v1/semesters",
        headers=usuario["headers"],
        json=_semester(semester_id),
    )

    assert (
        client.get(f"/api/v1/semesters/{semester_id}", headers=otro_usuario["headers"]).status_code
        == 404
    )

    listing = client.get("/api/v1/semesters", headers=otro_usuario["headers"])
    assert listing.status_code == 200
    assert listing.json()["items"] == []

    ajeno = client.post(
        "/api/v1/subjects",
        headers=otro_usuario["headers"],
        json={"id": str(uuid.uuid4()), "name": "Prestada", "semesterId": semester_id},
    )
    assert ajeno.status_code == 422
