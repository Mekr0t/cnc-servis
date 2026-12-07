"""All /api/v1 routers (contract: SPEC §3)."""

from fastapi import APIRouter

from app.api.v1 import (
    catalog,
    health,
    insights,
    machines,
    predict,
    recommendations,
    work_orders,
)

api_router = APIRouter()
for module in (
    health,
    machines,
    predict,
    recommendations,
    work_orders,
    catalog,
    insights,
):
    api_router.include_router(module.router)
