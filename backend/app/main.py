"""FastAPI application: REST API under /api/v1, OpenAPI at /docs (SPEC §3)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.services.errors import InvalidValueError, ServiceError
from app.services.model_service import ModelRuntime

API_PREFIX = "/api/v1"

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Load the model bundle and register it in ml_models (SPEC §1, principle 4).

    Without a model the API still starts: prediction endpoints answer 503. If
    the DB is down, the bundle is registered by the first ingest instead.
    """
    runtime = ModelRuntime.load(get_settings().model_dir)
    app.state.model_runtime = runtime
    if runtime.bundle is not None:
        try:
            with get_sessionmaker()() as db:
                runtime.active(db)
                db.commit()
        except SQLAlchemyError as exc:
            logger.warning("model not registered at startup: %s", exc)
    yield


async def service_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ServiceError)
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


async def invalid_value_handler(request: Request, exc: Exception) -> JSONResponse:
    """Like FastAPI's own validation errors: ``detail`` is a list."""
    assert isinstance(exc, InvalidValueError)
    error = {"type": "value_error", "loc": ["body", exc.field], "msg": str(exc)}
    return JSONResponse(status_code=422, content={"detail": [error]})


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level.upper())
    if not settings.auth_enabled:
        logger.warning("AUTH_ENABLED=false: anyone can use this API without signing in")
    app = FastAPI(title="CNC Servis API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_exception_handler(ServiceError, service_error_handler)
    app.add_exception_handler(InvalidValueError, invalid_value_handler)
    app.include_router(api_router, prefix=API_PREFIX)
    return app


app = create_app()
