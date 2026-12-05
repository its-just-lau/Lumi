"""Esquemas de semestres y materias."""

from __future__ import annotations

import uuid
from datetime import date

from pydantic import Field, field_validator, model_validator

from app.core.schemas import CamelModel, CamelResponse, Instant
from app.modules.academics.entities import SubjectStatus


class SemesterInput(CamelModel):
    """Cuerpo de `POST /semesters` y `PUT /semesters/{id}`.

    El `id` lo genera el cliente para que pueda reintentar sin duplicar filas.
    """

    id: uuid.UUID
    name: str = Field(min_length=1, max_length=120)
    start_date: date | None = None
    end_date: date | None = None

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("El nombre no puede estar vacío.")
        return value

    @model_validator(mode="after")
    def _dates_in_order(self) -> SemesterInput:
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("La fecha de inicio no puede ser posterior a la de fin.")
        return self


class SemesterOut(CamelResponse):
    """Esquema `Semester` del contrato."""

    id: uuid.UUID
    name: str
    start_date: date | None = None
    end_date: date | None = None
    version: int
    created_at: Instant
    updated_at: Instant
    deleted_at: Instant | None = None


class SemesterPage(CamelResponse):
    """Esquema `SemesterPage` del contrato."""

    items: list[SemesterOut]
    next_cursor: str | None
    has_more: bool
    sync_token: str
    server_time: Instant


class SubjectInput(CamelModel):
    """Cuerpo de `POST /subjects` y `PUT /subjects/{id}`."""

    id: uuid.UUID
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    color: str = Field(default="#6C5CE7", min_length=4, max_length=9)
    semester_id: uuid.UUID | None = None
    status: SubjectStatus = SubjectStatus.ACTIVE

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("El nombre no puede estar vacío.")
        return value

    @field_validator("color")
    @classmethod
    def _clean_color(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("El color no puede estar vacío.")
        return value


class SubjectOut(CamelResponse):
    """Esquema `Subject` del contrato."""

    id: uuid.UUID
    name: str
    description: str | None = None
    color: str
    semester_id: uuid.UUID | None = None
    status: SubjectStatus
    version: int
    created_at: Instant
    updated_at: Instant
    deleted_at: Instant | None = None


class SubjectPage(CamelResponse):
    """Esquema `SubjectPage` del contrato."""

    items: list[SubjectOut]
    next_cursor: str | None
    has_more: bool
    sync_token: str
    server_time: Instant
