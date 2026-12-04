"""Entidades de materiales y trabajos de procesamiento con IA.

El archivo original (PDF) y el contenido generado viven en MongoDB; aquí solo
se guarda el estado que el contrato expone y lo necesario para sincronizar.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy import Uuid as SAUuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import (
    Base,
    SoftDeleteMixin,
    TimestampMixin,
    VersionMixin,
    enum_type,
)


class MaterialType(StrEnum):
    TEXT = "text"
    PDF = "pdf"


class MaterialStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class ProcessingStage(StrEnum):
    FILE_VALIDATION = "file_validation"
    TEXT_EXTRACTION = "text_extraction"
    OCR = "ocr"
    SEGMENTATION = "segmentation"
    CONTENT_GENERATION = "content_generation"
    INDEXING = "indexing"


class Material(Base, TimestampMixin, VersionMixin, SoftDeleteMixin):
    """Metadatos de un material de estudio."""

    __tablename__ = "materials"
    __table_args__ = (
        Index("ix_materials_user_updated_id", "user_id", "updated_at", "id"),
        Index("ix_materials_content_hash", "content_hash"),
    )

    id: Mapped[uuid.UUID] = mapped_column(SAUuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    type: Mapped[MaterialType] = mapped_column(
        enum_type(MaterialType, "material_type", 10),
        nullable=False,
    )
    status: Mapped[MaterialStatus] = mapped_column(
        enum_type(MaterialStatus, "material_status", 20),
        nullable=False,
        default=MaterialStatus.PENDING,
        server_default=MaterialStatus.PENDING.value,
    )
    # SHA-256 del texto extraído; permite reutilizar la generación ya pagada.
    content_hash: Mapped[str | None] = mapped_column(String(64))
    # Identificador del archivo en GridFS (solo PDF).
    storage_file_id: Mapped[str | None] = mapped_column(String(64))
    language: Mapped[str] = mapped_column(
        String(8), nullable=False, default="es", server_default="es"
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProcessingJobStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class ProcessingJob(Base, TimestampMixin):
    """Trabajo de procesamiento publicado en RabbitMQ.

    Cada reintento crea una fila nueva; el estado vigente es el del trabajo más
    reciente del material. `ai_used` marca los trabajos que sí llamaron a Gemini,
    que son los que consumen la cuota diaria.
    """

    __tablename__ = "processing_jobs"
    __table_args__ = (
        Index("ix_processing_jobs_material_created", "material_id", "created_at"),
        Index("ix_processing_jobs_user_created", "user_id", "created_at"),
        CheckConstraint(
            "progress_percent >= 0 AND progress_percent <= 100",
            name="progress_percent_valido",
        ),
        CheckConstraint("attempts >= 1", name="attempts_positivo"),
    )

    id: Mapped[uuid.UUID] = mapped_column(SAUuid, primary_key=True, default=uuid.uuid4)
    material_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("materials.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[ProcessingJobStatus] = mapped_column(
        enum_type(ProcessingJobStatus, "processing_job_status", 20),
        nullable=False,
        default=ProcessingJobStatus.PENDING,
        server_default=ProcessingJobStatus.PENDING.value,
    )
    stage: Mapped[ProcessingStage | None] = mapped_column(
        enum_type(ProcessingStage, "processing_stage", 30)
    )
    progress_percent: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    ai_used: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    language: Mapped[str] = mapped_column(
        String(8), nullable=False, default="es", server_default="es"
    )
    error_code: Mapped[str | None] = mapped_column(String(60))
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
