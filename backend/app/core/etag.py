"""ETag e `If-Match` para las actualizaciones con control de versión."""

from __future__ import annotations

from app.core.errors import ApiError


def build_etag(version: int) -> str:
    """ETag fuerte a partir de la versión lógica del recurso."""
    return f'"{version}"'


def parse_if_match(value: str) -> int | None:
    """Convierte `If-Match` en la versión esperada.

    Acepta `"3"`, `3`, `W/"3"` y `*`. Con `*` devuelve `None`, que significa
    "cualquier versión" según la semántica HTTP.
    """
    raw = value.strip()
    if raw == "*":
        return None
    if raw.startswith("W/"):
        raw = raw[2:].strip()
    raw = raw.strip('"')

    if not raw.isdigit():
        raise ApiError(
            422,
            "VALIDATION_ERROR",
            details={
                "errors": [
                    {
                        "field": "If-Match",
                        "message": 'If-Match debe ser un ETag como "3".',
                    }
                ]
            },
        )
    return int(raw)
