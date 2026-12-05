"""Implementaciones en memoria de los almacenes externos.

Se usan en desarrollo y en las pruebas para no depender de MongoDB. No están
pensadas para producción: los datos se pierden al reiniciar el proceso.
"""

from __future__ import annotations

import uuid
from typing import Any


class InMemoryBlobStore:
    """Guarda archivos en un diccionario, imitando GridFS."""

    def __init__(self) -> None:
        self.files: dict[str, dict[str, Any]] = {}

    def put(
        self,
        data: bytes,
        *,
        filename: str,
        content_type: str,
        metadata: dict[str, str] | None = None,
    ) -> str:
        file_id = uuid.uuid4().hex
        self.files[file_id] = {
            "data": data,
            "filename": filename,
            "content_type": content_type,
            "metadata": metadata or {},
        }
        return file_id

    def get(self, file_id: str) -> bytes:
        stored = self.files.get(file_id)
        if stored is None:
            raise KeyError(file_id)
        return stored["data"]

    def delete(self, file_id: str) -> None:
        self.files.pop(file_id, None)


class InMemoryContentStore:
    """Guarda textos y contenido generado en diccionarios."""

    def __init__(self) -> None:
        self.texts: dict[str, str] = {}
        self.generated: dict[str, dict[str, Any]] = {}
        self.cache: dict[str, dict[str, Any]] = {}
        self.index: dict[str, dict[str, Any]] = {}

    def save_text(self, material_id: str, user_id: str, content: str) -> None:
        self.texts[material_id] = content

    def get_text(self, material_id: str) -> str | None:
        return self.texts.get(material_id)

    def save_generated(
        self,
        material_id: str,
        user_id: str,
        *,
        content_hash: str,
        language: str,
        payload: dict[str, Any],
    ) -> None:
        self.generated[material_id] = {
            "materialId": material_id,
            "userId": user_id,
            "contentHash": content_hash,
            "language": language,
            "payload": payload,
        }

    def get_generated(self, material_id: str) -> dict[str, Any] | None:
        return self.generated.get(material_id)

    def get_cached(self, content_hash: str, language: str) -> dict[str, Any] | None:
        return self.cache.get(f"{content_hash}:{language}")

    def save_cache(
        self,
        content_hash: str,
        language: str,
        payload: dict[str, Any],
    ) -> None:
        self.cache[f"{content_hash}:{language}"] = payload

    def delete_material(self, material_id: str) -> None:
        self.texts.pop(material_id, None)
        self.generated.pop(material_id, None)
        for resource_id in [
            key for key, value in self.index.items() if value.get("materialId") == material_id
        ]:
            self.index.pop(resource_id, None)

    def save_index(
        self,
        material_id: str,
        user_id: str,
        *,
        lessons: list[dict[str, Any]],
        flashcards: list[dict[str, Any]],
        quizzes: list[dict[str, Any]],
    ) -> None:
        for kind, items in (
            ("lesson", lessons),
            ("flashcard", flashcards),
            ("quiz", quizzes),
        ):
            for item in items:
                self.index[str(item["id"])] = {
                    "materialId": material_id,
                    "userId": user_id,
                    "kind": kind,
                }

    def find_resource(self, resource_id: str) -> dict[str, Any] | None:
        return self.index.get(resource_id)
