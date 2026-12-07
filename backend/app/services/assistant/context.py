"""The snapshot of the live system that goes into the system prompt.

A pure function (no DB, HTTP or clock; ``now`` is a parameter), like the
prescriptive engine. Numbers are copied from the inputs; the only additions are
the conversions the LLM must not do itself: Kelvin to °C and probability to percent.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from app.schemas.analytics import FleetKpis
from app.schemas.machines import MachineDetail, MachineSummary
from app.schemas.ml_models import ModelsReport
from app.schemas.recommendations import RecommendationOut
from app.schemas.work_orders import WorkOrderOut, WorkOrderStatus

MAX_RECOMMENDATIONS = 30
MAX_OPEN_WORK_ORDERS = 20
MAX_RECENT_CLOSED_WORK_ORDERS = 5

_PRIORITY_ORDER = {"P1": 1, "P2": 2, "P3": 3, "P4": 4}
_OPEN_WORK_ORDERS = {
    WorkOrderStatus.new,
    WorkOrderStatus.planned,
    WorkOrderStatus.in_progress,
}


def kelvin_to_celsius(k: float) -> float:
    return round(k - 273.15, 1)


def percent(p: float) -> float:
    return round(p * 100, 1)


def _iso(ts: datetime | None) -> str | None:
    return ts.isoformat(timespec="seconds") if ts else None


def _fleet(fleet: FleetKpis) -> dict[str, Any]:
    return fleet.model_dump(mode="json")


def _machine(
    m: MachineSummary, deadlines: dict[int, datetime] | None = None
) -> dict[str, Any]:
    """Compact on purpose: the free Groq tier allows only 8,000 tokens a minute.

    Left out: the name, the simulator scenario (a demo control the assistant must
    not know about), Kelvin temperatures and raw probabilities.
    """
    out: dict[str, Any] = {
        "id": m.id,
        "code": m.code,
        "customer": m.customer_name,
        "criticality": m.criticality.value,
        "quality_variant": m.quality_variant.value,
        "status": m.status.value,
    }
    if isinstance(m, MachineDetail):
        out["model"] = m.model
        out["hourly_downtime_cost_eur"] = m.hourly_downtime_cost_eur
        out["installed_at"] = m.installed_at.isoformat() if m.installed_at else None
    r = m.latest_reading
    out["latest_reading"] = (
        None
        if r is None
        else {
            "ts": _iso(r.ts),
            "air_temp_c": kelvin_to_celsius(r.air_temp_k),
            "process_temp_c": kelvin_to_celsius(r.process_temp_k),
            "delta_t_k": round(r.process_temp_k - r.air_temp_k, 1),
            "rotational_speed_rpm": r.rotational_speed_rpm,
            "torque_nm": r.torque_nm,
            "tool_wear_min": r.tool_wear_min,
        }
    )
    p = m.latest_prediction
    out["latest_prediction"] = (
        None
        if p is None
        else {
            "failure_probability_percent": percent(p.failure_probability),
            "is_failure_predicted": p.is_failure_predicted,
        }
    )
    b = m.primary_recommendation
    out["primary_recommendation"] = (
        None
        if b is None
        else {
            "action_name": b.action_name,
            "priority": b.priority.value,
            "deadline_at": _iso((deadlines or {}).get(b.id)),
        }
    )
    return out


def _recommendation(r: RecommendationOut) -> dict[str, Any]:
    f = r.factors
    out: dict[str, Any] = {
        "id": r.id,
        "machine_code": r.machine_code,
        "action_name": r.action_name,
        "is_primary": r.is_primary,
        "priority": r.priority.value,
        "status": r.status.value,
        "risk_eur": r.risk_eur,
        "action_cost_eur": r.action_cost_eur,
        "net_benefit_eur": r.net_benefit_eur,
        "deadline_at": _iso(r.deadline_at),
        "rationale": r.rationale,
        "failure_probability_percent": percent(f.p_failure),
        "most_likely_mode": f.most_likely_mode.value if f.most_likely_mode else None,
        "downtime_hours": f.downtime_hours,
    }
    if r.decision_note:
        out["decision_note"] = r.decision_note
    return out


def _work_order(w: WorkOrderOut) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": w.id,
        "machine_code": w.machine_code,
        "technician": w.technician_name,
        "action_name": w.action_name,
        "kind": w.kind.value,
        "priority": w.priority.value,
        "status": w.status.value,
        "planned_for": _iso(w.planned_for),
        "completed_at": _iso(w.completed_at),
        "actual_cost_eur": w.actual_cost_eur,
    }
    if w.notes:
        out["notes"] = w.notes
    return out


def _model(report: ModelsReport) -> dict[str, Any]:
    """Headline numbers only: no curves, confusion data or candidate details."""
    t = report.threshold.test
    out: dict[str, Any] = {
        "winner": report.winner.name,
        "threshold": report.threshold.value,
        "test_f1": t.f1,
        "test_pr_auc": t.pr_auc,
        "test_recall": t.recall,
        "test_precision": t.precision,
        "test_accuracy": t.accuracy,
        "dummy_baseline_accuracy": report.dummy.test.accuracy,
        "dummy_baseline_f1": report.dummy.test.f1,
        "test_rows": report.dataset.test_rows,
        "recall_per_mode": report.threshold.test.recall_per_mode,
    }
    if report.active_model:
        a = report.active_model
        out["active_version"] = a.version
        out["active_algorithm"] = a.algorithm
        out["active_threshold"] = a.threshold
        out["trained_at"] = _iso(a.trained_at)
    return out


def build_context(
    *,
    fleet: FleetKpis,
    machines: Sequence[MachineSummary],
    recommendations: Sequence[RecommendationOut],
    work_orders: Sequence[WorkOrderOut],
    model_report: ModelsReport | None,
    focus_machine: MachineDetail | None,
    now: datetime,
) -> tuple[dict[str, Any], list[str]]:
    """Return (snapshot, sources); the sources are what the answer may rely on."""
    recos = sorted(
        recommendations,
        key=lambda r: (
            _PRIORITY_ORDER[r.priority.value],
            not r.is_primary,
            -r.net_benefit_eur,
            r.id,
        ),
    )
    shown_recos = recos[:MAX_RECOMMENDATIONS]

    by_recent = sorted(work_orders, key=lambda w: (w.created_at, w.id), reverse=True)
    open_wos = [w for w in by_recent if w.status in _OPEN_WORK_ORDERS]
    closed_wos = [w for w in by_recent if w.status not in _OPEN_WORK_ORDERS]
    shown_wos = (
        open_wos[:MAX_OPEN_WORK_ORDERS] + closed_wos[:MAX_RECENT_CLOSED_WORK_ORDERS]
    )

    # the brief of a machine has no deadline; take it from the full recommendation
    deadlines = {r.id: r.deadline_at for r in recommendations}
    snapshot: dict[str, Any] = {
        "snapshot_at": now.isoformat(),
        "units": "temperatures in °C (delta_t_k in K), money in €, probabilities in %",
        "fleet": _fleet(fleet),
        "machines": [_machine(m, deadlines) for m in machines],
        "recommendations": {
            "shown": len(shown_recos),
            "total": len(recos),
            "items": [_recommendation(r) for r in shown_recos],
        },
        "work_orders": {
            "shown": len(shown_wos),
            "open_total": len(open_wos),
            "items": [_work_order(w) for w in shown_wos],
        },
    }
    sources = ["fleet KPIs"]
    if focus_machine is not None:
        snapshot["focus_machine"] = _machine(focus_machine, deadlines)
        sources.append(f"machine {focus_machine.code}")
    else:
        sources.append("machines overview")
    sources.extend(f"recommendation {r.id}" for r in shown_recos)
    if shown_wos:
        sources.append("work orders")
    if model_report is not None:
        snapshot["model"] = _model(model_report)
        version = snapshot["model"].get("active_version") or model_report.winner.name
        sources.append(f"model {version}")
    return snapshot, sources
