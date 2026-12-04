"""Interfaces de los almacenes que usa el dominio de materiales."""

from __future__ import annotations

from typing import Any, Protocol


class BlobStore(Protocol):
    """Archivos binarios originales."""

    def put(
        self,
        data: bytes,
        *,
        filename: str,
        content_type: str,
        metadata: dict[str, str] | None = None,
    ) -> str: ...

    def get(self, file_id: str) -> bytes: ...

    def delete(self, file_id: str) -> None: ...


class ContentStore(Protocol):
    """Texto de origen y contenido generado."""

    def save_text(self, material_id: str, user_id: str, content: str) -> None: ...

    def get_text(self, material_id: str) -> str | None: ...

    def save_generated(
        self,
        material_id: str,
        user_id: str,
        *,
        content_hash: str,
        language: str,
        payload: dict[str, Any],
    ) -> None: ...

    def get_generated(self, material_id: str) -> dict[str, Any] | None: ...

    def get_cached(self, content_hash: str, language: str) -> dict[str, Any] | None: ...

    def save_cache(self, content_hash: str, language: str, payload: dict[str, Any]) -> None: ...

    def save_index(
        self,
        material_id: str,
        user_id: str,
        *,
        lessons: list[dict[str, Any]],
        flashcards: list[dict[str, Any]],
        quizzes: list[dict[str, Any]],
    ) -> None: ...

    def find_resource(self, resource_id: str) -> dict[str, Any] | None: ...

    def delete_material(self, material_id: str) -> None: ...
