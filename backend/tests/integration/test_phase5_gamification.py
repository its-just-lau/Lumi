"""Pruebas de integración de la Fase 5: billetera, progreso, racha, logros y tienda."""

from __future__ import annotations

import math
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

META_DIARIA_POR_DEFECTO = 30


def _task(task_id: str, **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": task_id,
        "title": "Tarea de gamificación",
        "allDay": False,
        "dueDate": "2026-12-10",
        "dueTime": "18:30",
        "timeZone": "America/Monterrey",
        "priority": "medium",
    }
    payload.update(overrides)
    return payload


def _complete_task(client: TestClient, headers: dict[str, str], task_id: str) -> dict[str, Any]:
    response = client.patch(
        f"/api/v1/tasks/{task_id}/complete",
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
        json={"completedAt": "2026-12-03T02:00:00Z", "timeZone": "America/Monterrey"},
    )
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def _create_task(client: TestClient, headers: dict[str, str]) -> str:
    task_id = str(uuid.uuid4())
    response = client.post("/api/v1/tasks", headers=headers, json=_task(task_id))
    assert response.status_code == 201, response.text
    return task_id


def _complete_tasks(client: TestClient, headers: dict[str, str], count: int) -> None:
    for _ in range(count):
        _complete_task(client, headers, _create_task(client, headers))


def _wallet(client: TestClient, headers: dict[str, str]) -> dict[str, int]:
    response = client.get("/api/v1/wallet", headers=headers)
    assert response.status_code == 200, response.text
    body: dict[str, int] = response.json()
    return body


def _cheapest_item(client: TestClient, headers: dict[str, str]) -> dict[str, Any]:
    response = client.get("/api/v1/store/items", headers=headers)
    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert items, "El catálogo de la tienda debe estar sembrado"
    non_avatar = [item for item in items if item["type"] != "avatar"]
    cheapest: dict[str, Any] = min(non_avatar, key=lambda item: item["priceGems"])
    return cheapest


def _buy(
    client: TestClient,
    headers: dict[str, str],
    item_id: str,
    key: str,
    *,
    quantity: int = 1,
) -> Any:
    return client.post(
        "/api/v1/store/purchases",
        headers={**headers, "Idempotency-Key": key},
        json={"itemId": item_id, "quantity": quantity},
    )


def _session(
    session_id: str,
    started_at: datetime,
    ended_at: datetime,
    *,
    time_zone: str = "America/Monterrey",
) -> dict[str, Any]:
    return {
        "id": session_id,
        "mode": "free",
        "pausedSeconds": 0,
        "startedAt": started_at.isoformat(),
        "endedAt": ended_at.isoformat(),
        "timeZone": time_zone,
    }


def _create_session(client: TestClient, headers: dict[str, str], payload: dict[str, Any]) -> Any:
    return client.post(
        "/api/v1/study-sessions",
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
        json=payload,
    )


def test_una_cuenta_nueva_empieza_sin_saldo_ni_movimientos(
    client: TestClient,
    usuario: dict[str, Any],
) -> None:
    headers = usuario["headers"]

    assert _wallet(client, headers) == {"xp": 0, "gems": 0}

    transactions = client.get("/api/v1/wallet/transactions", headers=headers)
    assert transactions.status_code == 200, transactions.text
    assert transactions.json() == {"items": [], "nextCursor": None, "hasMore": False}


def test_los_movimientos_paginan_del_mas_reciente_al_mas_antiguo(
    client: TestClient,
    usuario: dict[str, Any],
) -> None:
    headers = usuario["headers"]
    _complete_tasks(client, headers, 3)

    assert _wallet(client, headers) == {"xp": 60, "gems": 30}

    first = client.get("/api/v1/wallet/transactions?limit=2", headers=headers)
    assert first.status_code == 200, first.text
    body = first.json()
    assert len(body["items"]) == 2
    assert body["hasMore"] is True
    assert body["nextCursor"]

    for item in body["items"]:
        assert item["type"] == "task_reward"
        assert item["xp"] == 20
        assert item["gems"] == 10
        assert item["id"]
        assert item["createdAt"].endswith("Z")

    second = client.get(
        f"/api/v1/wallet/transactions?limit=2&cursor={body['nextCursor']}",
        headers=headers,
    )
    assert second.status_code == 200, second.text
    second_body = second.json()
    assert len(second_body["items"]) == 1
    assert second_body["hasMore"] is False
    assert second_body["nextCursor"] is None

    ids = {item["id"] for item in body["items"] + second_body["items"]}
    assert len(ids) == 3


def test_el_progreso_resume_tareas_y_desbloquea_el_primer_logro(
    client: TestClient,
    usuario: dict[str, Any],
    catalogo: dict[str, Any],
) -> None:
    headers = usuario["headers"]

    before = client.get("/api/v1/progress/achievements", headers=headers)
    assert before.status_code == 200, before.text
    logros = {item["code"]: item for item in before.json()["items"]}
    assert logros["first_task"]["unlocked"] is False
    assert logros["first_task"]["progress"] == {"current": 0, "target": 1}

    _complete_task(client, headers, _create_task(client, headers))

    progress = client.get("/api/v1/progress", headers=headers)
    assert progress.status_code == 200, progress.text
    summary = progress.json()
    assert summary["completedTasks"] == 1
    assert summary["xp"] == 20
    assert summary["level"] == 1
    assert summary["currentStreak"] == 0
    assert summary["longestStreak"] == 0
    assert summary["totalStudyMinutes"] == 0
    assert summary["completedLessons"] == 0

    after = client.get("/api/v1/progress/achievements", headers=headers)
    logros = {item["code"]: item for item in after.json()["items"]}
    assert logros["first_task"]["unlocked"] is True
    assert logros["first_task"]["unlockedAt"] is not None
    assert logros["first_task"]["progress"] == {"current": 1, "target": 1}
    assert logros["tasks_10"]["unlocked"] is False
    assert logros["tasks_10"]["progress"] == {"current": 1, "target": 10}
    # Los logros de la Fase 6 siguen bloqueados y en cero.
    assert logros["quiz_pass"]["progress"] == {"current": 0, "target": 1}


def test_el_primer_logro_entrega_el_avatar_de_primeros_pasos(
    client: TestClient,
    usuario: dict[str, Any],
    catalogo: dict[str, Any],
) -> None:
    headers = usuario["headers"]

    _complete_task(client, headers, _create_task(client, headers))

    inventario = client.get("/api/v1/store/inventory", headers=headers).json()["items"]
    regalos = [row for row in inventario if row["code"] == "avatar_primeros_pasos"]
    assert regalos, inventario
    assert regalos[0]["quantity"] == 1

    profile = client.get("/api/v1/users/me", headers=headers)
    seleccionado = client.put(
        "/api/v1/users/me",
        headers={**headers, "If-Match": profile.headers["ETag"]},
        json={"avatarId": "avatar_primeros_pasos"},
    )
    assert seleccionado.status_code == 200, seleccionado.text
    assert seleccionado.json()["avatarId"] == "avatar_primeros_pasos"


def test_comprar_sin_gemas_suficientes_no_descuenta_ni_entrega_inventario(
    client: TestClient,
    usuario: dict[str, Any],
    catalogo: dict[str, Any],
) -> None:
    headers = usuario["headers"]
    item = _cheapest_item(client, headers)

    response = _buy(client, headers, item["id"], str(uuid.uuid4()))

    assert response.status_code == 422, response.text
    error = response.json()
    assert error["code"] == "INSUFFICIENT_GEMS"
    assert error["details"] == {"required": item["priceGems"], "available": 0}
    assert error["requestId"]
    assert _wallet(client, headers) == {"xp": 0, "gems": 0}
    assert client.get("/api/v1/store/inventory", headers=headers).json() == {"items": []}


def test_la_compra_es_idempotente_y_el_articulo_se_puede_usar(
    client: TestClient,
    usuario: dict[str, Any],
    catalogo: dict[str, Any],
) -> None:
    headers = usuario["headers"]
    item = _cheapest_item(client, headers)
    price = item["priceGems"]
    tareas = math.ceil(price / 10)
    _complete_tasks(client, headers, tareas)
    assert _wallet(client, headers)["gems"] == tareas * 10

    key = str(uuid.uuid4())
    first = _buy(client, headers, item["id"], key)
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["purchase"]["itemId"] == item["id"]
    assert body["purchase"]["quantity"] == 1
    assert body["purchase"]["unitPriceGems"] == price
    assert body["purchase"]["totalGems"] == price
    assert body["wallet"]["gems"] == tareas * 10 - price
    assert body["inventory"] == {
        "itemId": item["id"],
        "code": item["code"],
        "quantity": 1,
    }

    replay = _buy(client, headers, item["id"], key)
    assert replay.status_code == 200, replay.text
    assert replay.json() == body
    assert _wallet(client, headers)["gems"] == tareas * 10 - price

    distinta = _buy(client, headers, item["id"], key, quantity=2)
    assert distinta.status_code == 409, distinta.text
    assert distinta.json()["details"]["reason"] == "IDEMPOTENCY_KEY_REUSED"

    inventario = client.get("/api/v1/store/inventory", headers=headers).json()
    assert {
        row["itemId"]: row["quantity"] for row in inventario["items"] if row["itemId"] == item["id"]
    } == {item["id"]: 1}
    assert len(client.get("/api/v1/store/purchases", headers=headers).json()["items"]) == 1

    movimientos = client.get("/api/v1/wallet/transactions", headers=headers).json()["items"]
    compras = [row for row in movimientos if row["type"] == "purchase"]
    assert len(compras) == 1
    assert compras[0]["gems"] == -price
    assert compras[0]["xp"] == 0

    uso = client.post(
        f"/api/v1/store/inventory/{item['id']}/use",
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
        json={"quantity": 1, "context": {"activityDate": "2026-12-03"}},
    )
    assert uso.status_code == 200, uso.text
    uso_body = uso.json()
    assert uso_body["inventory"] == {
        "itemId": item["id"],
        "code": item["code"],
        "quantity": 0,
    }
    assert uso_body["use"]["quantity"] == 1
    assert uso_body["effect"]["type"] == item["type"]

    sin_unidades = client.post(
        f"/api/v1/store/inventory/{item['id']}/use",
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
        json={"quantity": 1},
    )
    assert sin_unidades.status_code == 422, sin_unidades.text
    assert sin_unidades.json()["code"] == "VALIDATION_ERROR"


def test_las_compras_concurrentes_no_dejan_saldo_negativo(
    client: TestClient,
    usuario: dict[str, Any],
    catalogo: dict[str, Any],
) -> None:
    headers = usuario["headers"]
    item = _cheapest_item(client, headers)
    tareas = math.ceil(item["priceGems"] / 10)
    _complete_tasks(client, headers, tareas)
    # El saldo alcanza para una sola unidad y no para dos.
    assert _wallet(client, headers)["gems"] < item["priceGems"] * 2

    keys = [str(uuid.uuid4()), str(uuid.uuid4())]
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(
            pool.map(
                lambda key: _buy(client, headers, item["id"], key),
                keys,
            )
        )

    estados = sorted(response.status_code for response in responses)
    assert estados == [200, 422], [response.text for response in responses]
    fallo = next(response for response in responses if response.status_code == 422)
    assert fallo.json()["code"] == "INSUFFICIENT_GEMS"

    wallet = _wallet(client, headers)
    assert wallet["gems"] >= 0
    assert wallet["gems"] == tareas * 10 - item["priceGems"]
    inventario = client.get("/api/v1/store/inventory", headers=headers).json()["items"]
    purchased_quantity = next(row["quantity"] for row in inventario if row["itemId"] == item["id"])
    assert purchased_quantity == 1
    assert len(client.get("/api/v1/store/purchases", headers=headers).json()["items"]) == 1


def test_la_racha_cuenta_dias_consecutivos_y_alimenta_la_semana(
    client: TestClient,
    usuario: dict[str, Any],
    catalogo: dict[str, Any],
) -> None:
    headers = usuario["headers"]
    zone = ZoneInfo("America/Monterrey")
    now = datetime.now(zone)
    today = now.date()

    def bloque(day: Any, hour: int) -> tuple[datetime, datetime]:
        start = datetime.combine(day, time(hour, 0), tzinfo=zone)
        return start, start + timedelta(minutes=10)

    ayer = today - timedelta(days=1)
    anteayer = today - timedelta(days=2)
    for day in (anteayer, ayer):
        start, end = bloque(day, 12)
        response = _create_session(client, headers, _session(str(uuid.uuid4()), start, end))
        assert response.status_code == 201, response.text
        assert response.json()["rewardResult"]["status"] == "confirmed"

    # La sesión de hoy evita cruzar la medianoche local.
    inicio_hoy = max(
        now - timedelta(minutes=15),
        datetime.combine(today, time(0, 1), tzinfo=zone),
    )
    response = _create_session(
        client,
        headers,
        _session(str(uuid.uuid4()), inicio_hoy, inicio_hoy + timedelta(minutes=10)),
    )
    assert response.status_code == 201, response.text

    racha = client.get("/api/v1/progress/streak", headers=headers)
    assert racha.status_code == 200, racha.text
    assert racha.json() == {"current": 3, "longest": 3}

    progress = client.get("/api/v1/progress", headers=headers).json()
    assert progress["currentStreak"] == 3
    assert progress["longestStreak"] == 3
    assert progress["totalStudyMinutes"] == 30
    assert progress["xp"] >= 40

    semanal = client.get("/api/v1/progress/weekly", headers=headers)
    assert semanal.status_code == 200, semanal.text
    weekly = semanal.json()
    assert len(weekly["days"]) == 7
    assert [day["date"] for day in weekly["days"]][-1] == today.isoformat()
    assert weekly["totalMinutes"] == 30
    assert weekly["goalMinutes"] == META_DIARIA_POR_DEFECTO * 7
    assert weekly["weeklyXp"] == sum(day["xp"] for day in weekly["days"])
    assert weekly["weeklyXp"] > 0

    logros = {
        item["code"]: item
        for item in client.get("/api/v1/progress/achievements", headers=headers).json()["items"]
    }
    assert logros["streak_3"]["unlocked"] is True
    assert logros["streak_3"]["progress"] == {"current": 3, "target": 3}
    assert logros["streak_7"]["unlocked"] is False
    assert logros["streak_7"]["progress"] == {"current": 3, "target": 7}
    # 30 minutos todavía no alcanzan la hora de estudio.
    assert logros["study_60"]["unlocked"] is False
    assert logros["study_60"]["progress"] == {"current": 30, "target": 60}


def test_una_sesion_corta_no_otorga_recompensa(
    client: TestClient,
    usuario: dict[str, Any],
) -> None:
    headers = usuario["headers"]
    now = datetime.now(UTC)
    response = _create_session(
        client,
        headers,
        _session(
            str(uuid.uuid4()),
            now - timedelta(minutes=8),
            now - timedelta(minutes=4),
            time_zone="UTC",
        ),
    )
    assert response.status_code == 201, response.text
    reward = response.json()["rewardResult"]
    assert reward["status"] == "not_granted"
    assert reward["reason"] == "SESSION_TOO_SHORT"
    assert reward["xpAwarded"] == 0
    assert reward["gemsAwarded"] == 0
    assert _wallet(client, headers) == {"xp": 0, "gems": 0}
