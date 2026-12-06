from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.api.v1.common import Db
from app.schemas.catalog import ActionOut, TechnicianOut
from app.services import catalog_service

router = APIRouter(tags=["catalog"])


@router.get("/actions", response_model=list[ActionOut])
def list_actions(db: Db) -> Any:
    """The action catalog (SPEC §5.2), including inactive actions."""
    return catalog_service.list_actions(db)


@router.get("/technicians", response_model=list[TechnicianOut])
def list_technicians(db: Db) -> Any:
    """All technicians, including inactive ones (`active`)."""
    return catalog_service.list_technicians(db)
