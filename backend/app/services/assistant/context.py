"""The snapshot of the live system that goes into the system prompt.

A pure function (no DB, HTTP or clock; ``now`` is a parameter), like the
prescriptive engine. Numbers are copied from the inputs; the only additions are
the conversions the LLM must not do itself: Kelvin to °C, probability to percent,
the temperature difference and the hours until a deadline.

Compact on purpose: the free Groq tier allows only 8,000 tokens a minute and the
snapshot is sent with every question. Repeated records (machines,
recommendations, work orders) are therefore tables of ``columns`` + ``rows``
instead of lists of objects that repeat every key, and times are UTC minutes.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from app.schemas.analytics import FleetKpis
from app.schemas.machines import MachineDetail, MachineSummary
from app.schemas.ml_models import ModelsReport
from app.schemas.recommendations import RecommendationOut, RecommendationStatus
from app.schemas.work_orders import WorkOrderOut, WorkOrderStatus

MAX_RECOMMENDATIONS = 30
MAX_OPEN_WORK_ORDERS = 20
MAX_RECENT_CLOSED_WORK_ORDERS = 5

UNITS = "*_c °C, delta_t_k K, *_eur €, *_pct %, *_h h, metrics 0-1, UTC"

# Left out of a machine: the name, the simulator scenario (a demo control the
# assistant must not know about), the reading time, Kelvin temperatures, raw
# probabilities and whether a failure is predicted (p_fail_pct >= threshold_pct
# of the model). Its primary recommendation is an open recommendation, so the
# row points to it by id instead of repeating its action, priority and deadline.
# The rows are grouped by customer, so each customer name is given once.
MACHINE_COLUMNS = (
    "code",
    "criticality",
    "variant",
    "status",
    "air_c",
    "process_c",
    "delta_t_k",
    "rpm",
    "torque_nm",
    "wear_min",
    "p_fail_pct",
    "primary_reco_id",
)
# The failure mode, probability and downtime come from the recommendation's
# factors and are kept as columns: rationales do not always state them (an
# alternative or a tool-life recommendation, and no rationale states the
# downtime). Whether it is primary follows from primary_reco_id of the machine.
# Only open recommendations are given, so the status is a flag: accepted,
# otherwise proposed. The deadline is given as hours from the snapshot
# (negative = overdue), shorter than a timestamp.
RECOMMENDATION_COLUMNS = (
    "id",
    "machine",
    "action",
    "priority",
    "mode",
    "p_fail_pct",
    "downtime_h",
    "accepted",
    "risk_eur",
    "action_cost_eur",
    "net_benefit_eur",
    "due_in_h",
    "rationale",
    "note",
)
# The kind of a work order is left out: it follows from the action.
WORK_ORDER_COLUMNS = (
    "id",
    "machine",
    "action",
    "priority",
    "status",
    "technician",
    "planned",
    "completed",
    "cost_eur",
    "notes",
)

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


def _time(ts: datetime | None) -> str | None:
    """UTC to the minute, e.g. ``2026-12-07 17:33``."""
    if ts is None:
        return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    return ts.astimezone(UTC).strftime("%Y-%m-%d %H:%M")


def _compact(value: Any) -> Any:
    """1350.0 -> 1350: the same number in fewer characters."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _table(columns: Sequence[str], rows: list[list[Any]]) -> dict[str, Any]:
    """Columns + rows; a column that is empty in every row is left out."""
    keep = [i for i in range(len(columns)) if any(r[i] is not None for r in rows)]
    if not keep:
        return {"rows": []}
    return {
        "columns": [columns[i] for i in keep],
        "rows": [[_compact(r[i]) for i in keep] for r in rows],
    }


def _fleet(fleet: FleetKpis) -> dict[str, Any]:
    """Machine counts by status are left out: the machines table has the status."""
    return {
        "open_recos_by_priority": fleet.open_recommendations_by_priority.model_dump(),
        "expected_loss_eur": fleet.expected_loss_eur,
        "avoided_loss_eur": fleet.avoided_loss_eur,
    }


def _machine_row(m: MachineSummary, shown_reco_ids: set[int]) -> list[Any]:
    r = m.latest_reading
    p = m.latest_prediction
    reading: list[Any] = (
        [None] * 6
        if r is None
        else [
            kelvin_to_celsius(r.air_temp_k),
            kelvin_to_celsius(r.process_temp_k),
            round(r.process_temp_k - r.air_temp_k, 1),
            r.rotational_speed_rpm,
            r.torque_nm,
            r.tool_wear_min,
        ]
    )
    return [
        m.code,
        m.criticality.value,
        m.quality_variant.value,
        m.status.value,
        *reading,
        percent(p.failure_probability) if p else None,
        _primary_id(m) if _primary_id(m) in shown_reco_ids else None,
    ]


def _primary_id(m: MachineSummary) -> int | None:
    return m.primary_recommendation.id if m.primary_recommendation else None


def _machines(
    machines: Sequence[MachineSummary], shown_reco_ids: set[int]
) -> dict[str, Any]:
    """A table whose rows are grouped by customer: {customer: [row, ...]}.

    primary_reco_id is given only when that recommendation is in the
    recommendations table, so it never points to a missing row.
    """
    table = _table(MACHINE_COLUMNS, [_machine_row(m, shown_reco_ids) for m in machines])
    if "columns" not in table:
        return table
    grouped: dict[str, list[list[Any]]] = {}
    for m, row in zip(machines, table["rows"], strict=True):
        grouped.setdefault(m.customer_name, []).append(row)
    return {"columns": table["columns"], "rows_by_customer": grouped}


def _focus_machine(m: MachineDetail, shown_reco_ids: set[int]) -> dict[str, Any]:
    """One machine, so a plain object, with the fields only the detail has."""
    out = dict(zip(MACHINE_COLUMNS, _machine_row(m, shown_reco_ids), strict=True))
    out["customer"] = m.customer_name
    out["model"] = m.model
    out["downtime_cost_eur_per_h"] = m.hourly_downtime_cost_eur
    out["installed"] = m.installed_at.isoformat() if m.installed_at else None
    return out


def _hours_until(ts: datetime, now: datetime) -> float:
    return round((ts - now).total_seconds() / 3600, 1)


def _recommendation_row(r: RecommendationOut, now: datetime) -> list[Any]:
    return [
        r.id,
        r.machine_code,
        r.action_name,
        r.priority.value,
        r.factors.most_likely_mode.value if r.factors.most_likely_mode else None,
        percent(r.factors.p_failure),
        _compact(r.factors.downtime_hours),
        r.status == RecommendationStatus.accepted,
        r.risk_eur,
        r.action_cost_eur,
        r.net_benefit_eur,
        _hours_until(r.deadline_at, now),
        r.rationale,
        r.decision_note or None,
    ]


def _work_order_row(w: WorkOrderOut) -> list[Any]:
    return [
        w.id,
        w.machine_code,
        w.action_name,
        w.priority.value,
        w.status.value,
        w.technician_name,
        _time(w.planned_for),
        _time(w.completed_at),
        w.actual_cost_eur,
        w.notes or None,
    ]


def _model(report: ModelsReport) -> dict[str, Any]:
    """Headline numbers only: no curves, confusion data or candidate details."""
    t = report.threshold.test
    a = report.active_model
    return {
        "winner": report.winner.name,
        "threshold_pct": _compact(
            percent(a.threshold if a else report.threshold.value)
        ),
        "test": {
            "f1": t.f1,
            "pr_auc": t.pr_auc,
            "recall": t.recall,
            "precision": t.precision,
            "accuracy": t.accuracy,
            "dummy_baseline_accuracy": report.dummy.test.accuracy,
        },
        "recall_per_mode": {k: _compact(v) for k, v in t.recall_per_mode.items()},
    }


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
    # Every machine's primary recommendation stays in the table, even past the
    # cap, so a machine row can always point to it.
    primary_ids = {_primary_id(m) for m in machines} - {None}
    shown_ids = {r.id for r in shown_recos}
    shown_recos += [
        r for r in recos[MAX_RECOMMENDATIONS:] if r.id in primary_ids - shown_ids
    ]
    shown_reco_ids = {r.id for r in shown_recos}

    by_recent = sorted(work_orders, key=lambda w: (w.created_at, w.id), reverse=True)
    open_wos = [w for w in by_recent if w.status in _OPEN_WORK_ORDERS]
    closed_wos = [w for w in by_recent if w.status not in _OPEN_WORK_ORDERS]
    shown_wos = (
        open_wos[:MAX_OPEN_WORK_ORDERS] + closed_wos[:MAX_RECENT_CLOSED_WORK_ORDERS]
    )

    snapshot: dict[str, Any] = {
        "snapshot_at": _time(now),
        "units": UNITS,
        "fleet": _fleet(fleet),
        "machines": _machines(machines, shown_reco_ids),
        "recommendations": {
            "total": len(recos),
            **_table(
                RECOMMENDATION_COLUMNS,
                [_recommendation_row(r, now) for r in shown_recos],
            ),
        },
        "work_orders": {
            "open_total": len(open_wos),
            **_table(WORK_ORDER_COLUMNS, [_work_order_row(w) for w in shown_wos]),
        },
    }
    sources = ["fleet KPIs"]
    if focus_machine is not None:
        snapshot["focus_machine"] = _focus_machine(focus_machine, shown_reco_ids)
        sources.append(f"machine {focus_machine.code}")
    else:
        sources.append("machines overview")
    sources.extend(f"recommendation {r.id}" for r in shown_recos)
    if shown_wos:
        sources.append("work orders")
    if model_report is not None:
        snapshot["model"] = _model(model_report)
        active = model_report.active_model
        version = active.version if active else model_report.winner.name
        sources.append(f"model {version}")
    return snapshot, sources
