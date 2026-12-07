"""Prescriptive engine (SPEC §5): prediction + machine context -> recommendations.

A pure function: no DB, no HTTP, no clock (``now`` is a parameter). Persistence
and deduplication are in ``app.services.recommendation_service``.

The interface below (the input and output types and ``recommend``) is fixed by
ARCH-06 and used by the ingest and by POST /predict. The algorithm is SPEC §5.4
(DOM-04): risk per mode, priority, evaluation of the catalog, the tool-life rule
(ADR 0003), the fallback and ranking; the sentences are in ``rationale.py``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from app.services.prescriptive import rationale as text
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


def applicable(
    action: CatalogAction,
    reading: ReadingInput,
    prio: str,
    cfg: EngineConfig = DEFAULT_CONFIG,
) -> bool:
    """Catalog ``applicability`` rules (app/seed/data.py); never the fallback."""
    rules = action.applicability
    if action.code == cfg.fallback_action or rules.get("fallback"):
        return False
    if "priority" in rules and rules["priority"] != prio:
        return False
    if reading.tool_wear_min < rules.get("tool_wear_min_gte", float("-inf")):
        return False
    return reading.torque_nm >= rules.get("torque_nm_gte", float("-inf"))


@dataclass(frozen=True)
class _Evaluation:
    action: CatalogAction
    cost: float
    net_benefit: float
    by_rule: bool = False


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
    life = cfg.tool_life_limit_min - reading.tool_wear_min
    # 1) risk per mode
    risk = {
        m: pred.mode_probabilities.get(m, 0.0) * failure_cost_eur(m, hourly, cfg)
        for m in MODES
    }
    total_risk = sum(risk.values())
    # 2) priority
    prio = priority(pred, reading, machine, cfg)
    if prio == "P4":
        return EngineResult(prio, [])

    def evaluate(action: CatalogAction, by_rule: bool = False) -> _Evaluation:
        cost = action_cost_eur(action, hourly, cfg)
        avoided = sum(action.effectiveness.get(m, 0.0) * risk[m] for m in MODES)
        return _Evaluation(action, cost, avoided - cost, by_rule)

    # 3) every applicable action whose net benefit is large enough
    found = [
        e
        for e in (evaluate(a) for a in catalog if applicable(a, reading, prio, cfg))
        if e.net_benefit >= cfg.min_net_benefit_eur
    ]
    # 4) tool-life rule (ADR 0003): the model barely sees TWF
    if life <= cfg.p3_tool_life_min and all(
        e.action.code != cfg.tool_life_action for e in found
    ):
        tool = next((a for a in catalog if a.code == cfg.tool_life_action), None)
        if tool is not None:
            found.append(evaluate(tool, by_rule=True))
    # 5) fallback: there is risk but nothing pays off
    if not found:
        fallback = next((a for a in catalog if a.code == cfg.fallback_action), None)
        if fallback is None:
            return EngineResult(prio, [])
        found.append(evaluate(fallback))
    # 6) rank by net benefit (stable: catalog order breaks ties), cap
    found.sort(key=lambda e: -e.net_benefit)
    found = found[: cfg.max_recommendations]

    deadline_h = cfg.deadline_hours[prio]
    mode = most_likely_mode(pred.mode_probabilities, cfg)
    out: list[EngineRecommendation] = []
    for i, e in enumerate(found):
        a = e.action
        if e.by_rule:
            sentence = text.tool_life_rationale(
                action_name=a.name,
                wear_min=reading.tool_wear_min,
                remaining_min=life,
                limit_min=cfg.tool_life_limit_min,
                cost_eur=e.cost,
                priority=prio,
                deadline_h=deadline_h,
            )
        elif a.code == cfg.fallback_action:
            sentence = text.fallback_rationale(
                action_name=a.name,
                p=pred.failure_probability,
                threshold=pred.threshold,
                mode=mode,
                risk_eur=total_risk,
                priority=prio,
                deadline_h=deadline_h,
            )
        else:
            sentence = text.action_rationale(
                action_name=a.name,
                p=pred.failure_probability,
                threshold=pred.threshold,
                mode=mode,
                risk_eur=total_risk,
                cost_eur=e.cost,
                downtime_h=a.downtime_hours,
                net_benefit_eur=e.net_benefit,
                priority=prio,
                deadline_h=deadline_h,
            )
        factors = {
            "p_failure": pred.failure_probability,
            "most_likely_mode": mode,
            "risk_eur": round(total_risk, 2),
            "action_cost_eur": round(e.cost, 2),
            "net_benefit_eur": round(e.net_benefit, 2),
            "downtime_hours": a.downtime_hours,
            "criticality": machine.criticality,
            "hourly_downtime_cost_eur": hourly,
            "deadline_hours": deadline_h,
        }
        out.append(
            EngineRecommendation(
                action_code=a.code,
                action_name=a.name,
                is_primary=i == 0,
                priority=prio,
                risk_eur=factors["risk_eur"],
                action_cost_eur=factors["action_cost_eur"],
                net_benefit_eur=factors["net_benefit_eur"],
                deadline_at=now + timedelta(hours=deadline_h),
                rationale=sentence,
                factors=factors,
            )
        )
    return EngineResult(prio, out)
