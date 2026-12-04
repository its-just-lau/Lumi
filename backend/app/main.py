"""Punto de entrada del API de Lumi."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.core.config import get_settings
from app.core.errors import UnhandledErrorMiddleware, register_error_handlers
from app.core.logging import configure_logging
from app.core.request_id import REQUEST_ID_HEADER, RequestIdMiddleware
from app.modules.academics.controllers import router as academics_router
from app.modules.auth.controllers import router as auth_router
from app.modules.gamification.controllers import router as gamification_router
from app.modules.learning.controllers import router as learning_router
from app.modules.materials.controllers import router as materials_router
from app.modules.notifications.controllers import router as notifications_router
from app.modules.store.controllers import router as store_router
from app.modules.study.controllers import router as study_router
from app.modules.sync.controllers import router as sync_router
from app.modules.system.controllers import router as system_router
from app.modules.tasks.controllers import router as tasks_router
from app.modules.users.controllers import router as users_router
from app.workers.consumer import start_consumer, stop_consumer

API_PREFIX = "/api/v1"
API_TITLE = "Lumi API"
API_DESCRIPTION = (
    "API REST de Lumi. Implementa el contrato `api/openapi.yaml` (v1.4.0) bajo el "
    "prefijo `/api/v1`. Esta especificación se genera desde el código: úsala junto "
    "con `backend/scripts/diff_openapi.py` para detectar desviaciones."
)

logger = logging.getLogger("lumi")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Tareas de arranque y apagado del servicio."""
    settings = get_settings()
    if settings.app_env == "production" and len(settings.jwt_secret) < 32:
        raise RuntimeError(
            "JWT_SECRET no está configurada o es demasiado corta. Defínela en el "
            "panel de Render (mínimo 32 caracteres) antes de desplegar: sin ella no "
            "se pueden firmar los tokens de acceso."
        )
    logger.info("API iniciada (entorno=%s, versión=%s)", settings.app_env, __version__)
    consumer = start_consumer()
    if consumer is not None:
        logger.info("Worker de materiales activo")
    yield
    stop_consumer()
    from app.integrations.dependencies import reset_integrations

    reset_integrations()
    logger.info("API detenida")


def create_app() -> FastAPI:
    """Construye la aplicación con middlewares, manejadores de error y routers."""
    configure_logging()
    settings = get_settings()

    app = FastAPI(
        title=API_TITLE,
        version=__version__,
        description=API_DESCRIPTION,
        docs_url="/docs",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # El orden importa: CORS queda fuera para que los errores también lleven sus
    # encabezados, y el manejo de errores va dentro del de X-Request-Id.
    app.add_middleware(UnhandledErrorMiddleware)
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[REQUEST_ID_HEADER, "ETag"],
    )

    register_error_handlers(app)
    app.include_router(system_router, prefix=API_PREFIX)
    app.include_router(auth_router, prefix=API_PREFIX)
    app.include_router(users_router, prefix=API_PREFIX)
    app.include_router(sync_router, prefix=API_PREFIX)
    app.include_router(academics_router, prefix=API_PREFIX)
    app.include_router(tasks_router, prefix=API_PREFIX)
    app.include_router(study_router, prefix=API_PREFIX)
    app.include_router(materials_router, prefix=API_PREFIX)
    app.include_router(learning_router, prefix=API_PREFIX)
    app.include_router(gamification_router, prefix=API_PREFIX)
    app.include_router(store_router, prefix=API_PREFIX)
    app.include_router(notifications_router, prefix=API_PREFIX)
    return app


app = create_app()
