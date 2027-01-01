from __future__ import annotations

import asyncio
import html
import logging
import sqlite3
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from home_life.database import Database
from home_life.goals.api import create_goal_router
from home_life.goals.repository import GoalRepository
from home_life.mqtt.bridge import MqttBridge
from home_life.settings import Settings
from home_life.tasks.api import create_task_router, handle_task_errors
from home_life.tasks.repository import TaskRepository

STATIC_DIR = Path(__file__).parent / "static"
INDEX_HTML = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
LOOPBACK = frozenset({"127.0.0.1", "::1"})

logger = logging.getLogger(__name__)


class RevalidatedStaticFiles(StaticFiles):
    """Make browsers check for updates, so an upgrade never mixes old and new UI files."""

    def file_response(self, *args: Any, **kwargs: Any) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


def create_app(settings: Settings) -> FastAPI:
    database = Database(settings.database_path)
    database.migrate()
    tasks = TaskRepository(database)
    goals = GoalRepository(database)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        bridge = _start_mqtt(settings, database, tasks, goals)
        yield
        if bridge:
            await asyncio.to_thread(bridge.stop)

    # The interactive docs pages load assets from a CDN, so they stay disabled.
    app = FastAPI(title="Home Life", docs_url=None, redoc_url=None, lifespan=lifespan)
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

    handle_task_errors(app)
    app.include_router(create_task_router(tasks))
    app.include_router(create_goal_router(goals, tasks))
    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def index(request: Request) -> HTMLResponse:
        ingress_path = request.headers.get("X-Ingress-Path", "").strip().rstrip("/")
        if ingress_path and not ingress_path.startswith("/"):
            ingress_path = ""
        base_path = html.escape(ingress_path or ".", quote=True)
        return HTMLResponse(INDEX_HTML.replace("__HOME_LIFE_BASE_PATH__", base_path))

    app.mount("/", RevalidatedStaticFiles(directory=STATIC_DIR, html=True), name="static")
    return app


def _start_mqtt(
    settings: Settings, database: Database, tasks: TaskRepository, goals: GoalRepository
) -> MqttBridge | None:
    if settings.mqtt is None:
        return None
    try:
        bridge = MqttBridge(settings.mqtt, tasks, goals)
        bridge.start()
    except Exception:
        logger.exception("MQTT could not be started; continuing without it")
        return None
    database.on_change = bridge.refresh
    return bridge


def _restrict_clients(app: FastAPI, allowed: frozenset[str]) -> None:
    @app.middleware("http")
    async def reject_other_clients(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.client is None or request.client.host not in allowed:
            return JSONResponse({"detail": "Client not allowed"}, status_code=403)
        return await call_next(request)
