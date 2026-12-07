"""Prescriptive engine, SPEC §5.4–§5.6: scenarios S1–S6, the worked example,
the tool-life rule (ADR 0003), the fallback, ranking and the cap."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from app.seed.data import ACTIONS
from app.services.prescriptive.config import DEFAULT_CONFIG
from app.services.prescriptive.engine import (
    CatalogAction,
    EngineResult,
    MachineContext,
    PredictionInput,
    ReadingInput,
    recommend,
)

NOW = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)
CATALOG = [
    CatalogAction(**{k: v for k, v in a.items() if k != "description"}) for a in ACTIONS
]
A = MachineContext("A", 250.0)
B = MachineContext("B", 150.0)
C = MachineContext("C", 80.0)
FACTOR_KEYS = {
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


def _pred(p: float, **modes: float) -> PredictionInput:
    probs = {"TWF": 0.0, "HDF": 0.0, "PWF": 0.0, "OSF": 0.0, **modes}
    return PredictionInput(p, 0.19, probs, {})


def _reading(wear: int = 50, torque: float = 40.0) -> ReadingInput:
    return ReadingInput(300.0, 310.0, 1500, torque, wear)


def _codes(result: EngineResult) -> list[str]:
    return [r.action_code for r in result.recommendations]


def _net(result: EngineResult, code: str) -> float:
    return next(
        r.net_benefit_eur for r in result.recommendations if r.action_code == code
    )


def _check_contract(result: EngineResult) -> None:
    for i, rec in enumerate(result.recommendations):
        assert rec.rationale.strip()
        assert set(rec.factors) == FACTOR_KEYS
        assert rec.is_primary == (i == 0)
        assert rec.priority == result.priority


def test_s1_normal_operation_has_no_recommendation() -> None:
    result = recommend(_pred(0.02, HDF=0.005), _reading(50), B, CATALOG, NOW)

    assert (result.priority, result.recommendations) == ("P4", [])


def test_s2_overheating_speed_adjust_then_cooling() -> None:
    # SPEC §5.5 worked example: modes HDF 0.68, OSF 0.05, PWF 0.03, TWF 0.02.
    result = recommend(
        _pred(0.72, HDF=0.68, OSF=0.05, PWF=0.03, TWF=0.02),
        _reading(140, 52.3),
        B,
        CATALOG,
        NOW,
    )

    assert result.priority == "P2"
    assert _codes(result) == ["SPEED_ADJUST", "COOLING_SERVICE"]
    assert result.recommendations[0].risk_eur == pytest.approx(972.5)
    assert _net(result, "SPEED_ADJUST") == pytest.approx(495.6)
    assert _net(result, "COOLING_SERVICE") == pytest.approx(351.9)
    # LOAD_REDUCE (benefit 8.25 < 50) and EMERGENCY_STOP (not P1) are absent.
    assert "LOAD_REDUCE" not in _codes(result)
    assert "EMERGENCY_STOP" not in _codes(result)
    assert result.recommendations[0].deadline_at == NOW + timedelta(hours=8)
    _check_contract(result)


def test_s3_overload_load_reduce_tool_replace_reschedule() -> None:
    result = recommend(
        _pred(0.90, OSF=0.88, PWF=0.04, TWF=0.03),
        _reading(175, 65),
        A,
        CATALOG,
        NOW,
    )

    assert result.priority == "P1"
    assert _codes(result) == ["LOAD_REDUCE", "TOOL_REPLACE", "JOB_RESCHEDULE"]
    assert _net(result, "LOAD_REDUCE") == pytest.approx(957, abs=1)
    assert _net(result, "TOOL_REPLACE") == pytest.approx(908, abs=1)
    assert _net(result, "JOB_RESCHEDULE") == pytest.approx(802, abs=1)
    assert result.recommendations[0].deadline_at == NOW + timedelta(hours=1)
    _check_contract(result)


def test_s4_low_power_emergency_stop_first() -> None:
    result = recommend(
        _pred(0.85, PWF=0.84, HDF=0.01),
        _reading(30, 10),
        C,
        CATALOG,
        NOW,
    )

    assert result.priority == "P1"
    assert _codes(result) == ["EMERGENCY_STOP", "DRIVE_INSPECTION", "SPEED_ADJUST"]
    assert _net(result, "EMERGENCY_STOP") == pytest.approx(1414, abs=15)
    assert _net(result, "DRIVE_INSPECTION") == pytest.approx(1128, abs=5)
    assert _net(result, "SPEED_ADJUST") == pytest.approx(884, abs=10)
    _check_contract(result)


def test_s5_worn_tool_replaced_by_the_tool_life_rule() -> None:
    result = recommend(_pred(0.06, TWF=0.04), _reading(185, 35), B, CATALOG, NOW)

    assert result.priority == "P3"
    assert _codes(result) == ["TOOL_REPLACE"]
    [rec] = result.recommendations
    assert rec.net_benefit_eur < DEFAULT_CONFIG.min_net_benefit_eur  # only the rule
    assert "185 min" in rec.rationale and "15 min" in rec.rationale
    assert "200 min limit" in rec.rationale
    assert rec.deadline_at == NOW + timedelta(hours=72)
    _check_contract(result)


def test_s6_unknown_cause_falls_back_to_monitor() -> None:
    result = recommend(_pred(0.60, HDF=0.02, TWF=0.01), _reading(90), B, CATALOG, NOW)

    assert result.priority == "P2"
    assert _codes(result) == ["MONITOR"]
    [rec] = result.recommendations
    assert rec.factors["most_likely_mode"] is None
    assert "unknown" in rec.rationale and "inspection" in rec.rationale
    _check_contract(result)


def test_tool_life_rule_does_not_duplicate_a_paying_tool_replace() -> None:
    # S3 has TOOL_REPLACE as a regular candidate at wear 175; the rule adds nothing.
    result = recommend(
        _pred(0.90, OSF=0.88, PWF=0.04, TWF=0.03), _reading(175, 65), A, CATALOG, NOW
    )

    assert _codes(result).count("TOOL_REPLACE") == 1


def test_tool_life_rule_edges() -> None:
    # 30 min left: rule applies (P3); 31 min left: nothing (P4).
    at_30 = recommend(_pred(0.01), _reading(170), B, CATALOG, NOW)
    at_31 = recommend(_pred(0.01), _reading(169), B, CATALOG, NOW)

    assert (at_30.priority, _codes(at_30)) == ("P3", ["TOOL_REPLACE"])
    assert (at_31.priority, at_31.recommendations) == ("P4", [])
    # 10 min left escalates the priority to P2 and the deadline to 8 h.
    at_10 = recommend(_pred(0.01), _reading(190), B, CATALOG, NOW)
    assert at_10.priority == "P2"
    assert at_10.recommendations[0].deadline_at == NOW + timedelta(hours=8)


def test_emergency_stop_only_at_p1() -> None:
    p1 = recommend(_pred(0.85, PWF=0.84), _reading(30, 10), C, CATALOG, NOW)
    p2 = recommend(_pred(0.55, PWF=0.54), _reading(30, 10), C, CATALOG, NOW)

    assert "EMERGENCY_STOP" in _codes(p1)
    assert p2.priority == "P2"
    assert "EMERGENCY_STOP" not in _codes(p2)


def test_applicability_thresholds_are_read_from_the_catalog() -> None:
    # Strong OSF risk, but torque 44 < 45 and wear 99 < 100 (and < 60 is false).
    result = recommend(_pred(0.70, OSF=0.70), _reading(50, 44), B, CATALOG, NOW)
    codes = _codes(result)

    assert "LOAD_REDUCE" not in codes
    assert "JOB_RESCHEDULE" not in codes
    assert "TOOL_REPLACE" not in codes  # wear 50 < 60
    # Same prediction with torque 45 and wear 100 qualifies for all three.
    full = recommend(_pred(0.70, OSF=0.70), _reading(100, 45), B, CATALOG, NOW)
    assert set(_codes(full)) == {"LOAD_REDUCE", "JOB_RESCHEDULE", "TOOL_REPLACE"}


def test_fallback_when_nothing_pays_off_even_with_a_known_mode() -> None:
    result = recommend(_pred(0.55, TWF=0.10), _reading(50), B, CATALOG, NOW)

    assert _codes(result) == ["MONITOR"]
    assert result.recommendations[0].factors["most_likely_mode"] == "TWF"
    _check_contract(result)


def test_no_fallback_when_something_qualifies() -> None:
    result = recommend(_pred(0.72, HDF=0.68), _reading(140, 52.3), B, CATALOG, NOW)

    assert "MONITOR" not in _codes(result)


def test_missing_fallback_action_gives_no_recommendation() -> None:
    catalog = [a for a in CATALOG if a.code != "MONITOR"]
    result = recommend(_pred(0.60, HDF=0.02), _reading(90), B, catalog, NOW)

    assert (result.priority, result.recommendations) == ("P2", [])


def test_ranking_is_by_net_benefit_and_capped() -> None:
    result = recommend(
        _pred(0.90, OSF=0.88, PWF=0.04, TWF=0.03), _reading(175, 65), A, CATALOG, NOW
    )
    nets = [r.net_benefit_eur for r in result.recommendations]

    assert nets == sorted(nets, reverse=True)
    assert len(nets) == DEFAULT_CONFIG.max_recommendations
    assert [r.is_primary for r in result.recommendations] == [True, False, False]
    # Emergency stop also qualified at P1 but ranks 4th and is cut off by the cap.
    assert "EMERGENCY_STOP" not in _codes(result)

    wider = replace(DEFAULT_CONFIG, max_recommendations=6)
    full = recommend(
        _pred(0.90, OSF=0.88, PWF=0.04, TWF=0.03),
        _reading(175, 65),
        A,
        CATALOG,
        NOW,
        wider,
    )
    assert len(full.recommendations) > 3
    assert "EMERGENCY_STOP" in _codes(full)


def test_every_non_p4_scenario_has_rationale_and_factors() -> None:
    cases = [
        (_pred(0.72, HDF=0.68), _reading(140, 52.3), B),
        (_pred(0.85, PWF=0.84), _reading(30, 10), C),
        (_pred(0.06, TWF=0.04), _reading(185, 35), B),
        (_pred(0.60, HDF=0.02), _reading(90), B),
    ]
    for pred, reading, machine in cases:
        result = recommend(pred, reading, machine, CATALOG, NOW)
        assert result.recommendations
        _check_contract(result)
