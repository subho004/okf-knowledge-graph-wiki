"""FastAPI application entrypoint.

Creates the app, applies CORS middleware using settings from
`app.core.config`, and mounts the API router (including health routes).
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.db.init import init_db

_FRONTEND_DIR = Path(__file__).resolve().parent / "frontend"


# Configure the structured (JSON) logger for the whole app
configure_logging(logging.DEBUG if settings.debug else logging.INFO)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Create data dirs + SQLite schema (incl. sqlite-vec) before serving."""

    await init_db()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title=settings.app_name, lifespan=lifespan)

    # Configure CORS
    origins = settings.cors_origins or ["*"]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    app.include_router(api_router)

    # Serve the vanilla HTML/JS UI at /app (same origin as the API).
    if _FRONTEND_DIR.is_dir():
        app.mount(
            "/app", StaticFiles(directory=_FRONTEND_DIR, html=True), name="frontend"
        )

    return app


app = create_app()


if __name__ == "__main__":
    logger.info("Starting %s on %s:%s", settings.app_name, settings.host, settings.port)
    uvicorn.run(
        "main:app", host=settings.host, port=settings.port, reload=settings.debug
    )
