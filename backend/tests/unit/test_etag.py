"""Pruebas de ETag e `If-Match`."""

from __future__ import annotations

import pytest

from app.core.errors import ApiError
from app.core.etag import build_etag, parse_if_match


def test_el_etag_incluye_la_version() -> None:
    assert build_etag(3) == '"3"'


@pytest.mark.parametrize("value", ['"3"', "3", 'W/"3"', ' W/"3" '])
def test_if_match_acepta_formatos_habituales(value: str) -> None:
    assert parse_if_match(value) == 3


def test_if_match_asterisco_omite_la_comprobacion() -> None:
    assert parse_if_match("*") is None


def test_if_match_invalido_devuelve_validation_error() -> None:
    with pytest.raises(ApiError) as excinfo:
        parse_if_match("version-3")

    assert excinfo.value.status_code == 422
    assert excinfo.value.code == "VALIDATION_ERROR"
    assert excinfo.value.details["errors"][0]["field"] == "If-Match"
