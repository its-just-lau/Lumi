"""Pruebas de la Fase 7: dispositivos, ajustes y recordatorios push."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, time, timedelta
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings

DEVICES_PATH = "/api/v1/notifications/devices"
SETTINGS_PATH = "/api/v1/users/me/notification-settings"
CRON_PATH = "/api/v1/internal/jobs/reminders"
CRON_TOKEN = "token-de-pruebas-del-cron"
ZONA = ZoneInfo("America/Monterrey")


def _configurar_cron(
    monkeypatch,
    *,
    token: str | None = CRON_TOKEN,
    quiet: int = 0,
    dedup: bool = True,
) -> None:
    """Ajusta el token y las reglas para que la prueba sea determinista."""
    if token is None:
        monkeypatch.delenv("REMINDER_CRON_TOKEN", raising=False)
    else:
        monkeypatch.setenv("REMINDER_CRON_TOKEN", token)
    monkeypatch.setenv("REMINDER_QUIET_FROM_HOUR", str(quiet))
    monkeypatch.setenv("REMINDER_DEDUPLICATION_ENABLED", "true" if dedup else "false")
    get_settings.cache_clear()


def _registrar_dispositivo(
    client: TestClient,
    headers: dict[str, str],
    *,
    device_id: str | None = None,
    fcm_token: str | None = None,
) -> str:
    token = fcm_token or f"fcm-{uuid.uuid4().hex}"
    response = client.post(
        DEVICES_PATH,
        headers=headers,
        json={
            "deviceId": device_id or f"dispositivo-{uuid.uuid4().hex[:8]}",
            "fcmToken": token,
            "platform": "android",
            "locale": "es",
        },
    )
    assert response.status_code == 204, response.text
    return token


def _ajustes(
    client: TestClient,
    headers: dict[str, str],
    *,
    study: bool = False,
    tasks: bool = True,
    streak: bool = False,
    reminder_time: str | None = None,
    streak_time: str | None = None,
    task_time: str | None = None,
) -> None:
    hora = _hora_actual_local()
    response = client.put(
        SETTINGS_PATH,
        headers=headers,
        json={
            "studyReminder": study,
            "taskDue": tasks,
            "streakAtRisk": streak,
            "reminderTime": reminder_time or hora,
            "streakReminderTime": streak_time or hora,
            "taskReminderTime": task_time or hora,
        },
    )
    assert response.status_code == 200, response.text


def _hoy_local() -> str:
    return datetime.now(UTC).astimezone(ZONA).date().isoformat()


def _hora_actual_local() -> str:
    now = datetime.now(UTC).astimezone(ZONA)
    return f"{now.hour:02d}:{now.minute:02d}"


def _crear_tarea(client: TestClient, headers: dict[str, str]) -> None:
    response = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "id": str(uuid.uuid4()),
            "title": "Entregar reporte",
            "allDay": True,
            "dueDate": _hoy_local(),
            "timeZone": "America/Monterrey",
            "priority": "medium",
        },
    )
    assert response.status_code == 201, response.text


def _crear_sesion(client: TestClient, headers: dict[str, str], *, ayer: bool = False) -> None:
    """Sesión de 10 minutos dentro del día local (hoy o ayer).

    Se ancla a las 00:05 locales en lugar de restar horas a `now` para que la
    prueba no se rompa cuando corre cerca de la medianoche.
    """
    now_local = datetime.now(UTC).astimezone(ZONA)
    day = now_local.date() - timedelta(days=1) if ayer else now_local.date()
    start_local = datetime.combine(day, time(0, 5), tzinfo=ZONA)
    end_local = start_local + timedelta(minutes=10)
    response = client.post(
        "/api/v1/study-sessions",
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
        json={
            "id": str(uuid.uuid4()),
            "mode": "free",
            "pausedSeconds": 0,
            "startedAt": start_local.astimezone(UTC).isoformat(),
            "endedAt": end_local.astimezone(UTC).isoformat(),
            "timeZone": "America/Monterrey",
        },
    )
    assert response.status_code == 201, response.text


def _cron(client: TestClient, token: str | None = CRON_TOKEN) -> Any:
    headers = {"X-Cron-Token": token} if token is not None else {}
    return client.post(CRON_PATH, headers=headers)


def _avisos(backends: SimpleNamespace, token: str) -> list[dict[str, Any]]:
    return [message for message in backends.push_sender.messages if message["token"] == token]


def test_dispositivos_y_ajustes_con_valores_por_defecto(
    client: TestClient,
    usuario: dict[str, object],
    otro_usuario: dict[str, object],
) -> None:
    headers = usuario["headers"]  # type: ignore[assignment]
    token = _registrar_dispositivo(client, headers, device_id="pixel-7")

    # Repetir el registro actualiza el token del mismo dispositivo.
    nuevo_token = _registrar_dispositivo(
        client,
        headers,
        device_id="pixel-7",
        fcm_token=f"fcm-{uuid.uuid4().hex}",
    )
    assert nuevo_token != token

    por_defecto = client.get(SETTINGS_PATH, headers=headers)
    assert por_defecto.status_code == 200
    assert por_defecto.json() == {
        "studyReminder": True,
        "taskDue": True,
        "streakAtRisk": True,
        "reminderTime": "20:00",
        "streakReminderTime": "18:00",
        "taskReminderTime": "08:00",
    }

    actualizados = client.put(
        SETTINGS_PATH,
        headers=headers,
        json={
            "studyReminder": False,
            "taskDue": True,
            "streakAtRisk": False,
            "reminderTime": "07:15",
            "streakReminderTime": "21:30",
            "taskReminderTime": "09:00",
        },
    )
    assert actualizados.status_code == 200, actualizados.text
    assert actualizados.json()["reminderTime"] == "07:15"
    assert actualizados.json()["streakReminderTime"] == "21:30"
    assert actualizados.json()["taskReminderTime"] == "09:00"
    assert client.get(SETTINGS_PATH, headers=headers).json() == actualizados.json()

    # Cada cuenta tiene sus propios ajustes.
    otro = client.get(SETTINGS_PATH, headers=otro_usuario["headers"])
    assert otro.json()["studyReminder"] is True

    assert client.delete(f"{DEVICES_PATH}/pixel-7", headers=headers).status_code == 204
    assert client.delete(f"{DEVICES_PATH}/pixel-7", headers=headers).status_code == 204


def test_registro_de_dispositivo_rechaza_plataformas_ajenas(
    client: TestClient,
    usuario: dict[str, object],
) -> None:
    response = client.post(
        DEVICES_PATH,
        headers=usuario["headers"],
        json={
            "deviceId": "pixel-7",
            "fcmToken": "token",
            "platform": "ios",
        },
    )
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_ajustes_invalidos_responden_422(
    client: TestClient,
    usuario: dict[str, object],
) -> None:
    response = client.put(
        SETTINGS_PATH,
        headers=usuario["headers"],
        json={
            "studyReminder": True,
            "taskDue": True,
            "streakAtRisk": True,
            "reminderTime": "25:99",
        },
    )
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_el_cron_exige_el_token_compartido(
    client: TestClient,
    monkeypatch,
) -> None:
    _configurar_cron(monkeypatch)

    assert _cron(client, token=None).status_code == 401
    assert _cron(client, token="otro-token").status_code == 401
    assert _cron(client).status_code == 200

    compacto = client.post(
        f"{CRON_PATH}?compact=true",
        headers={"X-Cron-Token": CRON_TOKEN},
    )
    assert compacto.status_code == 204
    assert compacto.content == b""

    _configurar_cron(monkeypatch, token=None)
    deshabilitado = _cron(client, token=None)
    assert deshabilitado.status_code == 503
    assert deshabilitado.json()["code"] == "SERVICE_UNAVAILABLE"


def test_aviso_de_tareas_con_deduplicacion_diaria(
    client: TestClient,
    usuario: dict[str, object],
    backends: SimpleNamespace,
    monkeypatch,
) -> None:
    _configurar_cron(monkeypatch)
    headers = usuario["headers"]  # type: ignore[assignment]
    token = _registrar_dispositivo(client, headers)
    _ajustes(client, headers, study=False, tasks=True, streak=False)
    _crear_tarea(client, headers)

    primera = _cron(client)
    assert primera.status_code == 200, primera.text
    avisos = _avisos(backends, token)
    assert len(avisos) == 1
    assert avisos[0]["title"] == "Tienes tareas para hoy"
    assert avisos[0]["body"] == "Tienes 1 tarea pendiente para hoy."
    assert avisos[0]["data"]["type"] == "task_due"

    # La segunda ejecución del mismo día no repite el aviso.
    assert _cron(client).status_code == 200
    assert len(_avisos(backends, token)) == 1


def test_recordatorio_de_estudio_solo_si_no_hay_sesion_hoy(
    client: TestClient,
    usuario: dict[str, object],
    otro_usuario: dict[str, object],
    backends: SimpleNamespace,
    monkeypatch,
) -> None:
    _configurar_cron(monkeypatch)
    headers = usuario["headers"]  # type: ignore[assignment]

    # Usuario que ya estudió: no recibe el recordatorio.
    constancia = _registrar_dispositivo(client, headers)
    _ajustes(client, headers, study=True, tasks=False, streak=False)
    _crear_sesion(client, headers)
    assert _cron(client).status_code == 200
    assert _avisos(backends, constancia) == []

    # Otra cuenta sin sesión hoy: sí lo recibe.
    otros_headers = otro_usuario["headers"]  # type: ignore[assignment]
    sin_sesion = _registrar_dispositivo(client, otros_headers)
    _ajustes(client, otros_headers, study=True, tasks=False, streak=False)
    assert _cron(client).status_code == 200
    avisos = _avisos(backends, sin_sesion)
    assert len(avisos) == 1
    assert avisos[0]["data"]["type"] == "study_reminder"


def test_racha_en_peligro_con_actividad_de_ayer(
    client: TestClient,
    usuario: dict[str, object],
    backends: SimpleNamespace,
    monkeypatch,
) -> None:
    _configurar_cron(monkeypatch)
    headers = usuario["headers"]  # type: ignore[assignment]
    token = _registrar_dispositivo(client, headers)
    _ajustes(
        client,
        headers,
        study=False,
        tasks=False,
        streak=True,
        streak_time=_hora_actual_local(),
    )
    _crear_sesion(client, headers, ayer=True)

    assert _cron(client).status_code == 200
    avisos = _avisos(backends, token)
    assert len(avisos) == 1
    assert avisos[0]["title"] == "Tu racha está en peligro"
    assert avisos[0]["data"]["type"] == "streak_at_risk"

    assert _cron(client).status_code == 200
    assert len(_avisos(backends, token)) == 1


def test_un_token_invalido_se_da_de_baja(
    client: TestClient,
    usuario: dict[str, object],
    backends: SimpleNamespace,
    monkeypatch,
) -> None:
    _configurar_cron(monkeypatch)
    headers = usuario["headers"]  # type: ignore[assignment]
    token = f"fcm-{uuid.uuid4().hex}"
    backends.push_sender.invalid_tokens.add(token)
    _registrar_dispositivo(client, headers, fcm_token=token)
    _ajustes(client, headers, study=False, tasks=True, streak=False)
    _crear_tarea(client, headers)

    primera = _cron(client)
    assert primera.status_code == 200
    assert primera.json()["failures"] >= 1
    assert _avisos(backends, token) == []

    # Ya no hay dispositivo activo, así que no se vuelve a intentar.
    assert _cron(client).status_code == 200
    assert _avisos(backends, token) == []


def test_los_ajustes_silencian_los_avisos(
    client: TestClient,
    usuario: dict[str, object],
    backends: SimpleNamespace,
    monkeypatch,
) -> None:
    _configurar_cron(monkeypatch)
    headers = usuario["headers"]  # type: ignore[assignment]
    token = _registrar_dispositivo(client, headers)
    _ajustes(client, headers, study=False, tasks=False, streak=False)
    _crear_tarea(client, headers)

    assert _cron(client).status_code == 200
    assert _avisos(backends, token) == []


def test_el_mismo_minuto_no_repite_el_aviso(
    client: TestClient,
    usuario: dict[str, object],
    backends: SimpleNamespace,
    monkeypatch,
) -> None:
    """Dos ejecuciones del cron en el mismo minuto son idempotentes."""
    _configurar_cron(monkeypatch, dedup=False)
    headers = usuario["headers"]  # type: ignore[assignment]
    token = _registrar_dispositivo(client, headers)
    _ajustes(client, headers, study=False, tasks=True, streak=False)
    _crear_tarea(client, headers)

    primera = _cron(client)
    assert primera.status_code == 200, primera.text
    assert len(_avisos(backends, token)) == 1

    segunda = _cron(client)
    assert segunda.status_code == 200, segunda.text
    avisos = _avisos(backends, token)
    assert len(avisos) == 1
    assert all(aviso["data"]["type"] == "task_due" for aviso in avisos)


def test_cambiar_la_hora_vuelve_a_avisar_el_mismo_dia(
    client: TestClient,
    usuario: dict[str, object],
    backends: SimpleNamespace,
    monkeypatch,
) -> None:
    """Con deduplicación activa, una hora nueva permite un aviso nuevo."""
    _configurar_cron(monkeypatch)
    headers = usuario["headers"]  # type: ignore[assignment]
    token = _registrar_dispositivo(client, headers)
    hora = _hora_actual_local()
    _ajustes(client, headers, study=True, tasks=False, streak=False, reminder_time=hora)

    assert _cron(client).status_code == 200
    assert len(_avisos(backends, token)) == 1

    # Repetir el cron sin tocar la hora no duplica el aviso del día.
    assert _cron(client).status_code == 200
    assert len(_avisos(backends, token)) == 1

    # Guardar de nuevo los mismos ajustes tampoco lo reabre.
    _ajustes(client, headers, study=True, tasks=False, streak=False, reminder_time=hora)
    assert _cron(client).status_code == 200
    assert len(_avisos(backends, token)) == 1

    # Al cambiar la hora, el aviso de hoy vuelve a salir a la hora nueva.
    siguiente = (datetime.strptime(hora, "%H:%M") + timedelta(minutes=5)).time().strftime("%H:%M")
    _ajustes(
        client,
        headers,
        study=True,
        tasks=False,
        streak=False,
        reminder_time=siguiente,
    )
    assert _cron(client).status_code == 200
    avisos = _avisos(backends, token)
    assert len(avisos) == 1


def test_la_hora_de_racha_es_configurable(
    client: TestClient,
    usuario: dict[str, object],
    backends: SimpleNamespace,
    monkeypatch,
) -> None:
    """Antes de la hora elegida no se envía el aviso de racha."""
    _configurar_cron(monkeypatch)
    now_local = datetime.now(UTC).astimezone(ZONA)
    if now_local.hour >= 23:
        pytest.skip("No queda una hora futura en el día local")
    hora_futura = f"{now_local.hour + 1:02d}:00"

    headers = usuario["headers"]  # type: ignore[assignment]
    token = _registrar_dispositivo(client, headers)
    _ajustes(
        client,
        headers,
        study=False,
        tasks=False,
        streak=True,
        streak_time=hora_futura,
    )
    _crear_sesion(client, headers, ayer=True)

    assert _cron(client).status_code == 200
    assert _avisos(backends, token) == []
