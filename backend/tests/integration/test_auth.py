"""Pruebas de integración de autenticación, perfil y preferencias.

Requieren `TEST_DATABASE_URL` apuntando a una base dedicada: el fixture de
`tests/integration/conftest.py` borra y recrea el esquema.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.tokens import create_access_token
from app.integrations.google import GoogleIdentity, GoogleTokenError

PASSWORD = "ClaveSegura123"
NEW_PASSWORD = "OtraClaveSegura456"


def _email(prefix: str = "ana") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}@example.com"


def _register(
    client: TestClient,
    *,
    email: str | None = None,
    password: str = PASSWORD,
    **overrides: object,
) -> dict[str, object]:
    payload: dict[str, object] = {
        "name": "Ana",
        "email": email or _email(),
        "password": password,
        "timeZone": "America/Monterrey",
        "selectedGoals": ["estudiar"],
        "dailyGoalMinutes": 45,
    }
    payload.update(overrides)
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_registro_devuelve_sesion_y_crea_preferencias(client: TestClient) -> None:
    email = _email()

    body = _register(client, email=email)

    assert set(body) == {"accessToken", "refreshToken", "expiresIn", "user"}
    assert body["expiresIn"] == 15 * 60
    assert body["user"]["email"] == email
    assert body["user"]["timeZone"] == "America/Monterrey"
    assert body["user"]["version"] == 1

    me = client.get("/api/v1/auth/me", headers=_auth(body["accessToken"]))
    assert me.status_code == 200
    assert me.json()["id"] == body["user"]["id"]

    preferences = client.get("/api/v1/users/me/preferences", headers=_auth(body["accessToken"]))
    assert preferences.status_code == 200
    assert preferences.json() == {
        "selectedGoals": ["estudiar"],
        "dailyGoalMinutes": 45,
    }


def test_el_correo_duplicado_se_rechaza_sin_distinguir_mayusculas(
    client: TestClient,
) -> None:
    email = _email()
    _register(client, email=email)

    response = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Otra Ana",
            "email": email.upper(),
            "password": PASSWORD,
            "timeZone": "UTC",
        },
    )

    assert response.status_code == 409
    assert response.json()["code"] == "EMAIL_ALREADY_EXISTS"


def test_login_correcto_e_incorrecto(client: TestClient) -> None:
    email = _email()
    _register(client, email=email)

    ok = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert ok.status_code == 200
    assert ok.json()["user"]["email"] == email

    wrong = client.post("/api/v1/auth/login", json={"email": email, "password": "incorrecta"})
    assert wrong.status_code == 401
    assert wrong.json()["code"] == "INVALID_CREDENTIALS"

    unknown = client.post(
        "/api/v1/auth/login",
        json={"email": _email("nadie"), "password": PASSWORD},
    )
    assert unknown.status_code == 401
    assert unknown.json()["code"] == "INVALID_CREDENTIALS"


def test_el_access_token_es_obligatorio_y_puede_expirar(client: TestClient) -> None:
    body = _register(client)

    assert client.get("/api/v1/users/me").status_code == 401
    assert client.get("/api/v1/users/me", headers=_auth("no-es-un-jwt")).status_code == 401

    expired, _ = create_access_token(
        uuid.UUID(body["user"]["id"]),
        now=datetime.now(UTC) - timedelta(minutes=30),
        minutes=15,
    )
    response = client.get("/api/v1/users/me", headers=_auth(expired))

    assert response.status_code == 401
    assert response.json()["code"] == "TOKEN_EXPIRED"
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_rotacion_y_reutilizacion_del_refresh_token(client: TestClient) -> None:
    body = _register(client)
    first = body["refreshToken"]

    rotated = client.post("/api/v1/auth/refresh", json={"refreshToken": first})
    assert rotated.status_code == 200
    second = rotated.json()["refreshToken"]
    assert second != first

    reused = client.post("/api/v1/auth/refresh", json={"refreshToken": first})
    assert reused.status_code == 401
    assert reused.json()["code"] == "REFRESH_TOKEN_INVALID"

    # La reutilización revoca toda la familia, incluido el token rotado.
    family = client.post("/api/v1/auth/refresh", json={"refreshToken": second})
    assert family.status_code == 401
    assert family.json()["code"] == "REFRESH_TOKEN_INVALID"


def test_logout_revoca_el_refresh_token(client: TestClient) -> None:
    body = _register(client)

    logout = client.post("/api/v1/auth/logout", json={"refreshToken": body["refreshToken"]})
    assert logout.status_code == 204

    refresh = client.post("/api/v1/auth/refresh", json={"refreshToken": body["refreshToken"]})
    assert refresh.status_code == 401

    unknown = client.post("/api/v1/auth/logout", json={"refreshToken": "no-existe"})
    assert unknown.status_code == 401


def test_recuperacion_de_contrasena(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    email = _email()
    _register(client, email=email)

    token = "ABCD2345"
    monkeypatch.setattr(
        "app.modules.auth.services.new_reset_code",
        lambda: token,
    )

    sent = client.post("/api/v1/auth/password/forgot", json={"email": email})
    assert sent.status_code == 202
    assert client.post("/api/v1/auth/password/forgot", json={"email": _email()}).status_code == 202

    reset = client.post(
        "/api/v1/auth/password/reset",
        json={"token": token, "newPassword": NEW_PASSWORD},
    )
    assert reset.status_code == 204

    assert (
        client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD}).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/login", json={"email": email, "password": NEW_PASSWORD}
        ).status_code
        == 200
    )

    again = client.post(
        "/api/v1/auth/password/reset",
        json={"token": token, "newPassword": PASSWORD},
    )
    assert again.status_code == 422
    assert again.json()["code"] == "VALIDATION_ERROR"


def test_perfil_con_if_match(client: TestClient) -> None:
    body = _register(client)
    headers = _auth(body["accessToken"])

    profile = client.get("/api/v1/users/me", headers=headers)
    assert profile.status_code == 200
    assert profile.headers["ETag"] == '"1"'

    updated = client.put(
        "/api/v1/users/me",
        headers={**headers, "If-Match": profile.headers["ETag"]},
        json={"name": "Ana María", "timeZone": "America/Mexico_City"},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Ana María"
    assert updated.json()["timeZone"] == "America/Mexico_City"
    assert updated.json()["version"] == 2
    assert updated.headers["ETag"] == '"2"'

    stale = client.put(
        "/api/v1/users/me",
        headers={**headers, "If-Match": profile.headers["ETag"]},
        json={"name": "Otra"},
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "VERSION_CONFLICT"

    missing = client.put(
        "/api/v1/users/me",
        headers=headers,
        json={"name": "Sin cabecera"},
    )
    assert missing.status_code == 422
    assert missing.json()["code"] == "VALIDATION_ERROR"


def test_perfil_avatares(client: TestClient) -> None:
    body = _register(client)
    headers = _auth(body["accessToken"])

    assert body["user"]["avatarId"] == "avatar_default"

    profile = client.get("/api/v1/users/me", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["avatarId"] == "avatar_default"

    mismo = client.put(
        "/api/v1/users/me",
        headers={**headers, "If-Match": profile.headers["ETag"]},
        json={"avatarId": "avatar_default"},
    )
    assert mismo.status_code == 200
    assert mismo.json()["avatarId"] == "avatar_default"

    sin_inventario = client.put(
        "/api/v1/users/me",
        headers={**headers, "If-Match": mismo.headers["ETag"]},
        json={"avatarId": "avatar_fiesta"},
    )
    assert sin_inventario.status_code == 403
    assert sin_inventario.json()["code"] == "AVATAR_NOT_OWNED"

    sin_regalo = client.put(
        "/api/v1/users/me",
        headers={**headers, "If-Match": mismo.headers["ETag"]},
        json={"avatarId": "avatar_primeros_pasos"},
    )
    assert sin_regalo.status_code == 403
    assert sin_regalo.json()["code"] == "AVATAR_NOT_OWNED"

    inexistente = client.put(
        "/api/v1/users/me",
        headers={**headers, "If-Match": mismo.headers["ETag"]},
        json={"avatarId": "avatar_no_existe"},
    )
    assert inexistente.status_code == 422
    assert inexistente.json()["code"] == "INVALID_AVATAR"


def test_preferencias_parciales_conservan_lo_no_enviado(client: TestClient) -> None:
    body = _register(client)
    headers = _auth(body["accessToken"])

    updated = client.put(
        "/api/v1/users/me/preferences",
        headers=headers,
        json={"dailyGoalMinutes": 60},
    )
    assert updated.status_code == 200
    assert updated.json() == {"selectedGoals": ["estudiar"], "dailyGoalMinutes": 60}

    goals = client.put(
        "/api/v1/users/me/preferences",
        headers=headers,
        json={"selectedGoals": ["leer", "ejercicio"]},
    )
    assert goals.status_code == 200
    assert goals.json() == {
        "selectedGoals": ["leer", "ejercicio"],
        "dailyGoalMinutes": 60,
    }


def test_eliminar_cuenta_revoca_el_acceso(client: TestClient) -> None:
    email = _email()
    body = _register(client, email=email)
    headers = _auth(body["accessToken"])

    deleted = client.delete("/api/v1/users/me", headers=headers)
    assert deleted.status_code == 202

    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert (
        client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD}).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/register",
            json={
                "name": "Ana",
                "email": email,
                "password": PASSWORD,
                "timeZone": "UTC",
            },
        ).status_code
        == 409
    )


def test_google_crea_la_cuenta_y_vincula_una_existente(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    email = _email("google")

    monkeypatch.setattr(
        "app.modules.auth.services.verify_google_id_token",
        lambda token, audience: GoogleIdentity(
            subject="google-123",
            email=email,
            name="Ana de Google",
        ),
    )

    created = client.post("/api/v1/auth/google", json={"idToken": "valido"})
    assert created.status_code == 200
    assert created.json()["user"]["email"] == email
    assert created.json()["user"]["timeZone"] == "UTC"
    user_id = created.json()["user"]["id"]

    again = client.post("/api/v1/auth/google", json={"idToken": "valido"})
    assert again.status_code == 200
    assert again.json()["user"]["id"] == user_id

    local_email = _email("vinculada")
    local = _register(client, email=local_email)
    monkeypatch.setattr(
        "app.modules.auth.services.verify_google_id_token",
        lambda token, audience: GoogleIdentity(
            subject="google-456",
            email=local_email,
            name="Ana local",
        ),
    )

    linked = client.post("/api/v1/auth/google", json={"idToken": "valido"})
    assert linked.status_code == 200
    assert linked.json()["user"]["id"] == local["user"]["id"]

    # La vinculación conserva la contraseña local.
    assert (
        client.post(
            "/api/v1/auth/login", json={"email": local_email, "password": PASSWORD}
        ).status_code
        == 200
    )


def test_google_invalido_devuelve_unauthorized(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _falla(token: str, audience: str) -> GoogleIdentity:
        raise GoogleTokenError("firma incorrecta")

    monkeypatch.setattr("app.modules.auth.services.verify_google_id_token", _falla)

    response = client.post("/api/v1/auth/google", json={"idToken": "invalido"})

    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHORIZED"
    assert response.json()["details"]["reason"] == "invalid_google_token"


def test_recuperacion_envia_el_codigo_por_correo(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.config import get_settings

    email = _email()
    _register(client, email=email)

    # Código distinto al de otras pruebas: `token_hash` es único en la base.
    enviados: list[object] = []
    monkeypatch.setenv("BREVO_API_KEY", "llave-de-prueba")
    get_settings.cache_clear()
    monkeypatch.setattr("app.modules.auth.services.new_reset_code", lambda: "WXYZ6789")
    monkeypatch.setattr("app.modules.auth.services.send_mail", enviados.append)

    assert client.post("/api/v1/auth/password/forgot", json={"email": email}).status_code == 202
    get_settings.cache_clear()

    assert len(enviados) == 1
    correo = enviados[0]
    assert correo.to == email  # type: ignore[attr-defined]
    assert "WXYZ-6789" in correo.text  # type: ignore[attr-defined]

    # El usuario puede escribirlo en minúsculas y con guion.
    reset = client.post(
        "/api/v1/auth/password/reset",
        json={"token": "wxyz-6789", "newPassword": NEW_PASSWORD},
    )
    assert reset.status_code == 204


def test_recuperacion_no_falla_si_brevo_no_responde(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.config import get_settings
    from app.integrations.mailer import MailError

    email = _email()
    _register(client, email=email)

    def falla(_mail: object) -> None:
        raise MailError("Brevo caído")

    monkeypatch.setenv("BREVO_API_KEY", "llave-de-prueba")
    get_settings.cache_clear()
    monkeypatch.setattr("app.modules.auth.services.send_mail", falla)

    assert client.post("/api/v1/auth/password/forgot", json={"email": email}).status_code == 202
    get_settings.cache_clear()
