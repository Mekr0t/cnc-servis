"""All /api/v1 routers (contract: SPEC §3) and who may call them."""

from fastapi import APIRouter

from app.api.v1 import (
    assistant,
    auth,
    catalog,
    customers,
    health,
    insights,
    machines,
    predict,
    recommendations,
    work_orders,
)
from app.api.v1.security import AUTH_ERRORS, USER

api_router = APIRouter()
api_router.include_router(health.router)  # public: health probes
api_router.include_router(auth.router)  # roles per route
api_router.include_router(machines.router, responses=AUTH_ERRORS)  # roles per route
for module in (
    predict,
    recommendations,
    work_orders,
    catalog,
    customers,
    insights,
    assistant,
):
    api_router.include_router(module.router, dependencies=USER, responses=AUTH_ERRORS)
