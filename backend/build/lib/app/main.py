from __future__ import annotations

import re
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import uvicorn
from fastapi import FastAPI, Request

from app import __version__
from app.admin.routes import router as admin_router
from app.api.errors import install_exception_handlers
from app.api.identification import router as identification_router
from app.api.routes import router as api_router
from app.db import Database
from app.genes.uniprot import UniProtClient
from app.settings import Settings, get_settings

REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{8,80}$")


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        database = Database(
            resolved_settings.database_url,
            busy_timeout_ms=resolved_settings.sqlite_busy_timeout_ms,
        )
        application.state.database = database
        client = httpx.AsyncClient(
            base_url="https://rest.uniprot.org/uniprotkb/", timeout=12,
            limits=httpx.Limits(max_connections=4, max_keepalive_connections=4),
            headers={"Accept": "application/json"}, follow_redirects=False,
        )
        application.state.uniprot = UniProtClient(client)
        try:
            yield
        finally:
            await client.aclose()
            await database.close()

    app = FastAPI(
        title=resolved_settings.app_name,
        version=__version__,
        debug=resolved_settings.debug,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/contract.json",
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    install_exception_handlers(app)

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
        incoming = request.headers.get("X-Request-ID", "")
        request_id = incoming if REQUEST_ID_PATTERN.fullmatch(incoming) else f"req_{secrets.token_urlsafe(12)}"
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    app.include_router(api_router)
    app.include_router(identification_router)
    app.include_router(admin_router)
    return app


app = create_app()


def run() -> None:
    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.environment == "development",
    )
