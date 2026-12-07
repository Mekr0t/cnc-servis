"""Prescriptive engine: the interface fixed by ARCH-06 (priority, costs, contract).

The full algorithm and scenarios S1–S6 are in test_engine_scenarios.py.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.seed.data import ACTIONS
from app.services.prescriptive.config import DEFAULT_CONFIG
from app.services.prescriptive.engine import (
    CatalogAction,
    MachineContext,
    PredictionInput,
    ReadingInput,
    action_cost_eur,
    failure_cost_eur,
    priority,
    recommend,
)

NOW = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)
CATALOG = [
    CatalogAction(**{k: v for k, v in a.items() if k != "description"}) for a in ACTIONS
]
B = MachineContext("B", 150.0)


def _pred(p: float, **modes: float) -> PredictionInput:
    probs = {"TWF": 0.0, "HDF": 0.0, "PWF": 0.0, "OSF": 0.0, **modes}
    return PredictionInput(p, 0.19, probs, {})


def _reading(wear: int = 50, torque: float = 40.0) -> ReadingInput:
    return ReadingInput(300.0, 310.0, 1500, torque, wear)


# SPEC §5.6: the expected priority of S1–S6.
@pytest.mark.parametrize(
    ("pred", "reading", "machine", "expected"),
    [
        (_pred(0.02, HDF=0.005), _reading(50), B, "P4"),  # S1
        (_pred(0.72, HDF=0.68), _reading(140, 52.3), B, "P2"),  # S2
        (
            _pred(0.90, OSF=0.88),
            _reading(175, 65),
            MachineContext("A", 250),
            "P1",
        ),  # S3
        (_pred(0.85, PWF=0.84), _reading(30, 10), MachineContext("C", 80), "P1"),  # S4
        (_pred(0.06, TWF=0.04), _reading(185, 35), B, "P3"),  # S5
        (_pred(0.60, HDF=0.02), _reading(90), B, "P2"),  # S6
    ],
)
def test_priority_of_the_spec_scenarios(
    pred: PredictionInput, reading: ReadingInput, machine: MachineContext, expected: str
) -> None:
    assert priority(pred, reading, machine) == expected


def test_failure_and_action_costs_match_the_worked_example() -> None:
    # SPEC §5.5: HDF 600 + 4 x 150 = 1,200; SPEED_ADJUST 0.1 x 45 + 0.2 x 150 = 34.5
    assert failure_cost_eur("HDF", 150, DEFAULT_CONFIG) == 1200
    speed = next(a for a in CATALOG if a.code == "SPEED_ADJUST")
    assert action_cost_eur(speed, 150, DEFAULT_CONFIG) == pytest.approx(34.5)


def test_p4_gets_no_recommendation() -> None:
    result = recommend(_pred(0.02, HDF=0.005), _reading(), B, CATALOG, NOW)

    assert (result.priority, result.recommendations) == ("P4", [])


def test_s6_unknown_mode_falls_back_to_monitor() -> None:
    result = recommend(_pred(0.60, HDF=0.02), _reading(90), B, CATALOG, NOW)

    [rec] = result.recommendations
    assert rec.action_code == "MONITOR"
    assert rec.is_primary
    assert rec.deadline_at == NOW + timedelta(hours=8)
    assert rec.factors["most_likely_mode"] is None
    assert "unknown" in rec.rationale


def test_factors_have_the_contract_fields() -> None:
    rec = recommend(
        _pred(0.72, HDF=0.68), _reading(140, 52.3), B, CATALOG, NOW
    ).recommendations[0]

    assert set(rec.factors) == {
        "p_failure",
        "most_likely_mode",
        "risk_eur",
        "action_cost_eur",
        "net_benefit_eur",
        "downtime_hours",
        "criticality",
        "hourly_downtime_cost_eur",
        "deadline_hours",
    }
    assert rec.factors["most_likely_mode"] == "HDF"
    # SPEC §5.5: risk 816 + 8 + 81 + 67.5 with these mode probabilities -> HDF only
    assert rec.risk_eur == pytest.approx(0.68 * 1200)
