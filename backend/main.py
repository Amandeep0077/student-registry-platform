"""FastAPI application factory with lifespan initialization, middleware, and OpenAPI docs."""

from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.config import Settings, get_settings
from backend.database import init_database
from backend.routers import analytics, health, students

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure a FastAPI application instance."""
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI):
        app_instance.state.settings = cfg
        app_instance.state.started_at = time.monotonic()
        init_database(cfg.database_path, cfg.seed_file_path)
        logger.info("%s v%s ready (%s).", cfg.app_name, cfg.app_version, cfg.database_path)
        yield

    application = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description=(
            "Production-structured REST API for student enrollment, grading, "
            "cohort analytics, and bulk CSV workflows. Powered by FastAPI, "
            "Pydantic v2, and SQLite."
        ),
        lifespan=lifespan,
        openapi_tags=[
            {"name": "Health", "description": "Service and database readiness probes."},
            {"name": "Students", "description": "CRUD, filtering, pagination, and CSV operations."},
            {"name": "Analytics", "description": "Cohort KPIs, grade bands, and course metrics."},
        ],
    )

    # Set defaults immediately so direct inspection/testing works cleanly.
    application.state.settings = cfg
    application.state.started_at = time.monotonic()

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "X-Process-Time-Ms"],
    )

    @application.middleware("http")
    async def attach_request_metadata(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID", uuid.uuid4().hex[:12])
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-Ms"] = str(elapsed_ms)
        return response

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error. Please check server logs."},
        )

    @application.get("/", tags=["Health"], summary="API welcome metadata")
    def root() -> dict[str, str]:
        return {
            "service": cfg.app_name,
            "version": cfg.app_version,
            "docs": "/docs",
            "health": f"{cfg.api_v1_prefix}/health",
        }

    prefix = cfg.api_v1_prefix.rstrip("/")
    application.include_router(health.router, prefix=prefix)
    application.include_router(students.router, prefix=prefix)
    application.include_router(analytics.router, prefix=prefix)

    return application


app = create_app()
