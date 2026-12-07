"""Persisting engine output (SPEC §5.4 "Persistence") and the machine status (§2)."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.models import ActionCatalog, Machine, Prediction, Recommendation, WorkOrder
from app.schemas.common import MachineStatus, Priority
from app.schemas.recommendations import RecommendationOut, RecommendationStatus
from app.schemas.work_orders import WorkOrderStatus
from app.services.prescriptive.config import DEFAULT_CONFIG, EngineConfig
from app.services.prescriptive.engine import CatalogAction, EngineRecommendation

OPEN = (RecommendationStatus.proposed, RecommendationStatus.accepted)

STATUS_BY_PRIORITY = {
    Priority.P1: MachineStatus.critical,
    Priority.P2: MachineStatus.warning,
    Priority.P3: MachineStatus.attention,
    Priority.P4: MachineStatus.ok,
}


def active_catalog(db: Session) -> list[CatalogAction]:
    rows = db.scalars(select(ActionCatalog).where(ActionCatalog.active))
    return [
        CatalogAction(
            code=a.code,
            name=a.name,
            action_type=a.action_type,
            parts_cost_eur=a.parts_cost_eur,
            labor_hours=a.labor_hours,
            downtime_hours=a.downtime_hours,
            productivity_loss_hours=a.productivity_loss_hours,
            effectiveness=a.effectiveness,
            applicability=a.applicability,
        )
        for a in rows
    ]


def _is_higher(new: str, old: str) -> bool:
    """P1 is the highest priority."""
    return new < old


def _apply(row: Recommendation, rec: EngineRecommendation, pred: Prediction) -> None:
    row.prediction_id = pred.id
    row.risk_eur = rec.risk_eur
    row.action_cost_eur = rec.action_cost_eur
    row.net_benefit_eur = rec.net_benefit_eur
    row.rationale = rec.rationale
    row.factors = rec.factors
    row.miss_count = 0


def persist(
    db: Session,
    machine: Machine,
    pred: Prediction,
    recommendations: Sequence[EngineRecommendation],
    cfg: EngineConfig = DEFAULT_CONFIG,
) -> list[Recommendation]:
    """Store the engine output for one prediction; return the created or
    updated recommendations.

    At most one open recommendation per (machine, action): a proposed one is
    updated (a higher priority escalates it and takes the new evidence; a lower
    one keeps the priority, deadline and evidence and only resets the misses),
    an accepted one is never changed automatically. Proposed recommendations
    that were not recommended again count a miss and expire after
    ``cfg.expire_after_misses``. For a non-empty engine output at most one
    proposed row of the machine is primary: the highest-ranked recommendation
    that is stored as proposed this round (none if every recommended action is
    already accepted).
    """
    open_rows = {
        row.action_code: row
        for row in db.scalars(
            select(Recommendation).where(
                Recommendation.machine_id == machine.id,
                Recommendation.status.in_(OPEN),
            )
        )
    }
    touched: list[Recommendation] = []
    stored: dict[str, Recommendation] = {}
    for rec in recommendations:
        row = open_rows.get(rec.action_code)
        if row is None:
            row = Recommendation(
                machine_id=machine.id,
                action_code=rec.action_code,
                priority=rec.priority,
                deadline_at=rec.deadline_at,
                status=RecommendationStatus.proposed,
                is_primary=False,
            )
            _apply(row, rec, pred)
            db.add(row)
            open_rows[rec.action_code] = row
        elif row.status == RecommendationStatus.proposed:
            if _is_higher(row.priority, rec.priority):
                # Lower priority than stored: keep priority, deadline and the
                # evidence that justifies them; the need is only confirmed.
                row.miss_count = 0
            else:
                _apply(row, rec, pred)
                if _is_higher(rec.priority, row.priority):
                    row.priority = rec.priority
                    row.deadline_at = rec.deadline_at
        else:
            continue
        touched.append(row)
        stored[rec.action_code] = row

    recommended = {rec.action_code for rec in recommendations}
    for code, row in open_rows.items():
        if code in recommended or row.status != RecommendationStatus.proposed:
            continue
        row.miss_count += 1
        if row.miss_count >= cfg.expire_after_misses:
            row.status = RecommendationStatus.expired

    if recommendations:
        primary = next(
            (
                stored[rec.action_code]
                for rec in recommendations
                if rec.action_code in stored
            ),
            None,
        )
        for row in open_rows.values():
            if row.status == RecommendationStatus.proposed:
                row.is_primary = row is primary
    db.flush()
    return touched


def refresh_machine_status(db: Session, machine: Machine) -> None:
    """SPEC §2: offline (simulated failure) stays until its work order is done;
    an in-progress work order with downtime -> maintenance; otherwise the
    highest priority of the open recommendations."""
    if machine.status == MachineStatus.offline:
        return
    in_maintenance = db.scalar(
        select(
            exists().where(
                WorkOrder.machine_id == machine.id,
                WorkOrder.status == WorkOrderStatus.in_progress,
                WorkOrder.action_code == ActionCatalog.code,
                ActionCatalog.downtime_hours > 0,
            )
        )
    )
    if in_maintenance:
        machine.status = MachineStatus.maintenance
        return
    top = db.scalar(
        select(func.min(Recommendation.priority)).where(
            Recommendation.machine_id == machine.id,
            Recommendation.status.in_(OPEN),
        )
    )
    machine.status = STATUS_BY_PRIORITY[Priority(top)] if top else MachineStatus.ok


def recommendation_out(row: Recommendation) -> RecommendationOut:
    fields = set(RecommendationOut.model_fields) - {"machine_code", "action_name"}
    return RecommendationOut.model_validate(
        {
            **{name: getattr(row, name) for name in fields},
            "machine_code": row.machine.code,
            "action_name": row.action.name,
        }
    )
