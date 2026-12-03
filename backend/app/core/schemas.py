"""Esquemas base compartidos por los módulos."""

from __future__ import annotations

from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AfterValidator, BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    """Modelo que expone y acepta `camelCase`, como el contrato del API.

    `populate_by_name` permite construir los modelos con los nombres de Python
    en el código y en las pruebas.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


def _validate_time_zone(value: str) -> str:
    """Comprueba que sea un identificador IANA que exista en `zoneinfo`."""
    value = value.strip()
    if not value or len(value) > 64:
        raise ValueError("La zona horaria debe ser un identificador IANA de hasta 64 caracteres.")
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("La zona horaria no es un identificador IANA válido.") from exc
    return value


# `TimeZone` del contrato: identificador IANA, por ejemplo `America/Monterrey`.
TimeZone = Annotated[str, AfterValidator(_validate_time_zone)]
