"""Capacity Compass API.

A read-only service over a precomputed SQLite read model. There is no write
path, no user data and no authentication surface: the extract is pseudonymized
(providers and children are integer IDs, with no names or addresses) and every
endpoint is a lookup.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .db import (
    PUBLIC_UNAVAILABLE_MESSAGE,
    DatabaseUnavailableError,
    connect,
)
from .routers import counties, overview, providers, recruitment
from .settings import get_settings

LOGGER = logging.getLogger("compass")

# Populated by `npm run build`; absent during backend-only development.
FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"

DESCRIPTION = """
Foster home recruitment and retention for Illinois DCFS.

All figures are as of **1 July 2026**, the last day covered by the extract.
Counts describe licensed foster homes and the children placed in them; kinship
and congregate placements are reported separately where relevant and are never
attributed to a licensed home.
"""


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Fail fast and loudly if the read model is missing.

    Better to log a clear instruction at boot than to serve 503s from every
    route and leave someone guessing.
    """
    settings = get_settings()
    try:
        connect(settings.database_path).close()
        LOGGER.info("read model ready at %s", settings.database_path)
    except DatabaseUnavailableError as error:
        LOGGER.critical("%s", error)
        raise RuntimeError(PUBLIC_UNAVAILABLE_MESSAGE) from error
    yield


app = FastAPI(
    title="Capacity Compass API",
    description=DESCRIPTION,
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    openapi_url="/openapi.json",
)

settings = get_settings()

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Set browser protections on API, documentation, and SPA responses."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), geolocation=(), microphone=()",
    )
    response.headers.setdefault(
        "Content-Security-Policy",
        "base-uri 'self'; frame-ancestors 'none'; object-src 'none'",
    )
    return response


@app.exception_handler(Exception)
async def unhandled_exception(request: Request, exception: Exception) -> JSONResponse:
    """Log the detail, return a generic message.

    Stack traces and SQL fragments should never reach a browser, even on an
    internal tool.
    """
    LOGGER.exception("unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Something went wrong handling that request."},
    )


@app.get("/health", tags=["ops"], summary="Readiness and read-model check")
def health() -> JSONResponse:
    try:
        connection = connect(get_settings().database_path)
    except DatabaseUnavailableError as error:
        LOGGER.error("readiness check failed: %s", error)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "degraded", "detail": PUBLIC_UNAVAILABLE_MESSAGE},
        )
    try:
        homes = connection.execute("SELECT COUNT(*) FROM provider").fetchone()[0]
    finally:
        connection.close()
    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={"status": "ok", "providers": homes},
    )


app.include_router(overview.router, prefix="/api")
app.include_router(counties.router, prefix="/api")
app.include_router(providers.router, prefix="/api")
app.include_router(recruitment.router, prefix="/api")


def _mount_frontend() -> None:
    """Serve the built single-page app from this service, when it is present.

    Registered last so it can never shadow ``/api`` or ``/health``. Deploying
    one service instead of two gives reviewers a single URL and removes CORS
    from the picture entirely; in development the frontend runs on its own
    port and this mount simply does not exist.
    """
    dist = FRONTEND_DIST
    if not (dist / "index.html").exists():
        LOGGER.info("no frontend build at %s - serving the API only", dist)
        return

    index = dist / "index.html"

    # Hashed asset filenames are immutable, so they can be cached hard.
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        """Return the requested file, falling back to index.html.

        Client-side routes such as /renewals have no file on disk; the router
        resolves them once index.html loads. Paths are resolved and checked
        against the build directory so a crafted request cannot escape it.
        """
        candidate = (dist / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(dist.resolve()):
            return FileResponse(candidate)
        return FileResponse(index)

    LOGGER.info("serving the frontend from %s", dist)


_mount_frontend()
