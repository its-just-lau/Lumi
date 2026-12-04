"""Esquemas de materiales y de su estado de procesamiento."""

from __future__ import annotations

import uuid

from pydantic import Field, field_validator

from app.core.schemas import CamelModel, CamelResponse, Instant
from app.modules.materials.entities import MaterialStatus, MaterialType, ProcessingStage


class MaterialOut(CamelResponse):
    """Esquema `Material` del contrato."""

    id: uuid.UUID
    title: str
    type: MaterialType
    status: MaterialStatus
    version: int
    created_at: Instant
    updated_at: Instant
    deleted_at: Instant | None = None


class MaterialPage(CamelResponse):
    """Esquema `MaterialPage` del contrato."""

    items: list[MaterialOut]
    next_cursor: str | None
    has_more: bool
    sync_token: str
    server_time: Instant


class TextMaterialInput(CamelModel):
    """Esquema `TextMaterialInput` del contrato."""

    id: uuid.UUID
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1)

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("El título no puede estar vacío.")
        return value

    @field_validator("content")
    @classmethod
    def _clean_content(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("El contenido no puede estar vacío.")
        return value


class ProcessingStatusOut(CamelResponse):
    """Esquema `ProcessingStatus` del contrato."""

    material_id: uuid.UUID
    processing_job_id: uuid.UUID | None = None
    status: MaterialStatus
    progress_percent: int = Field(ge=0, le=100)
    stage: ProcessingStage | None = None
