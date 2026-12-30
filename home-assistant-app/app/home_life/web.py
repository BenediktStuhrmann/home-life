from __future__ import annotations

import logging
import sqlite3
from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from home_life.database import Database
from home_life.settings import Settings
from home_life.tasks.api import create_task_router
from home_life.tasks.repository import TaskRepository

STATIC_DIR = Path(__file__).parent / "static"
LOOPBACK = frozenset({"127.0.0.1", "::1"})

logger = logging.getLogger(__name__)


def create_app(settings: Settings) -> FastAPI:
    database = Database(settings.database_path)
    database.migrate()

    # The interactive docs pages load assets from a CDN, so they stay disabled.
    app = FastAPI(title="Home Life", docs_url=None, redoc_url=None)
    if settings.allowed_clients:
        _restrict_clients(app, settings.allowed_clients | LOOPBACK)

    @app.get("/health")
    def health() -> dict[str, str]:
        try:
            database.check()
        except sqlite3.Error as error:
            logger.exception("Health check failed")
            raise HTTPException(503, "Database unavailable") from error
        return {"status": "ok"}

    app.include_router(create_task_router(TaskRepository(database)))
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
    return app


def _restrict_clients(app: FastAPI, allowed: frozenset[str]) -> None:
    @app.middleware("http")
    async def reject_other_clients(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.client is None or request.client.host not in allowed:
            return JSONResponse({"detail": "Client not allowed"}, status_code=403)
        return await call_next(request)
