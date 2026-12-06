from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.common import NOT_IMPLEMENTED, not_implemented
from app.schemas.catalog import ActionOut, TechnicianOut

router = APIRouter(tags=["catalog"])


@router.get("/actions", response_model=list[ActionOut], responses=NOT_IMPLEMENTED)
def list_actions() -> list[ActionOut]:
    """The action catalog (SPEC §5.2)."""
    not_implemented("ARCH-03")


@router.get(
    "/technicians", response_model=list[TechnicianOut], responses=NOT_IMPLEMENTED
)
def list_technicians() -> list[TechnicianOut]:
    not_implemented("ARCH-03")
