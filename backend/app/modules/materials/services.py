"""Reglas de negocio de materiales, carga de archivos y encolado."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, time
from pathlib import Path
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError
from app.integrations.interfaces import BlobStore, ContentStore
from app.integrations.rabbitmq import JobPublisher, job_message
from app.modules.auth.entities import User
from app.modules.gamification.rewards import user_zone
from app.modules.gamification.services import RewardService
from app.modules.materials.entities import (
    Material,
    MaterialStatus,
    MaterialType,
    ProcessingJob,
    ProcessingJobStatus,
)
from app.modules.materials.repositories import MaterialRepository, ProcessingJobRepository
from app.modules.materials.schemas import (
    MaterialOut,
    MaterialPage,
    ProcessingStatusOut,
    TextMaterialInput,
)
from app.shared.pagination import decode_cursor
from app.shared.sync import resolve_sync

LOGGER = logging.getLogger("lumi.materials")

PDF_SIGNATURE = b"%PDF-"


def _not_found() -> ApiError:
    return ApiError(404, "NOT_FOUND")


def _conflict(reason: str) -> ApiError:
    return ApiError(409, "CONFLICT", details={"reason": reason})


def _invalid(field: str, message: str) -> ApiError:
    return ApiError(
        422,
        "VALIDATION_ERROR",
        details={"errors": [{"field": field, "message": message}]},
    )


def _status_out(material: Material, job: ProcessingJob | None) -> ProcessingStatusOut:
    return ProcessingStatusOut(
        material_id=material.id,
        processing_job_id=job.id if job is not None else None,
        status=job.status if job is not None else material.status,
        progress_percent=job.progress_percent if job is not None else 0,
        stage=job.stage if job is not None else None,
    )


class MaterialService:
    """Carga, consulta, borrado y encolado de materiales."""

    def __init__(
        self,
        session: Session,
        blob_store: BlobStore,
        content_store: ContentStore,
        publisher: JobPublisher,
    ) -> None:
        self.session = session
        self.blob_store = blob_store
        self.content_store = content_store
        self.publisher = publisher
        self.materials = MaterialRepository(session)
        self.jobs = ProcessingJobRepository(session)

    # ----- Consultas -----

    def list(
        self,
        user: User,
        *,
        sync_token: str | None,
        sync_run: str | None,
        cursor: str | None,
        limit: int,
    ) -> MaterialPage:
        sync = resolve_sync(
            self.session,
            user.id,
            sync_token=sync_token,
            sync_run=sync_run,
        )
        decoded = decode_cursor(cursor, user_id=user.id, collection="materials") if cursor else None
        page = self.materials.list(
            user_id=user.id,
            sync=sync,
            cursor=decoded,
            limit=limit,
        )
        return MaterialPage(
            items=[MaterialOut.model_validate(item) for item in page.items],
            next_cursor=page.next_cursor,
            has_more=page.has_more,
            sync_token=page.sync_token,
            server_time=page.server_time,
        )

    def get(self, user: User, material_id: uuid.UUID) -> MaterialOut:
        material = self.materials.get(user.id, material_id)
        if material is None:
            raise _not_found()
        return MaterialOut.model_validate(material)

    def require(self, user: User, material_id: uuid.UUID) -> Material:
        material = self.materials.get(user.id, material_id)
        if material is None:
            raise _not_found()
        return material

    # ----- Creación -----

    def create_text(
        self,
        user: User,
        payload: TextMaterialInput,
        *,
        language: str,
    ) -> MaterialOut:
        limit = get_settings().material_max_text_chars
        if len(payload.content) > limit:
            raise _invalid(
                "content",
                f"El texto supera el máximo de {limit} caracteres.",
            )
        if self.materials.exists(payload.id):
            raise ApiError(
                409,
                "CONFLICT",
                details={"reason": "ID_ALREADY_EXISTS", "id": str(payload.id)},
            )

        material = self.materials.create(
            user_id=user.id,
            material_id=payload.id,
            title=payload.title,
            material_type=MaterialType.TEXT,
            language=language,
        )
        try:
            self.session.flush()
        except IntegrityError as exc:
            self.session.rollback()
            raise ApiError(
                409,
                "CONFLICT",
                details={"reason": "ID_ALREADY_EXISTS", "id": str(payload.id)},
            ) from exc

        self.content_store.save_text(str(material.id), str(user.id), payload.content)
        RewardService(self.session).evaluate(user)
        self.session.commit()
        return MaterialOut.model_validate(material)

    def upload(
        self,
        user: User,
        *,
        filename: str,
        content_type: str,
        data: bytes,
        title: str | None,
        language: str,
    ) -> MaterialOut:
        settings = get_settings()
        if len(data) > settings.material_max_bytes:
            raise ApiError(413, "FILE_TOO_LARGE")
        if not data:
            raise ApiError(415, "UNSUPPORTED_FILE")

        suffix = Path(filename or "").suffix.lower()
        is_pdf = content_type == "application/pdf" or suffix == ".pdf"
        if not is_pdf or not data.startswith(PDF_SIGNATURE):
            raise ApiError(415, "UNSUPPORTED_FILE")

        cleaned_title = (title or Path(filename).stem or "Material").strip()[:200]
        if not cleaned_title:
            cleaned_title = "Material"

        material_id = uuid.uuid4()
        file_id = self.blob_store.put(
            data,
            filename=filename or f"{material_id}.pdf",
            content_type="application/pdf",
            metadata={"userId": str(user.id), "materialId": str(material_id)},
        )
        material = self.materials.create(
            user_id=user.id,
            material_id=material_id,
            title=cleaned_title,
            material_type=MaterialType.PDF,
            language=language,
            storage_file_id=file_id,
        )
        RewardService(self.session).evaluate(user)
        self.session.commit()
        return MaterialOut.model_validate(material)

    # ----- Borrado -----

    def delete(self, user: User, material_id: uuid.UUID) -> None:
        material = self.require(user, material_id)
        material.deleted_at = datetime.now(UTC)
        material.version += 1
        try:
            self.content_store.delete_material(str(material.id))
        except ApiError:
            LOGGER.warning("No se pudo borrar el contenido del material %s", material.id)
        if material.storage_file_id:
            try:
                self.blob_store.delete(material.storage_file_id)
            except (ApiError, KeyError):
                LOGGER.warning("No se pudo borrar el archivo del material %s", material.id)
        self.session.commit()

    # ----- Procesamiento -----

    def process(self, user: User, material_id: uuid.UUID, *, language: str) -> ProcessingStatusOut:
        material = self.require(user, material_id)
        if material.status == MaterialStatus.COMPLETED:
            return _status_out(material, self.jobs.latest(material.id))
        if material.status == MaterialStatus.FAILED:
            raise _conflict("MATERIAL_FAILED")

        active = self.jobs.active(material.id)
        if active is not None:
            return _status_out(material, active)

        self._ensure_capacity(user)
        material.language = language
        job = self.jobs.create(
            material_id=material.id,
            user_id=user.id,
            language=language,
        )
        self.session.flush()
        self.session.commit()
        self._publish(user, material, job)
        return _status_out(material, job)

    def processing(self, user: User, material_id: uuid.UUID) -> ProcessingStatusOut:
        material = self.require(user, material_id)
        return _status_out(material, self.jobs.latest(material.id))

    def retry(self, user: User, material_id: uuid.UUID, *, language: str) -> ProcessingStatusOut:
        material = self.require(user, material_id)
        if material.status != MaterialStatus.FAILED:
            raise _conflict("MATERIAL_NOT_FAILED")
        latest = self.jobs.latest(material.id)
        if latest is None:
            raise _conflict("MATERIAL_NOT_PROCESSED")

        self._ensure_capacity(user)
        material.language = language
        job = self.jobs.create(
            material_id=material.id,
            user_id=user.id,
            language=language,
            attempts=latest.attempts + 1,
        )
        material.status = MaterialStatus.PENDING
        self.session.flush()
        self.session.commit()
        self._publish(user, material, job)
        return _status_out(material, job)

    def _publish(self, user: User, material: Material, job: ProcessingJob) -> None:
        message = job_message(
            job_id=job.id,
            material_id=material.id,
            user_id=user.id,
            language=job.language,
        )
        try:
            self.publisher.publish(message)
        except Exception as exc:
            LOGGER.exception("No se pudo publicar el trabajo %s", job.id)
            job.status = ProcessingJobStatus.FAILED
            job.error_code = "PUBLISH_FAILED"
            job.error_message = "No se pudo encolar el trabajo."
            job.finished_at = datetime.now(UTC)
            material.status = MaterialStatus.FAILED
            self.session.commit()
            raise ApiError(503, "SERVICE_UNAVAILABLE") from exc

    def _ensure_capacity(self, user: User) -> None:
        """Aplica cuota diaria de IA y límite de trabajos simultáneos."""
        settings = get_settings()
        since = datetime.combine(
            datetime.now(UTC).astimezone(user_zone(user.time_zone)).date(),
            time.min,
            tzinfo=user_zone(user.time_zone),
        ).astimezone(UTC)
        used = self.jobs.ai_used_since(user.id, since)
        if used >= settings.ai_daily_limit_per_user:
            raise ApiError(
                429,
                "QUOTA_EXCEEDED",
                details={
                    "limit": settings.ai_daily_limit_per_user,
                    "used": used,
                },
            )
        active = self.jobs.count_active(user.id)
        if active >= settings.material_max_pending_jobs:
            raise ApiError(
                429,
                "RATE_LIMITED",
                details={"limit": settings.material_max_pending_jobs},
            )

    # ----- Apoyo a aprendizaje -----

    def completed_content(self, user: User, material_id: uuid.UUID) -> dict[str, Any]:
        """Contenido generado de un material listo, o error de conflicto."""
        material = self.require(user, material_id)
        if material.status != MaterialStatus.COMPLETED:
            raise _conflict("MATERIAL_NOT_READY")
        generated = self.content_store.get_generated(str(material.id))
        if generated is None:
            raise _conflict("MATERIAL_CONTENT_MISSING")
        payload = generated.get("payload") or {}
        if not isinstance(payload, dict):
            raise _conflict("MATERIAL_CONTENT_MISSING")
        return payload
