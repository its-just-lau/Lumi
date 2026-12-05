"""Fixtures de las pruebas de integración con PostgreSQL.

Estas pruebas solo corren si `TEST_DATABASE_URL` apunta a una base **dedicada a
pruebas**. El fixture borra y recrea todo el esquema al empezar, así que nunca
debe apuntar a la base de desarrollo o producción.

En local se puede usar la instancia de PostgreSQL instalada en Windows o una
base de Neon exclusiva para pruebas. En GitHub Actions el workflow de backend
levanta un contenedor `postgres:17` y define esta variable.
"""

from __future__ import annotations

import os
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from tests.integration.fakes import FakeAiProvider, FakePushSender, ImmediatePublisher

from app.core.config import get_settings
from app.core.database import get_session_factory, reset_engine
from app.integrations.dependencies import (
    get_ai_provider,
    get_blob_store,
    get_content_store,
    get_job_publisher,
    get_push_sender,
)
from app.integrations.memory import InMemoryBlobStore, InMemoryContentStore

BACKEND_DIR = Path(__file__).resolve().parents[2]
PASSWORD = "ClaveSegura123"


@pytest.fixture(scope="session")
def database_url() -> str:
    """URL de la base de pruebas; omite el módulo si no está definida."""
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip(
            "TEST_DATABASE_URL no está configurada: se omiten las pruebas de "
            "integración con PostgreSQL."
        )
    return url


@pytest.fixture(scope="session", autouse=True)
def esquema_migrado(database_url: str) -> str:
    """Recrea el esquema con Alembic antes de las pruebas de integración."""
    os.environ["DATABASE_URL"] = database_url
    get_settings.cache_clear()
    reset_engine()

    config = Config(str(BACKEND_DIR / "alembic.ini"))
    command.downgrade(config, "base")
    command.upgrade(config, "head")

    yield database_url

    os.environ.pop("DATABASE_URL", None)
    get_settings.cache_clear()
    reset_engine()


@pytest.fixture(autouse=True)
def backends(app: FastAPI, esquema_migrado: str) -> SimpleNamespace:
    """Reemplaza MongoDB, RabbitMQ y Gemini por dobles en memoria."""
    blob_store = InMemoryBlobStore()
    content_store = InMemoryContentStore()
    ai_provider = FakeAiProvider()
    push_sender = FakePushSender()
    publisher = ImmediatePublisher(
        blob_store=blob_store,
        content_store=content_store,
        ai_provider=ai_provider,
    )
    app.dependency_overrides[get_blob_store] = lambda: blob_store
    app.dependency_overrides[get_content_store] = lambda: content_store
    app.dependency_overrides[get_ai_provider] = lambda: ai_provider
    app.dependency_overrides[get_job_publisher] = lambda: publisher
    app.dependency_overrides[get_push_sender] = lambda: push_sender
    yield SimpleNamespace(
        blob_store=blob_store,
        content_store=content_store,
        ai_provider=ai_provider,
        publisher=publisher,
        push_sender=push_sender,
    )
    app.dependency_overrides.clear()


def _registrar(client: TestClient) -> dict[str, object]:
    """Crea una cuenta nueva y devuelve sus cabeceras autenticadas."""
    email = f"fase4-{uuid.uuid4().hex[:12]}@example.com"
    response = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Usuario de pruebas",
            "email": email,
            "password": PASSWORD,
            "timeZone": "America/Monterrey",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    return {
        "id": body["user"]["id"],
        "email": email,
        "headers": {"Authorization": f"Bearer {body['accessToken']}"},
    }


@pytest.fixture
def usuario(client: TestClient) -> dict[str, object]:
    """Usuario autenticado dueño de los datos de la prueba."""
    return _registrar(client)


@pytest.fixture
def otro_usuario(client: TestClient) -> dict[str, object]:
    """Segundo usuario para comprobar el aislamiento entre cuentas."""
    return _registrar(client)


@pytest.fixture(scope="session")
def catalogo(esquema_migrado: str) -> dict[str, object]:
    """Carga el catálogo de logros y artículos de la tienda en la base de pruebas."""
    from scripts.seed_demo import _seed_catalogs

    reset_engine()
    with get_session_factory()() as session:
        achievement_ids = _seed_catalogs(session)
        session.commit()
    return {"achievements": achievement_ids}
