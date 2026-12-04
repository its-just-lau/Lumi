"""Acceso a datos de materiales y trabajos de procesamiento."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.materials.entities import (
    Material,
    MaterialStatus,
    MaterialType,
    ProcessingJob,
    ProcessingJobStatus,
)
from app.shared.pagination import Cursor, Page, fetch_page, select_for_user
from app.shared.sync import SyncContext


class MaterialRepository:
    """Consultas y escrituras de `materials`."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(
        self,
        user_id: uuid.UUID,
        material_id: uuid.UUID,
        *,
        include_deleted: bool = False,
    ) -> Material | None:
        conditions = [Material.id == material_id, Material.user_id == user_id]
        if not include_deleted:
            conditions.append(Material.deleted_at.is_(None))
        return self.session.scalar(select(Material).where(*conditions))

    def exists(self, material_id: uuid.UUID) -> bool:
        return (
            self.session.scalar(select(Material.id).where(Material.id == material_id)) is not None
        )

    def list(
        self,
        *,
        user_id: uuid.UUID,
        sync: SyncContext,
        cursor: Cursor | None,
        limit: int,
    ) -> Page:
        statement = select_for_user(Material, user_id)
        if sync.incremental:
            statement = statement.where(Material.updated_at >= sync.watermark)
        else:
            statement = statement.where(Material.deleted_at.is_(None))
        return fetch_page(
            self.session,
            statement,
            Material,
            user_id=user_id,
            collection="materials",
            cursor=cursor,
            limit=limit,
            sync_token=sync.token,
            server_time=sync.server_time,
        )

    def create(
        self,
        *,
        user_id: uuid.UUID,
        material_id: uuid.UUID,
        title: str,
        material_type: MaterialType,
        language: str,
        storage_file_id: str | None = None,
        content_hash: str | None = None,
    ) -> Material:
        material = Material(
            id=material_id,
            user_id=user_id,
            title=title,
            type=material_type,
            status=MaterialStatus.PENDING,
            language=language,
            storage_file_id=storage_file_id,
            content_hash=content_hash,
        )
        self.session.add(material)
        return material

    def count_active(self, user_id: uuid.UUID) -> int:
        value = self.session.scalar(
            select(func.count())
            .select_from(Material)
            .where(
                Material.user_id == user_id,
                Material.deleted_at.is_(None),
            )
        )
        return int(value or 0)


class ProcessingJobRepository:
    """Consultas y escrituras de `processing_jobs`."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, job_id: uuid.UUID) -> ProcessingJob | None:
        return self.session.get(ProcessingJob, job_id)

    def latest(self, material_id: uuid.UUID) -> ProcessingJob | None:
        return self.session.scalar(
            select(ProcessingJob)
            .where(ProcessingJob.material_id == material_id)
            .order_by(ProcessingJob.created_at.desc(), ProcessingJob.id.desc())
            .limit(1)
        )

    def active(self, material_id: uuid.UUID) -> ProcessingJob | None:
        return self.session.scalar(
            select(ProcessingJob)
            .where(
                ProcessingJob.material_id == material_id,
                ProcessingJob.status.in_(
                    [ProcessingJobStatus.PENDING, ProcessingJobStatus.PROCESSING]
                ),
            )
            .order_by(ProcessingJob.created_at.desc())
            .limit(1)
        )

    def create(
        self,
        *,
        material_id: uuid.UUID,
        user_id: uuid.UUID,
        language: str,
        attempts: int = 1,
    ) -> ProcessingJob:
        job = ProcessingJob(
            material_id=material_id,
            user_id=user_id,
            language=language,
            attempts=attempts,
        )
        self.session.add(job)
        return job

    def count_active(self, user_id: uuid.UUID) -> int:
        value = self.session.scalar(
            select(func.count())
            .select_from(ProcessingJob)
            .where(
                ProcessingJob.user_id == user_id,
                ProcessingJob.status.in_(
                    [ProcessingJobStatus.PENDING, ProcessingJobStatus.PROCESSING]
                ),
            )
        )
        return int(value or 0)

    def ai_used_since(self, user_id: uuid.UUID, since: datetime) -> int:
        value = self.session.scalar(
            select(func.count())
            .select_from(ProcessingJob)
            .where(
                ProcessingJob.user_id == user_id,
                ProcessingJob.ai_used.is_(True),
                ProcessingJob.finished_at.is_not(None),
                ProcessingJob.finished_at >= since,
            )
        )
        return int(value or 0)
