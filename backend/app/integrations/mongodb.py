"""Almacenamiento del contenido de materiales en MongoDB y GridFS.

El texto extraído, el contenido generado y los PDF originales no encajan en el
modelo relacional: son documentos grandes, variables en forma y se leen siempre
por material. PostgreSQL conserva el estado y el historial del usuario.
"""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime
from typing import Any

from bson import ObjectId
from gridfs import GridFSBucket
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from app.core.config import get_settings
from app.core.errors import ApiError

LOGGER = logging.getLogger("lumi.mongodb")

BUCKET_NAME = "materials"
TEXT_COLLECTION = "material_texts"
GENERATED_COLLECTION = "generated_content"
CACHE_COLLECTION = "generated_cache"
INDEX_COLLECTION = "learning_index"

_client: MongoClient[dict[str, Any]] | None = None
_lock = threading.Lock()


def _unavailable() -> ApiError:
    return ApiError(503, "SERVICE_UNAVAILABLE")


def get_client() -> MongoClient[dict[str, Any]]:
    """Crea el cliente de MongoDB una sola vez por proceso."""
    global _client
    with _lock:
        if _client is None:
            settings = get_settings()
            try:
                _client = MongoClient(
                    settings.mongodb_uri,
                    serverSelectionTimeoutMS=5000,
                    tz_aware=True,
                )
            except PyMongoError as exc:
                LOGGER.exception("No se pudo crear el cliente de MongoDB")
                raise _unavailable() from exc
        return _client


def get_database() -> Any:
    return get_client()[get_settings().mongodb_db]


def reset_client() -> None:
    """Cierra el cliente (pruebas y cambios de configuración)."""
    global _client
    with _lock:
        if _client is not None:
            _client.close()
        _client = None


class MongoBlobStore:
    """Archivos originales en GridFS, dentro del bucket `materials`."""

    def __init__(self, bucket: GridFSBucket | None = None) -> None:
        self._bucket = bucket

    @property
    def bucket(self) -> GridFSBucket:
        if self._bucket is None:
            self._bucket = GridFSBucket(get_database(), bucket_name=BUCKET_NAME)
        return self._bucket

    def put(
        self,
        data: bytes,
        *,
        filename: str,
        content_type: str,
        metadata: dict[str, str] | None = None,
    ) -> str:
        try:
            file_id = self.bucket.upload_from_stream(
                filename,
                data,
                metadata={"contentType": content_type, **(metadata or {})},
            )
        except PyMongoError as exc:
            LOGGER.exception("No se pudo guardar el archivo en GridFS")
            raise _unavailable() from exc
        return str(file_id)

    def get(self, file_id: str) -> bytes:
        try:
            stream = self.bucket.open_download_stream(ObjectId(file_id))
            return stream.read()
        except PyMongoError as exc:
            LOGGER.exception("No se pudo leer el archivo de GridFS")
            raise _unavailable() from exc

    def delete(self, file_id: str) -> None:
        try:
            self.bucket.delete(ObjectId(file_id))
        except PyMongoError as exc:
            LOGGER.exception("No se pudo borrar el archivo de GridFS")
            raise _unavailable() from exc


class MongoContentStore:
    """Texto de origen y contenido generado, con caché por hash."""

    @property
    def database(self) -> Any:
        return get_database()

    def save_text(self, material_id: str, user_id: str, content: str) -> None:
        try:
            self.database[TEXT_COLLECTION].replace_one(
                {"_id": material_id},
                {
                    "materialId": material_id,
                    "userId": user_id,
                    "content": content,
                    "updatedAt": datetime.now(UTC),
                },
                upsert=True,
            )
        except PyMongoError as exc:
            LOGGER.exception("No se pudo guardar el texto del material")
            raise _unavailable() from exc

    def get_text(self, material_id: str) -> str | None:
        try:
            document = self.database[TEXT_COLLECTION].find_one({"_id": material_id})
        except PyMongoError as exc:
            LOGGER.exception("No se pudo leer el texto del material")
            raise _unavailable() from exc
        return None if document is None else str(document.get("content", ""))

    def save_generated(
        self,
        material_id: str,
        user_id: str,
        *,
        content_hash: str,
        language: str,
        payload: dict[str, Any],
    ) -> None:
        try:
            self.database[GENERATED_COLLECTION].replace_one(
                {"_id": material_id},
                {
                    "materialId": material_id,
                    "userId": user_id,
                    "contentHash": content_hash,
                    "language": language,
                    "payload": payload,
                    "generatedAt": datetime.now(UTC),
                },
                upsert=True,
            )
        except PyMongoError as exc:
            LOGGER.exception("No se pudo guardar el contenido generado")
            raise _unavailable() from exc

    def get_generated(self, material_id: str) -> dict[str, Any] | None:
        try:
            document = self.database[GENERATED_COLLECTION].find_one({"_id": material_id})
        except PyMongoError as exc:
            LOGGER.exception("No se pudo leer el contenido generado")
            raise _unavailable() from exc
        if document is None:
            return None
        return document

    def get_cached(self, content_hash: str, language: str) -> dict[str, Any] | None:
        try:
            document = self.database[CACHE_COLLECTION].find_one(
                {"_id": f"{content_hash}:{language}"}
            )
        except PyMongoError as exc:
            LOGGER.exception("No se pudo leer la caché de contenido")
            raise _unavailable() from exc
        if document is None:
            return None
        return document.get("payload")

    def save_cache(self, content_hash: str, language: str, payload: dict[str, Any]) -> None:
        try:
            self.database[CACHE_COLLECTION].replace_one(
                {"_id": f"{content_hash}:{language}"},
                {
                    "contentHash": content_hash,
                    "language": language,
                    "payload": payload,
                    "createdAt": datetime.now(UTC),
                },
                upsert=True,
            )
        except PyMongoError as exc:
            LOGGER.exception("No se pudo guardar la caché de contenido")
            raise _unavailable() from exc

    def delete_material(self, material_id: str) -> None:
        try:
            self.database[TEXT_COLLECTION].delete_one({"_id": material_id})
            self.database[GENERATED_COLLECTION].delete_one({"_id": material_id})
            self.database[INDEX_COLLECTION].delete_many({"materialId": material_id})
        except PyMongoError as exc:
            LOGGER.exception("No se pudo borrar el contenido del material")
            raise _unavailable() from exc

    def save_index(
        self,
        material_id: str,
        user_id: str,
        *,
        lessons: list[dict[str, Any]],
        flashcards: list[dict[str, Any]],
        quizzes: list[dict[str, Any]],
    ) -> None:
        entries = []
        for kind, items in (
            ("lesson", lessons),
            ("flashcard", flashcards),
            ("quiz", quizzes),
        ):
            for item in items:
                entries.append(
                    {
                        "_id": str(item["id"]),
                        "materialId": material_id,
                        "userId": user_id,
                        "kind": kind,
                    }
                )
        try:
            collection = self.database[INDEX_COLLECTION]
            collection.delete_many({"materialId": material_id})
            if entries:
                collection.insert_many(entries, ordered=False)
        except PyMongoError as exc:
            LOGGER.exception("No se pudo indexar el contenido generado")
            raise _unavailable() from exc

    def find_resource(self, resource_id: str) -> dict[str, Any] | None:
        try:
            return self.database[INDEX_COLLECTION].find_one({"_id": resource_id})
        except PyMongoError as exc:
            LOGGER.exception("No se pudo buscar el recurso de aprendizaje")
            raise _unavailable() from exc
