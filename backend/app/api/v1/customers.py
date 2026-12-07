"""Customers: the choices of the machine form."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.api.v1.common import Db
from app.schemas.machines import Customer
from app.services import machine_record_service

router = APIRouter(tags=["customers"])


@router.get("/customers", response_model=list[Customer])
def list_customers(db: Db) -> Any:
    """Customer ids and names, for assigning a machine."""
    return machine_record_service.list_customers(db)
