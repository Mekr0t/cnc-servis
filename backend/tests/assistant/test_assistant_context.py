"""build_context: a pure function over the service outputs."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from typing import Any

from app.schemas.analytics import FleetKpis, PriorityCounts, StatusCounts
from app.schemas.machines import MachineDetail, MachineSummary
from app.schemas.ml_models import ModelsReport
from app.schemas.recommendations import Factors, RecommendationOut
from app.schemas.work_orders import WorkOrderOut
from app.services.assistant.context import (
    MAX_OPEN_WORK_ORDERS,
    MAX_RECENT_CLOSED_WORK_ORDERS,
    MAX_RECOMMENDATIONS,
    build_context,
)
from app.services.assistant.prompt import build_system_prompt

NOW = datetime(2026, 12, 7, 10, 0, tzinfo=UTC)

FLEET = FleetKpis(
    machine_counts_by_status=StatusCounts(
        ok=3, attention=1, warning=1, critical=1, maintenance=0, offline=0
    ),
    open_recommendations_by_priority=PriorityCounts(P1=1, P2=2, P3=0, P4=0),
    expected_loss_eur=1234.56,
    avoided_loss_eur=99.5,
)


def machine(i: int = 3, detail: bool = False) -> MachineSummary:
    data: dict[str, Any] = {
        "id": i,
        "code": f"CNC-{i:02d}",
        "name": "Mill",
        "customer_name": "ACME",
        "criticality": "A",
        "quality_variant": "M",
        "status": "warning",
        "sim_scenario": "overheat",
        "tool_change_seq": 0,
        "latest_reading": {
            "id": 1,
            "machine_id": i,
            "ts": NOW,
            "quality_variant": "M",
            "air_temp_k": 303.45,
            "process_temp_k": 311.65,
            "rotational_speed_rpm": 1310,
            "torque_nm": 52.3,
            "tool_wear_min": 140,
            "source": "simulator",
        },
        "latest_prediction": {
            "ts": NOW,
            "failure_probability": 0.72,
            "is_failure_predicted": True,
        },
        "primary_recommendation": {
            "id": 7,
            "action_code": "COOLANT",
            "action_name": "Check coolant",
            "priority": "P1",
        },
    }
    if detail:
        data |= {
            "customer_id": 1,
            "model": "VF-2",
            "hourly_downtime_cost_eur": 400.0,
            "installed_at": date(2024, 1, 1),
        }
        return MachineDetail.model_validate(data)
    return MachineSummary.model_validate(data)


def reco(i: int, priority: str = "P3", benefit: float = 10.0) -> RecommendationOut:
    return RecommendationOut.model_validate(
        {
            "id": i,
            "prediction_id": 1,
            "machine_id": 3,
            "machine_code": "CNC-03",
            "action_code": "X",
            "action_name": "Action",
            "is_primary": True,
            "priority": priority,
            "status": "proposed",
            "risk_eur": 500.0,
            "action_cost_eur": 50.0,
            "net_benefit_eur": benefit,
            "deadline_at": NOW + timedelta(hours=4),
            "rationale": f"because {i}",
            "factors": Factors(
                p_failure=0.72,
                most_likely_mode="HDF",
                risk_eur=500.0,
                action_cost_eur=50.0,
                net_benefit_eur=benefit,
                downtime_hours=2.0,
                criticality="A",
                hourly_downtime_cost_eur=400.0,
                deadline_hours=4.0,
            ),
            "decided_at": None,
            "decision_note": None,
            "created_at": NOW,
            "updated_at": NOW,
        }
    )


def work_order(i: int, status: str = "new") -> WorkOrderOut:
    return WorkOrderOut.model_validate(
        {
            "id": i,
            "machine_id": 3,
            "machine_code": "CNC-03",
            "recommendation_id": None,
            "technician_id": None,
            "technician_name": None,
            "action_code": "X",
            "action_name": "Action",
            "kind": "inspection",
            "priority": "P2",
            "status": status,
            "planned_for": None,
            "started_at": None,
            "completed_at": None,
            "actual_cost_eur": None,
            "notes": None,
            "created_at": NOW + timedelta(minutes=i),
        }
    )


def ctx(**kw: Any) -> tuple[dict[str, Any], list[str]]:
    args: dict[str, Any] = {
        "fleet": FLEET,
        "machines": [machine()],
        "recommendations": [],
        "work_orders": [],
        "model_report": None,
        "focus_machine": None,
        "now": NOW,
    }
    return build_context(**{**args, **kw})


def test_numbers_are_copied_and_temperatures_converted() -> None:
    snap, _ = ctx()

    assert snap["snapshot_at"] == NOW.isoformat()
    assert snap["fleet"]["expected_loss_eur"] == 1234.56
    assert snap["fleet"]["open_recommendations_by_priority"]["P1"] == 1
    [m] = snap["machines"]
    r = m["latest_reading"]
    assert (r["air_temp_c"], r["process_temp_c"], r["delta_t_k"]) == (30.3, 38.5, 8.2)
    assert "air_temp_k" not in r and "process_temp_k" not in r
    assert (r["rotational_speed_rpm"], r["torque_nm"]) == (1310, 52.3)
    assert m["latest_prediction"] == {
        "failure_probability_percent": 72.0,
        "is_failure_predicted": True,
    }
    assert "sim_scenario" not in m and "name" not in m


def test_recommendations_p1_first_with_rationale_and_factors() -> None:
    recos = [reco(1, "P3"), reco(2, "P1"), reco(3, "P2"), reco(4, "P1", benefit=99)]
    snap, sources = ctx(recommendations=recos)

    items = snap["recommendations"]["items"]
    assert [i["priority"] for i in items] == ["P1", "P1", "P2", "P3"]
    assert [i["id"] for i in items[:2]] == [4, 2]  # larger net benefit first
    assert items[0]["rationale"] == "because 4"
    assert items[0]["failure_probability_percent"] == 72.0
    assert items[0]["most_likely_mode"] == "HDF"
    assert "recommendation 4" in sources


def test_size_is_bounded() -> None:
    recos = [reco(i) for i in range(1, 80)]
    wos = [work_order(i) for i in range(1, 60)] + [
        work_order(100 + i, "done") for i in range(20)
    ]
    snap, _ = ctx(recommendations=recos, work_orders=wos)

    assert len(snap["recommendations"]["items"]) == MAX_RECOMMENDATIONS
    assert snap["recommendations"]["total"] == 79
    items = snap["work_orders"]["items"]
    assert len(items) == MAX_OPEN_WORK_ORDERS + MAX_RECENT_CLOSED_WORK_ORDERS
    assert sum(i["status"] == "done" for i in items) == MAX_RECENT_CLOSED_WORK_ORDERS
    assert snap["work_orders"]["open_total"] == 59


def test_no_model_block_without_report() -> None:
    snap, sources = ctx()

    assert "model" not in snap
    assert not any(s.startswith("model ") for s in sources)


def test_focus_machine_and_sources() -> None:
    snap, sources = ctx(focus_machine=machine(detail=True))

    assert snap["focus_machine"]["code"] == "CNC-03"
    assert snap["focus_machine"]["hourly_downtime_cost_eur"] == 400.0
    assert sources[:2] == ["fleet KPIs", "machine CNC-03"]


def test_prompt_contains_snapshot_and_language_rules() -> None:
    snap, _ = ctx()

    prompt = build_system_prompt(snap)
    assert "Reply in Slovak if the user's last message is in Slovak" in prompt
    assert "otherwise in English" in prompt and "any other language" in prompt
    assert '"Recommendations"' in prompt and '"What-if simulator"' in prompt
    assert "CNC-03" in prompt and "read-only" in prompt
    assert "overheat" not in prompt  # the simulator scenario stays hidden


def test_primary_recommendation_deadline_comes_from_the_recommendation() -> None:
    snap, _ = ctx(recommendations=[reco(7)])

    assert snap["machines"][0]["primary_recommendation"] == {
        "action_name": "Check coolant",
        "priority": "P1",
        "deadline_at": (NOW + timedelta(hours=4)).isoformat(),
    }


def test_snapshot_of_six_machines_is_small() -> None:
    machines = [machine(i) for i in range(1, 7)]
    snap, _ = ctx(machines=machines)

    assert len(json.dumps(snap, ensure_ascii=False, separators=(",", ":"))) <= 3500


def test_model_block_keeps_dummy_baseline_and_drops_curves() -> None:
    from pathlib import Path

    reports = Path(__file__).resolve().parents[3] / "ml" / "reports" / "metrics.json"
    if not reports.is_file():
        import pytest

        pytest.skip("no metrics.json")
    metrics = json.loads(reports.read_text(encoding="utf-8"))
    winner = metrics["winner"]["name"]
    curves = {c["name"]: c["pr_curve"] for c in metrics["candidates"]}
    metrics["threshold"].setdefault("pr_curve", curves[winner])
    report = ModelsReport.model_validate({**metrics, "active_model": None})

    snap, sources = ctx(model_report=report)

    m = snap["model"]
    assert m["dummy_baseline_accuracy"] == report.dummy.test.accuracy
    assert m["test_f1"] == report.threshold.test.f1
    assert "pr_curve" not in json.dumps(snap) and "confusion" not in json.dumps(snap)
    assert f"model {winner}" in sources
