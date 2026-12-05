"""Esquemas base compartidos por los módulos."""

from __future__ import annotations

import re
from datetime import UTC, datetime, time
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AfterValidator, BaseModel, ConfigDict, PlainSerializer
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    """Modelo que expone y acepta `camelCase`, como el contrato del API.

    `populate_by_name` permite construir los modelos con los nombres de Python
    en el código y en las pruebas.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class CamelResponse(CamelModel):
    """Modelo de respuesta que además se puede construir desde una entidad ORM."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


def _normalize_instant(value: datetime) -> datetime:
    """Exige un instante con zona horaria y lo normaliza a UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("El instante debe incluir zona horaria (por ejemplo, terminado en Z).")
    return value.astimezone(UTC)


def _serialize_instant(value: datetime) -> str:
    """Serializa en ISO 8601 UTC terminado en `Z`, como pide el contrato."""
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _serialize_local_time(value: time) -> str:
    """Serializa una hora local como `HH:mm` (sin segundos)."""
    return value.strftime("%H:%M")


# `Instant` del contrato: `datetime` con zona horaria; en JSON viaja en UTC con `Z`.
Instant = Annotated[
    datetime,
    AfterValidator(_normalize_instant),
    PlainSerializer(_serialize_instant, return_type=str, when_used="json"),
]

# `dueTime` del contrato: hora local de 24 horas sin segundos.
LocalTime = Annotated[
    time,
    PlainSerializer(_serialize_local_time, return_type=str, when_used="json"),
]


_TIME_ZONE_PATTERN = re.compile(r"^[A-Za-z0-9_+\-/]+$")


def _validate_time_zone(value: str) -> str:
    """Comprueba que sea un identificador IANA que exista en `zoneinfo`."""
    value = value.strip()
    if not value or len(value) > 64 or not _TIME_ZONE_PATTERN.fullmatch(value):
        raise ValueError("La zona horaria debe ser un identificador IANA de hasta 64 caracteres.")
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
        # En Windows, un nombre con caracteres extraños hace que `zoneinfo`
        # falle leyendo el archivo de la zona (OSError) en vez de responder
        # que no existe. Se trata igual: es una entrada inválida, no un 500.
        raise ValueError("La zona horaria no es un identificador IANA válido.") from exc
    return value


# `TimeZone` del contrato: identificador IANA, por ejemplo `America/Monterrey`.
TimeZone = Annotated[str, AfterValidator(_validate_time_zone)]
