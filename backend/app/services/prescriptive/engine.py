"""Prescriptive engine (SPEC §5): prediction + machine context -> recommendations.

A pure function: no DB, no HTTP, no clock (``now`` is a parameter). Persistence
and deduplication are in ``app.services.recommendation_service``.

The interface below (the input and output types and ``recommend``) is fixed by
ARCH-06 and used by the ingest and by POST /predict. The algorithm is DOM-04
(domain expert). Until then this module implements steps 1 (risk), 2 (priority)
and 5 (fallback) of SPEC §5.4: every non-P4 prediction gets the fallback action.
DOM-04 adds step 3 (evaluating the catalog), 4 (the tool-life rule),
6 (ranking) and the rationale templates (``rationale.py``), and makes the
scenarios S1–S6 (SPEC §5.6) pass.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from app.services.prescriptive.config import DEFAULT_CONFIG, EngineConfig

MODES: tuple[str, ...] = ("TWF", "HDF", "PWF", "OSF")


@dataclass(frozen=True)
class PredictionInput:
    failure_probability: float
    threshold: float
    mode_probabilities: Mapping[str, float]
    derived: Mapping[str, float]


@dataclass(frozen=True)
class ReadingInput:
    air_temp_k: float
    process_temp_k: float
    rotational_speed_rpm: int
    torque_nm: float
    tool_wear_min: int


@dataclass(frozen=True)
class MachineContext:
    criticality: str
    hourly_downtime_cost_eur: float


@dataclass(frozen=True)
class CatalogAction:
    code: str
    name: str
    action_type: str
    parts_cost_eur: float
    labor_hours: float
    downtime_hours: float
    productivity_loss_hours: float
    effectiveness: Mapping[str, float]
    applicability: Mapping[str, Any]


@dataclass(frozen=True)
class EngineRecommendation:
    action_code: str
    action_name: str
    is_primary: bool
    priority: str
    risk_eur: float
    action_cost_eur: float
    net_benefit_eur: float
    deadline_at: datetime
    rationale: str
    # The contract's Factors (app.schemas.recommendations.Factors).
    factors: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class EngineResult:
    priority: str
    recommendations: list[EngineRecommendation]


def failure_cost_eur(mode: str, hourly_cost: float, cfg: EngineConfig) -> float:
    """C_fail(m): repair plus the downtime of an unplanned failure."""
    return cfg.repair_eur[mode] + cfg.downtime_h[mode] * hourly_cost


def action_cost_eur(
    action: CatalogAction, hourly_cost: float, cfg: EngineConfig
) -> float:
    return (
        action.parts_cost_eur
        + action.labor_hours * cfg.labor_rate_eur_h
        + (action.downtime_hours + action.productivity_loss_hours) * hourly_cost
    )


def priority(
    pred: PredictionInput,
    reading: ReadingInput,
    machine: MachineContext,
    cfg: EngineConfig = DEFAULT_CONFIG,
) -> str:
    """SPEC §5.4, step 2: risk + criticality + remaining tool life."""
    p = pred.failure_probability
    life = cfg.tool_life_limit_min - reading.tool_wear_min
    if p >= cfg.p1_probability or (
        p >= cfg.p1_probability_criticality_a and machine.criticality == "A"
    ):
        return "P1"
    if p >= cfg.p2_probability or life <= cfg.p2_tool_life_min:
        return "P2"
    if p >= pred.threshold or life <= cfg.p3_tool_life_min:
        return "P3"
    return "P4"


def most_likely_mode(
    mode_probabilities: Mapping[str, float], cfg: EngineConfig = DEFAULT_CONFIG
) -> str | None:
    mode = max(MODES, key=lambda m: mode_probabilities.get(m, 0.0))
    return mode if mode_probabilities.get(mode, 0.0) >= cfg.mode_signal_min else None


def recommend(
    pred: PredictionInput,
    reading: ReadingInput,
    machine: MachineContext,
    catalog: Sequence[CatalogAction],
    now: datetime,
    cfg: EngineConfig = DEFAULT_CONFIG,
) -> EngineResult:
    """Recommendations for one prediction, the primary one first."""
    hourly = machine.hourly_downtime_cost_eur
    risk = {
        m: pred.mode_probabilities.get(m, 0.0) * failure_cost_eur(m, hourly, cfg)
        for m in MODES
    }
    total_risk = sum(risk.values())
    prio = priority(pred, reading, machine, cfg)
    if prio == "P4":
        return EngineResult(prio, [])

    # Steps 3, 4 and 6 (DOM-04) go here. Until then: step 5, the fallback.
    fallback = next((a for a in catalog if a.code == cfg.fallback_action), None)
    if fallback is None:
        return EngineResult(prio, [])

    cost = action_cost_eur(fallback, hourly, cfg)
    avoided = sum(fallback.effectiveness.get(m, 0.0) * risk[m] for m in MODES)
    deadline_h = cfg.deadline_hours[prio]
    mode = most_likely_mode(pred.mode_probabilities, cfg)
    factors = {
        "p_failure": pred.failure_probability,
        "most_likely_mode": mode,
        "risk_eur": round(total_risk, 2),
        "action_cost_eur": round(cost, 2),
        "net_benefit_eur": round(avoided - cost, 2),
        "downtime_hours": fallback.downtime_hours,
        "criticality": machine.criticality,
        "hourly_downtime_cost_eur": hourly,
        "deadline_hours": deadline_h,
    }
    cause = f"most likely {mode}" if mode else "the failure mode is unknown"
    rationale = (
        f"Failure probability {pred.failure_probability:.0%} "
        f"(threshold {pred.threshold:.0%}), {cause}. "
        f"Expected loss without intervention: €{total_risk:,.0f}. "
        f"Recommended: {fallback.name.lower()}. "
        f"Priority {prio}: within {deadline_h:g} h."
    )
    return EngineResult(
        prio,
        [
            EngineRecommendation(
                action_code=fallback.code,
                action_name=fallback.name,
                is_primary=True,
                priority=prio,
                risk_eur=factors["risk_eur"],
                action_cost_eur=factors["action_cost_eur"],
                net_benefit_eur=factors["net_benefit_eur"],
                deadline_at=now + timedelta(hours=deadline_h),
                rationale=rationale,
                factors=factors,
            )
        ][: cfg.max_recommendations],
    )
