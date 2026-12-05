"""Fixtures compartidas por las pruebas unitarias."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app

TEST_JWT_SECRET = "secreto-de-pruebas-" + "x" * 32


@pytest.fixture(autouse=True)
def jwt_secret(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Fija una clave de firma para todas las pruebas y limpia la caché."""
    monkeypatch.setenv("JWT_SECRET", TEST_JWT_SECRET)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def app() -> FastAPI:
    """Aplicación nueva por prueba, para aislar middlewares y rutas temporales."""
    return create_app()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """Cliente HTTP que ejecuta el ciclo de vida de la aplicación."""
    with TestClient(app) as test_client:
        yield test_client
