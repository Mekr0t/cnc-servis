"""Wires the assistant together: snapshot of the system -> prompt -> one Groq call."""

from __future__ import annotations

from datetime import datetime

import httpx
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.schemas.assistant import ChatRequest, ChatResponse
from app.schemas.machines import MachineDetail
from app.schemas.recommendations import RecommendationOut, RecommendationStatus
from app.schemas.work_orders import WorkOrderOut, WorkOrderStatus
from app.services import insights_service, machine_service, work_order_service
from app.services.assistant import groq_client
from app.services.assistant.context import (
    MAX_RECENT_CLOSED_WORK_ORDERS,
    build_context,
)
from app.services.assistant.normalize import normalize_answer
from app.services.assistant.prompt import build_system_prompt
from app.services.errors import UnavailableError

MAX_MACHINES = 50
READ_LIMIT = 1000
OPEN_WORK_ORDERS = (
    WorkOrderStatus.new,
    WorkOrderStatus.planned,
    WorkOrderStatus.in_progress,
)
CLOSED_WORK_ORDERS = (WorkOrderStatus.done, WorkOrderStatus.cancelled)
OPEN_RECOMMENDATIONS = (RecommendationStatus.proposed, RecommendationStatus.accepted)


def _open_recommendations(
    db: Session, machine_id: int | None
) -> list[RecommendationOut]:
    """All open recommendations of the fleet, plus all of the focused machine;
    build_context sorts them by priority and caps them."""
    found: dict[int, RecommendationOut] = {}
    scopes = [None] if machine_id is None else [machine_id, None]
    for scope in scopes:
        for status in OPEN_RECOMMENDATIONS:
            for r in work_order_service.list_recommendations(
                db, status.value, None, scope, READ_LIMIT, 0
            ):
                found.setdefault(r.id, r)
    return list(found.values())


def _work_orders(db: Session, machine_id: int | None) -> list[WorkOrderOut]:
    """All open work orders (counted before capping), the newest closed ones, and
    the open and recent ones of the focused machine."""
    found: dict[int, WorkOrderOut] = {}
    scopes: list[tuple[int | None, str | None, int]] = [
        (None, s.value, READ_LIMIT) for s in OPEN_WORK_ORDERS
    ]
    scopes += [
        (None, s.value, MAX_RECENT_CLOSED_WORK_ORDERS) for s in CLOSED_WORK_ORDERS
    ]
    if machine_id is not None:
        scopes += [(machine_id, s.value, READ_LIMIT) for s in OPEN_WORK_ORDERS]
        scopes += [
            (machine_id, s.value, MAX_RECENT_CLOSED_WORK_ORDERS)
            for s in CLOSED_WORK_ORDERS
        ]
    for machine, status, limit in scopes:
        for w in work_order_service.list_work_orders(db, machine, status, limit, 0):
            found.setdefault(w.id, w)
    return list(found.values())


def chat(
    db: Session,
    settings: Settings,
    request: ChatRequest,
    now: datetime,
    http_client: httpx.Client | None = None,
) -> ChatResponse:
    if not settings.groq_api_key:
        raise UnavailableError("Assistant is not configured")

    focus: MachineDetail | None = None
    if request.machine_id is not None:
        focus = machine_service.detail(db, request.machine_id)  # 404 if unknown
    try:
        model_report = insights_service.models_report(db, settings.reports_dir)
    except UnavailableError:
        model_report = None
    work_orders = _work_orders(db, request.machine_id)
    snapshot, sources = build_context(
        fleet=insights_service.fleet_kpis(db),
        machines=machine_service.list_summaries(db, MAX_MACHINES, 0),
        recommendations=_open_recommendations(db, request.machine_id),
        work_orders=work_orders,
        model_report=model_report,
        focus_machine=focus,
        now=now,
    )
    # Everything is read: give the connection back before the slow Groq call
    # (the pool is small; get_db closing the session again is harmless).
    db.close()
    messages = [
        {"role": "system", "content": build_system_prompt(snapshot)},
        *({"role": m.role, "content": m.content} for m in request.messages),
    ]
    answer, model, truncated = groq_client.complete(settings, messages, http_client)
    answer = normalize_answer(answer)
    return ChatResponse(
        answer=answer,
        sources=sources,
        model=model,
        context_at=now,
        truncated=truncated,
    )
