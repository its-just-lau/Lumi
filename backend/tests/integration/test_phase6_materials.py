"""Pruebas de la Fase 6: materiales, worker y aprendizaje."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.core.config import get_settings

MATERIAL_PATH = "/api/v1/materials"


def _crear_texto(
    client: TestClient,
    headers: dict[str, str],
    *,
    titulo: str = "Biología celular",
    contenido: str = "La célula es la unidad básica de la vida. Tiene membrana y núcleo.",
) -> dict:
    material_id = uuid.uuid4()
    response = client.post(
        MATERIAL_PATH,
        headers=headers,
        json={"id": str(material_id), "title": titulo, "content": contenido},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _procesar(client: TestClient, headers: dict[str, str], material_id: str) -> dict:
    response = client.post(f"{MATERIAL_PATH}/{material_id}/process", headers=headers)
    assert response.status_code == 202, response.text
    return response.json()


def _material_listo(
    client: TestClient,
    headers: dict[str, str],
    **kwargs: str,
) -> dict:
    material = _crear_texto(client, headers, **kwargs)
    _procesar(client, headers, material["id"])
    estado = client.get(f"{MATERIAL_PATH}/{material['id']}/processing", headers=headers)
    assert estado.status_code == 200, estado.text
    assert estado.json()["status"] == "completed", estado.text
    return material


def test_flujo_completo_de_material_y_lecciones(
    client: TestClient,
    usuario: dict[str, object],
    catalogo: dict[str, object],
    backends: SimpleNamespace,
) -> None:
    headers = usuario["headers"]  # type: ignore[assignment]
    material = _material_listo(client, headers)

    assert material["status"] == "pending"
    assert material["type"] == "text"

    estado = client.get(f"{MATERIAL_PATH}/{material['id']}/processing", headers=headers).json()
    assert estado["status"] == "completed"
    assert estado["progressPercent"] == 100
    assert estado["processingJobId"]
    assert len(backends.publisher.messages) == 1
    assert backends.publisher.messages[0]["materialId"] == material["id"]

    detalle = client.get(f"{MATERIAL_PATH}/{material['id']}", headers=headers).json()
    assert detalle["status"] == "completed"

    temas = client.get(f"{MATERIAL_PATH}/{material['id']}/topics", headers=headers).json()
    assert len(temas["items"]) == 2

    lecciones = client.get(f"{MATERIAL_PATH}/{material['id']}/lessons", headers=headers).json()
    assert len(lecciones["items"]) == 1
    leccion = lecciones["items"][0]
    assert leccion["materialId"] == material["id"]
    assert leccion["sourceReferences"][0]["quote"]

    tarjetas = client.get(f"{MATERIAL_PATH}/{material['id']}/flashcards", headers=headers).json()
    assert len(tarjetas["items"]) == 2
    assert tarjetas["items"][0]["sourcePage"] == 1

    quiz = client.get(f"{MATERIAL_PATH}/{material['id']}/quizzes", headers=headers).json()
    assert len(quiz["items"]) == 1

    consulta = client.get(f"/api/v1/lessons/{leccion['id']}", headers=headers)
    assert consulta.status_code == 200
    assert consulta.json()["title"] == leccion["title"]

    avance = client.put(
        f"/api/v1/lessons/{leccion['id']}/progress",
        headers=headers,
        json={"progressPercent": 50},
    )
    assert avance.status_code == 200
    assert avance.json()["progressPercent"] == 50

    llave = str(uuid.uuid4())
    completada = client.post(
        f"/api/v1/lessons/{leccion['id']}/complete",
        headers={**headers, "Idempotency-Key": llave},
        json={"completedAt": "2026-12-03T12:00:00Z"},
    )
    assert completada.status_code == 200, completada.text
    cuerpo = completada.json()
    assert cuerpo["rewardResult"]["status"] == "confirmed"
    assert cuerpo["rewardResult"]["xpAwarded"] == 10
    assert cuerpo["progress"]["progressPercent"] == 100

    repetida = client.post(
        f"/api/v1/lessons/{leccion['id']}/complete",
        headers={**headers, "Idempotency-Key": llave},
        json={"completedAt": "2026-12-03T12:00:00Z"},
    )
    assert repetida.status_code == 200
    assert repetida.json() == cuerpo

    otra_llave = client.post(
        f"/api/v1/lessons/{leccion['id']}/complete",
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
        json={"completedAt": "2026-12-03T12:01:00Z"},
    )
    assert otra_llave.status_code == 200
    assert otra_llave.json()["rewardResult"]["status"] == "not_granted"
    assert otra_llave.json()["rewardResult"]["reason"] == "ALREADY_REWARDED"

    wallet = client.get("/api/v1/wallet", headers=headers).json()
    assert wallet["xp"] == 10
    assert wallet["gems"] == 5

    progreso = client.get("/api/v1/progress", headers=headers).json()
    assert progreso["completedLessons"] == 1

    logros = client.get("/api/v1/progress/achievements", headers=headers).json()
    desbloqueados = {item["code"] for item in logros["items"] if item["unlocked"]}
    assert {"first_material", "first_lesson"} <= desbloqueados


def test_quiz_califica_y_premia_una_sola_vez(
    client: TestClient,
    usuario: dict[str, object],
) -> None:
    headers = usuario["headers"]  # type: ignore[assignment]
    material = _material_listo(client, headers)
    quiz = client.get(f"{MATERIAL_PATH}/{material['id']}/quizzes", headers=headers).json()["items"][
        0
    ]

    respuestas = [
        {
            "questionId": quiz["questions"][0]["id"],
            "selectedOptionIds": [quiz["questions"][0]["options"][0]["optionId"]],
        },
        {
            "questionId": quiz["questions"][1]["id"],
            "selectedOptionIds": [quiz["questions"][1]["options"][1]["optionId"]],
        },
    ]
    primero = client.post(
        f"/api/v1/quizzes/{quiz['id']}/attempts",
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
        json={"answers": respuestas},
    )
    assert primero.status_code == 200, primero.text
    cuerpo = primero.json()
    assert cuerpo["attempt"]["score"] == 100
    assert all(item["correct"] for item in cuerpo["feedback"])
    assert cuerpo["rewardResult"]["status"] == "confirmed"
    assert cuerpo["rewardResult"]["xpAwarded"] == 25
    assert cuerpo["rewardResult"]["gemsAwarded"] == 10

    segundo = client.post(
        f"/api/v1/quizzes/{quiz['id']}/attempts",
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
        json={"answers": respuestas},
    )
    assert segundo.status_code == 200
    assert segundo.json()["rewardResult"]["status"] == "not_granted"
    assert segundo.json()["rewardResult"]["reason"] == "ALREADY_REWARDED"

    intentos = client.get(f"/api/v1/quizzes/{quiz['id']}/attempts", headers=headers)
    assert intentos.status_code == 200
    assert len(intentos.json()["items"]) == 2

    logros = client.get("/api/v1/progress/achievements", headers=headers).json()
    desbloqueados = {item["code"] for item in logros["items"] if item["unlocked"]}
    assert {"quiz_pass", "quiz_perfect"} <= desbloqueados


def test_quiz_reprobado_no_otorga_recompensa(
    client: TestClient,
    usuario: dict[str, object],
) -> None:
    headers = usuario["headers"]  # type: ignore[assignment]
    material = _material_listo(client, headers)
    quiz = client.get(f"{MATERIAL_PATH}/{material['id']}/quizzes", headers=headers).json()["items"][
        0
    ]

    respuesta = [
        {
            "questionId": quiz["questions"][0]["id"],
            "selectedOptionIds": [quiz["questions"][0]["options"][1]["optionId"]],
        }
    ]
    intento = client.post(
        f"/api/v1/quizzes/{quiz['id']}/attempts",
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
        json={"answers": respuesta},
    )
    assert intento.status_code == 200, intento.text
    assert intento.json()["attempt"]["score"] < 70
    assert intento.json()["rewardResult"]["status"] == "not_granted"
    assert intento.json()["rewardResult"]["reason"] == "NOT_ELIGIBLE"


def test_revision_de_tarjeta_es_idempotente(
    client: TestClient,
    usuario: dict[str, object],
) -> None:
    headers = usuario["headers"]  # type: ignore[assignment]
    material = _material_listo(client, headers)
    tarjeta = client.get(f"{MATERIAL_PATH}/{material['id']}/flashcards", headers=headers).json()[
        "items"
    ][0]

    llave = str(uuid.uuid4())
    cuerpo = {"reviewedAt": "2026-12-03T12:00:00Z", "result": "remembered"}
    primero = client.post(
        f"/api/v1/flashcards/{tarjeta['id']}/reviews",
        headers={**headers, "Idempotency-Key": llave},
        json=cuerpo,
    )
    assert primero.status_code == 200, primero.text
    assert primero.json()["progress"]["result"] == "remembered"

    repetido = client.post(
        f"/api/v1/flashcards/{tarjeta['id']}/reviews",
        headers={**headers, "Idempotency-Key": llave},
        json=cuerpo,
    )
    assert repetido.status_code == 200
    assert repetido.json() == primero.json()

    otra = client.post(
        f"/api/v1/flashcards/{tarjeta['id']}/reviews",
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
        json={**cuerpo, "result": "forgotten"},
    )
    assert otra.status_code == 200


def test_upload_rechaza_archivos_invalidos(
    client: TestClient,
    usuario: dict[str, object],
) -> None:
    headers = usuario["headers"]  # type: ignore[assignment]

    texto = client.post(
        f"{MATERIAL_PATH}/upload",
        headers=headers,
        files={"file": ("notas.txt", b"hola", "text/plain")},
    )
    assert texto.status_code == 415
    assert texto.json()["code"] == "UNSUPPORTED_FILE"

    falso = client.post(
        f"{MATERIAL_PATH}/upload",
        headers=headers,
        files={"file": ("falso.pdf", b"no es un pdf", "application/pdf")},
    )
    assert falso.status_code == 415


def test_upload_demasiado_grande(
    client: TestClient,
    usuario: dict[str, object],
    monkeypatch,
) -> None:
    headers = usuario["headers"]  # type: ignore[assignment]
    settings = get_settings()
    monkeypatch.setattr(settings, "material_max_bytes", 10)

    response = client.post(
        f"{MATERIAL_PATH}/upload",
        headers=headers,
        files={"file": ("grande.pdf", b"%PDF-1.4 contenido", "application/pdf")},
    )
    assert response.status_code == 413
    assert response.json()["code"] == "FILE_TOO_LARGE"


def test_pdf_ilegible_falla_en_el_worker(
    client: TestClient,
    usuario: dict[str, object],
) -> None:
    headers = usuario["headers"]  # type: ignore[assignment]
    carga = client.post(
        f"{MATERIAL_PATH}/upload",
        headers=headers,
        files={"file": ("roto.pdf", b"%PDF-1.4\nbasura", "application/pdf")},
    )
    assert carga.status_code == 201, carga.text
    material_id = carga.json()["id"]
    assert carga.json()["type"] == "pdf"

    client.post(f"{MATERIAL_PATH}/{material_id}/process", headers=headers)
    estado = client.get(f"{MATERIAL_PATH}/{material_id}/processing", headers=headers)
    assert estado.status_code == 200
    assert estado.json()["status"] == "failed"
    assert (
        client.get(f"{MATERIAL_PATH}/{material_id}", headers=headers).json()["status"] == "failed"
    )


def test_procesar_dos_veces_no_duplica_trabajo(
    client: TestClient,
    usuario: dict[str, object],
) -> None:
    headers = usuario["headers"]  # type: ignore[assignment]
    material = _crear_texto(client, headers)

    primero = _procesar(client, headers, material["id"])
    segundo = _procesar(client, headers, material["id"])
    assert primero["processingJobId"] == segundo["processingJobId"]
    assert (
        len(
            client.get(f"{MATERIAL_PATH}/{material['id']}/lessons", headers=headers).json()["items"]
        )
        == 1
    )


def test_mensaje_duplicado_no_regenera(
    client: TestClient,
    usuario: dict[str, object],
    backends: SimpleNamespace,
) -> None:
    headers = usuario["headers"]  # type: ignore[assignment]
    material = _material_listo(client, headers)
    llamadas = len(backends.ai_provider.calls)

    backends.publisher.publish(backends.publisher.messages[0])

    assert len(backends.ai_provider.calls) == llamadas
    lecciones = client.get(f"{MATERIAL_PATH}/{material['id']}/lessons", headers=headers).json()
    assert len(lecciones["items"]) == 1


def test_cuota_diaria_de_ia(
    client: TestClient,
    usuario: dict[str, object],
    monkeypatch,
) -> None:
    headers = usuario["headers"]  # type: ignore[assignment]
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_daily_limit_per_user", 1)

    primero = _material_listo(client, headers, titulo="Primero")
    assert primero["status"] == "pending"

    segundo = _crear_texto(client, headers, titulo="Segundo")
    respuesta = client.post(f"{MATERIAL_PATH}/{segundo['id']}/process", headers=headers)
    assert respuesta.status_code == 429
    assert respuesta.json()["code"] == "QUOTA_EXCEEDED"
    assert respuesta.json()["details"]["limit"] == 1


def test_materiales_aislados_por_usuario(
    client: TestClient,
    usuario: dict[str, object],
    otro_usuario: dict[str, object],
) -> None:
    headers = usuario["headers"]  # type: ignore[assignment]
    otros = otro_usuario["headers"]  # type: ignore[assignment]
    material = _material_listo(client, headers)

    assert client.get(f"{MATERIAL_PATH}/{material['id']}", headers=otros).status_code == 404
    assert client.get(f"{MATERIAL_PATH}/{material['id']}/lessons", headers=otros).status_code == 404
    assert len(client.get(MATERIAL_PATH, headers=otros).json()["items"]) == 0


def test_borrado_logico_de_material(
    client: TestClient,
    usuario: dict[str, object],
) -> None:
    headers = usuario["headers"]  # type: ignore[assignment]
    material = _material_listo(client, headers)

    borrado = client.delete(f"{MATERIAL_PATH}/{material['id']}", headers=headers)
    assert borrado.status_code == 204

    assert client.get(f"{MATERIAL_PATH}/{material['id']}", headers=headers).status_code == 404
    lista = client.get(MATERIAL_PATH, headers=headers).json()
    assert lista["items"] == []
    contenido = client.get(f"{MATERIAL_PATH}/{material['id']}/lessons", headers=headers)
    assert contenido.status_code == 410
    assert contenido.json()["code"] == "RESOURCE_DELETED"
