"""Pipeline de procesamiento de materiales.

Etapas: validación del archivo, extracción de texto, segmentación, generación
con IA e indexación. Cada etapa actualiza `stage` y `progress_percent` para que
la app pueda mostrar el avance. Un mensaje repetido no vuelve a generar si el
material ya está completo.
"""

from __future__ import annotations

import hashlib
import io
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from pypdf import PdfReader
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.errors import ApiError
from app.integrations.ai import AiError, AiProvider
from app.integrations.interfaces import BlobStore, ContentStore
from app.modules.materials.entities import (
    Material,
    MaterialStatus,
    MaterialType,
    ProcessingJob,
    ProcessingJobStatus,
    ProcessingStage,
)

LOGGER = logging.getLogger("lumi.worker")

PDF_SIGNATURE = b"%PDF-"
PROGRESS = {
    ProcessingStage.FILE_VALIDATION: 10,
    ProcessingStage.TEXT_EXTRACTION: 30,
    ProcessingStage.SEGMENTATION: 45,
    ProcessingStage.CONTENT_GENERATION: 70,
    ProcessingStage.INDEXING: 90,
}


class PipelineError(Exception):
    """Fallo controlado del pipeline con código y si conviene reintentar."""

    def __init__(self, code: str, message: str, *, retryable: bool) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


def _fail(code: str, message: str, *, retryable: bool = False) -> PipelineError:
    return PipelineError(code, message, retryable=retryable)


def _extract_pdf(data: bytes) -> str:
    if not data.startswith(PDF_SIGNATURE):
        raise _fail("UNSUPPORTED_FILE", "El archivo no es un PDF válido.")
    try:
        reader = PdfReader(io.BytesIO(data))
        pages = [(page.extract_text() or "").strip() for page in reader.pages]
    except Exception as exc:
        raise _fail("TEXT_EXTRACTION_FAILED", "No se pudo leer el PDF.") from exc
    text = "\n\n".join(page for page in pages if page).strip()
    if not text:
        raise _fail(
            "TEXT_EXTRACTION_EMPTY",
            "El PDF no contiene texto extraíble (puede requerir OCR).",
        )
    return text


def _segment(text: str, limit: int = 4000) -> list[str]:
    """Divide el texto en bloques por párrafos, sin cortar oraciones si se puede."""
    paragraphs = [paragraph.strip() for paragraph in text.split("\n\n") if paragraph.strip()]
    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if len(current) + len(paragraph) + 2 <= limit:
            current = f"{current}\n\n{paragraph}".strip()
        else:
            if current:
                chunks.append(current)
            while len(paragraph) > limit:
                chunks.append(paragraph[:limit])
                paragraph = paragraph[limit:]
            current = paragraph
    if current:
        chunks.append(current)
    return chunks or [text[:limit]]


def _sample(chunks: list[str], max_chars: int) -> str:
    """Recorta el material para no exceder el presupuesto de tokens de la IA."""
    joined = "\n\n".join(chunks)
    if len(joined) <= max_chars:
        return joined
    return joined[:max_chars]


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _set_stage(
    session: Session,
    material: Material,
    job: ProcessingJob,
    stage: ProcessingStage,
) -> None:
    job.status = ProcessingJobStatus.PROCESSING
    job.stage = stage
    job.progress_percent = PROGRESS[stage]
    material.status = MaterialStatus.PROCESSING
    session.commit()


def _finish_failed(
    session: Session,
    material: Material | None,
    job: ProcessingJob | None,
    code: str,
    message: str,
) -> None:
    now = datetime.now(UTC)
    if job is not None:
        job.status = ProcessingJobStatus.FAILED
        job.error_code = code
        job.error_message = message[:2000]
        job.finished_at = now
    if material is not None:
        material.status = MaterialStatus.FAILED
    session.commit()


def run_material_pipeline(
    *,
    job_id: uuid.UUID,
    material_id: uuid.UUID,
    user_id: uuid.UUID,
    session_factory: sessionmaker[Session],
    blob_store: BlobStore,
    content_store: ContentStore,
    ai_provider: AiProvider,
) -> dict[str, Any] | None:
    """Ejecuta todas las etapas y devuelve el contenido generado.

    Es idempotente: si el material ya está completo no vuelve a llamar a la IA.
    """
    settings = get_settings()
    with session_factory() as session:
        job = session.get(ProcessingJob, job_id)
        material = session.get(Material, material_id)
        if job is None or material is None:
            LOGGER.warning("Trabajo %s o material %s inexistente", job_id, material_id)
            return None
        if str(job.user_id) != str(user_id):
            _finish_failed(session, material, job, "INVALID_JOB", "El trabajo no coincide.")
            raise _fail("INVALID_JOB", "El trabajo no coincide con el usuario.")

        if material.deleted_at is not None:
            _finish_failed(session, material, job, "RESOURCE_DELETED", "El material fue eliminado.")
            raise _fail("RESOURCE_DELETED", "El material fue eliminado.")

        if job.status == ProcessingJobStatus.COMPLETED:
            return None
        if material.status == MaterialStatus.COMPLETED:
            job.status = ProcessingJobStatus.COMPLETED
            job.progress_percent = 100
            job.stage = None
            job.finished_at = datetime.now(UTC)
            session.commit()
            return None

        job.started_at = job.started_at or datetime.now(UTC)
        job.error_code = None
        job.error_message = None

        try:
            # 1. Validación del archivo de origen.
            _set_stage(session, material, job, ProcessingStage.FILE_VALIDATION)
            if material.type == MaterialType.PDF:
                if not material.storage_file_id:
                    raise _fail("UNSUPPORTED_FILE", "El PDF no tiene archivo asociado.")
                try:
                    data = blob_store.get(material.storage_file_id)
                except (KeyError, ApiError) as exc:
                    raise _fail(
                        "FILE_UNAVAILABLE",
                        "No se pudo recuperar el archivo original.",
                        retryable=True,
                    ) from exc
                if len(data) > settings.material_max_bytes:
                    raise _fail("FILE_TOO_LARGE", "El archivo supera el máximo permitido.")
                if not data.startswith(PDF_SIGNATURE):
                    raise _fail("UNSUPPORTED_FILE", "El archivo no es un PDF válido.")
            else:
                data = b""

            # 2. Extracción de texto.
            _set_stage(session, material, job, ProcessingStage.TEXT_EXTRACTION)
            if material.type == MaterialType.PDF:
                text = _extract_pdf(data)
            else:
                text = content_store.get_text(str(material.id)) or ""
                if not text.strip():
                    raise _fail("TEXT_EXTRACTION_EMPTY", "El material de texto está vacío.")
            text = text.strip()
            content_hash = _hash(text)

            # 3. Segmentación.
            _set_stage(session, material, job, ProcessingStage.SEGMENTATION)
            chunks = _segment(text)
            source_text = _sample(chunks, settings.ai_max_source_chars)
            if not source_text.strip():
                raise _fail("TEXT_EXTRACTION_EMPTY", "No hay texto para generar contenido.")

            # 4. Generación con IA, con caché por hash para no pagar dos veces.
            _set_stage(session, material, job, ProcessingStage.CONTENT_GENERATION)
            cached = content_store.get_cached(content_hash, job.language)
            ai_used = False
            if cached is not None:
                payload = cached
            else:
                try:
                    generated = ai_provider.generate(
                        title=material.title,
                        text=source_text,
                        language=job.language,
                    )
                except AiError as exc:
                    raise _fail(exc.code, exc.message, retryable=exc.retryable) from exc
                payload = generated.as_payload()
                content_store.save_cache(content_hash, job.language, payload)
                ai_used = True

            # 5. Indexación del contenido generado.
            _set_stage(session, material, job, ProcessingStage.INDEXING)
            content_store.save_generated(
                str(material.id),
                str(material.user_id),
                content_hash=content_hash,
                language=job.language,
                payload=payload,
            )
            content_store.save_index(
                str(material.id),
                str(material.user_id),
                lessons=list(payload.get("lessons", [])),
                flashcards=list(payload.get("flashcards", [])),
                quizzes=list(payload.get("quizzes", [])),
            )

            now = datetime.now(UTC)
            job.status = ProcessingJobStatus.COMPLETED
            job.stage = None
            job.progress_percent = 100
            job.ai_used = ai_used
            job.finished_at = now
            material.status = MaterialStatus.COMPLETED
            material.content_hash = content_hash
            material.processed_at = now
            session.commit()
            return payload
        except PipelineError as exc:
            session.rollback()
            _finish_failed(session, material, job, exc.code, exc.message)
            raise
        except ApiError as exc:
            session.rollback()
            _finish_failed(session, material, job, exc.code, exc.code)
            raise _fail(exc.code, exc.code, retryable=True) from exc
        except Exception as exc:
            LOGGER.exception("Fallo inesperado en el trabajo %s", job_id)
            session.rollback()
            _finish_failed(
                session,
                material,
                job,
                "PIPELINE_ERROR",
                "Ocurrió un error inesperado al procesar el material.",
            )
            raise _fail(
                "PIPELINE_ERROR",
                "Ocurrió un error inesperado al procesar el material.",
                retryable=True,
            ) from exc


def run_from_message(
    message: dict[str, Any],
    *,
    session_factory: sessionmaker[Session],
    blob_store: BlobStore,
    content_store: ContentStore,
    ai_provider: AiProvider,
) -> dict[str, Any] | None:
    """Convierte el mensaje de RabbitMQ y ejecuta el pipeline."""
    try:
        job_id = uuid.UUID(str(message["jobId"]))
        material_id = uuid.UUID(str(message["materialId"]))
        user_id = uuid.UUID(str(message["userId"]))
    except (KeyError, ValueError) as exc:
        raise _fail("INVALID_MESSAGE", "El mensaje no tiene los campos esperados.") from exc
    return run_material_pipeline(
        job_id=job_id,
        material_id=material_id,
        user_id=user_id,
        session_factory=session_factory,
        blob_store=blob_store,
        content_store=content_store,
        ai_provider=ai_provider,
    )


def stage_progress(stage: ProcessingStage) -> int:
    """Porcentaje asociado a una etapa (útil en pruebas y documentación)."""
    return PROGRESS[stage]


__all__ = [
    "PipelineError",
    "run_from_message",
    "run_material_pipeline",
    "stage_progress",
]
