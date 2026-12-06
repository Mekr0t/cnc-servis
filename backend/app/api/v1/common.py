"""Shared router pieces: query parameters, documented error responses, stubs."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, NoReturn

from fastapi import Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.schemas.common import ErrorResponse

MAX_LIMIT = 1000

Db = Annotated[Session, Depends(get_db)]

Limit = Annotated[int, Query(ge=1, le=MAX_LIMIT, description="page size")]
Offset = Annotated[int, Query(ge=0)]
Since = Annotated[
    datetime | None,
    Query(description="only items with ts > since (exclusive), ISO 8601"),
]
SeriesLimit = Annotated[
    int,
    Query(
        ge=1,
        le=MAX_LIMIT,
        description="the latest `limit` items, returned sorted by ts ascending",
    ),
]

NOT_FOUND: dict[int | str, dict[str, Any]] = {
    status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Not found"}
}
CONFLICT: dict[int | str, dict[str, Any]] = {
    status.HTTP_409_CONFLICT: {
        "model": ErrorResponse,
        "description": "Not allowed in the current status",
    }
}
NO_MODEL: dict[int | str, dict[str, Any]] = {
    status.HTTP_503_SERVICE_UNAVAILABLE: {
        "model": ErrorResponse,
        "description": "No active model is loaded",
    }
}
NOT_IMPLEMENTED: dict[int | str, dict[str, Any]] = {
    status.HTTP_501_NOT_IMPLEMENTED: {
        "model": ErrorResponse,
        "description": "Contract only, implemented in a later task",
    }
}


def not_implemented(task: str) -> NoReturn:
    """Stub body of a contract-only endpoint (ARCH-05)."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail=f"Not implemented yet ({task})",
    )
