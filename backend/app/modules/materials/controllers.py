"""Rutas de materiales y de su procesamiento con IA."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    Path,
    Query,
    Response,
    UploadFile,
    status,
)

from app.core.config import get_settings
from app.core.i18n import resolve_locale
from app.integrations.dependencies import get_blob_store, get_content_store, get_job_publisher
from app.integrations.interfaces import BlobStore, ContentStore
from app.integrations.rabbitmq import JobPublisher
from app.modules.auth.dependencies import CurrentUser, SessionDep
from app.modules.materials.schemas import (
    MaterialOut,
    MaterialPage,
    ProcessingStatusOut,
    TextMaterialInput,
)
from app.modules.materials.services import MaterialService

router = APIRouter(prefix="/materials", tags=["Materials"])

MaterialId = Annotated[uuid.UUID, Path(alias="materialId")]
SyncToken = Annotated[str | None, Query(alias="syncToken")]
SyncRun = Annotated[str | None, Query(alias="syncRun")]
Cursor = Annotated[str | None, Query()]
Limit = Annotated[int, Query(ge=1, le=100)]
AcceptLanguage = Annotated[str | None, Header(alias="Accept-Language")]

BlobStoreDep = Annotated[BlobStore, Depends(get_blob_store)]
ContentStoreDep = Annotated[ContentStore, Depends(get_content_store)]
PublisherDep = Annotated[JobPublisher, Depends(get_job_publisher)]


def _language(accept_language: str | None) -> str:
    return resolve_locale(accept_language)


@router.get(
    "",
    response_model=MaterialPage,
    summary="Listar y sincronizar materiales",
    operation_id="listMaterials",
)
def list_materials(
    user: CurrentUser,
    session: SessionDep,
    blob_store: BlobStoreDep,
    content_store: ContentStoreDep,
    publisher: PublisherDep,
    sync_token: SyncToken = None,
    sync_run: SyncRun = None,
    cursor: Cursor = None,
    limit: Limit = 100,
) -> MaterialPage:
    return MaterialService(session, blob_store, content_store, publisher).list(
        user,
        sync_token=sync_token,
        sync_run=sync_run,
        cursor=cursor,
        limit=limit,
    )


@router.post(
    "",
    response_model=MaterialOut,
    status_code=status.HTTP_201_CREATED,
    summary="Crear material de texto",
    operation_id="createTextMaterial",
)
def create_text_material(
    payload: TextMaterialInput,
    user: CurrentUser,
    session: SessionDep,
    blob_store: BlobStoreDep,
    content_store: ContentStoreDep,
    publisher: PublisherDep,
    accept_language: AcceptLanguage = None,
) -> MaterialOut:
    return MaterialService(session, blob_store, content_store, publisher).create_text(
        user,
        payload,
        language=_language(accept_language),
    )


@router.post(
    "/upload",
    response_model=MaterialOut,
    status_code=status.HTTP_201_CREATED,
    summary="Subir PDF",
    operation_id="uploadPdf",
)
async def upload_material(
    user: CurrentUser,
    session: SessionDep,
    blob_store: BlobStoreDep,
    content_store: ContentStoreDep,
    publisher: PublisherDep,
    file: Annotated[UploadFile, File()],
    title: Annotated[str | None, Form()] = None,
    accept_language: AcceptLanguage = None,
) -> MaterialOut:
    data = await file.read(get_settings().material_max_bytes + 1)
    return MaterialService(session, blob_store, content_store, publisher).upload(
        user,
        filename=file.filename or "",
        content_type=file.content_type or "",
        data=data,
        title=title,
        language=_language(accept_language),
    )


@router.get(
    "/{materialId}",
    response_model=MaterialOut,
    summary="Consultar material",
    operation_id="getMaterial",
)
def get_material(
    material_id: MaterialId,
    user: CurrentUser,
    session: SessionDep,
    blob_store: BlobStoreDep,
    content_store: ContentStoreDep,
    publisher: PublisherDep,
) -> MaterialOut:
    return MaterialService(session, blob_store, content_store, publisher).get(user, material_id)


@router.delete(
    "/{materialId}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar material",
    description="Borrado lógico: el material deja de aparecer en las listas.",
    operation_id="deleteMaterial",
)
def delete_material(
    material_id: MaterialId,
    user: CurrentUser,
    session: SessionDep,
    blob_store: BlobStoreDep,
    content_store: ContentStoreDep,
    publisher: PublisherDep,
) -> Response:
    MaterialService(session, blob_store, content_store, publisher).delete(user, material_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{materialId}/process",
    response_model=ProcessingStatusOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Encolar procesamiento",
    operation_id="processMaterial",
)
def process_material(
    material_id: MaterialId,
    user: CurrentUser,
    session: SessionDep,
    blob_store: BlobStoreDep,
    content_store: ContentStoreDep,
    publisher: PublisherDep,
    accept_language: AcceptLanguage = None,
) -> ProcessingStatusOut:
    return MaterialService(session, blob_store, content_store, publisher).process(
        user,
        material_id,
        language=_language(accept_language),
    )


@router.get(
    "/{materialId}/processing",
    response_model=ProcessingStatusOut,
    summary="Consultar estado de procesamiento",
    operation_id="getMaterialProcessing",
)
def get_material_processing(
    material_id: MaterialId,
    user: CurrentUser,
    session: SessionDep,
    blob_store: BlobStoreDep,
    content_store: ContentStoreDep,
    publisher: PublisherDep,
) -> ProcessingStatusOut:
    return MaterialService(session, blob_store, content_store, publisher).processing(
        user, material_id
    )


@router.post(
    "/{materialId}/retry",
    response_model=ProcessingStatusOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Reintentar procesamiento fallido",
    operation_id="retryMaterialProcessing",
)
def retry_material_processing(
    material_id: MaterialId,
    user: CurrentUser,
    session: SessionDep,
    blob_store: BlobStoreDep,
    content_store: ContentStoreDep,
    publisher: PublisherDep,
    accept_language: AcceptLanguage = None,
) -> ProcessingStatusOut:
    return MaterialService(session, blob_store, content_store, publisher).retry(
        user,
        material_id,
        language=_language(accept_language),
    )
