"""Wires the assistant together: snapshot of the system -> prompt -> one Groq call."""

from __future__ import annotations

from datetime import datetime

import httpx
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.schemas.assistant import ChatRequest, ChatResponse
from app.schemas.machines import MachineDetail
from app.schemas.recommendations import RecommendationOut, RecommendationStatus
from app.services import insights_service, machine_service, work_order_service
from app.services.assistant import groq_client
from app.services.assistant.context import (
    MAX_OPEN_WORK_ORDERS,
    MAX_RECENT_CLOSED_WORK_ORDERS,
    MAX_RECOMMENDATIONS,
    build_context,
)
from app.services.assistant.language import detect_language
from app.services.assistant.prompt import build_system_prompt
from app.services.errors import UnavailableError

MAX_MACHINES = 50
OPEN_RECOMMENDATIONS = (RecommendationStatus.proposed, RecommendationStatus.accepted)


def _open_recommendations(
    db: Session, machine_id: int | None
) -> list[RecommendationOut]:
    """Open recommendations of the fleet, plus all of the focused machine."""
    found: dict[int, RecommendationOut] = {}
    scopes = [None] if machine_id is None else [machine_id, None]
    for scope in scopes:
        for status in OPEN_RECOMMENDATIONS:
            for r in work_order_service.list_recommendations(
                db, status.value, None, scope, MAX_RECOMMENDATIONS, 0
            ):
                found.setdefault(r.id, r)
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
    language = detect_language(request.messages[-1].content)

    focus: MachineDetail | None = None
    if request.machine_id is not None:
        focus = machine_service.detail(db, request.machine_id)  # 404 if unknown
    try:
        model_report = insights_service.models_report(db, settings.reports_dir)
    except UnavailableError:
        model_report = None
    work_orders = work_order_service.list_work_orders(
        db,
        None,
        None,
        MAX_OPEN_WORK_ORDERS + MAX_RECENT_CLOSED_WORK_ORDERS + 25,
        0,
    )
    if focus is not None:
        seen = {w.id for w in work_orders}
        work_orders += [
            w
            for w in work_order_service.list_work_orders(
                db, focus.id, None, MAX_OPEN_WORK_ORDERS, 0
            )
            if w.id not in seen
        ]
    snapshot, sources = build_context(
        fleet=insights_service.fleet_kpis(db),
        machines=machine_service.list_summaries(db, MAX_MACHINES, 0),
        recommendations=_open_recommendations(db, request.machine_id),
        work_orders=work_orders,
        model_report=model_report,
        focus_machine=focus,
        now=now,
    )
    messages = [
        {"role": "system", "content": build_system_prompt(snapshot, language)},
        *({"role": m.role, "content": m.content} for m in request.messages),
    ]
    answer, model = groq_client.complete(settings, messages, http_client)
    return ChatResponse(
        answer=answer,
        language=language,
        sources=sources,
        model=model,
        context_at=now,
    )
