"""All /api/v1 routers (contract: SPEC §3)."""

from fastapi import APIRouter

from app.api.v1 import (
    assistant,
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
    assistant,
):
    api_router.include_router(module.router)
