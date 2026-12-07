"""build_context: a pure function over the service outputs."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from app.core.config import get_settings
from app.schemas import ml_models
from app.schemas.analytics import FleetKpis, PriorityCounts, StatusCounts
from app.schemas.machines import MachineDetail, MachineSummary
from app.schemas.ml_models import (
    ActiveModel,
    DatasetSplit,
    DummyReport,
    ModelsReport,
    ThresholdReport,
    Winner,
)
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


def machine(
    i: int = 3,
    detail: bool = False,
    *,
    customer: str = "ACME",
    criticality: str = "A",
    variant: str = "M",
    status: str = "warning",
    air_k: float = 303.45,
    process_k: float = 311.65,
    rpm: int = 1310,
    torque: float = 52.3,
    wear: int = 140,
    p: float = 0.72,
    primary: tuple[int, str, str] | None = (7, "Check coolant", "P1"),
) -> MachineSummary:
    data: dict[str, Any] = {
        "id": i,
        "code": f"CNC-{i:02d}",
        "name": "Mill",
        "customer_name": customer,
        "criticality": criticality,
        "quality_variant": variant,
        "status": status,
        "sim_scenario": "overheat",
        "tool_change_seq": 0,
        "latest_reading": {
            "id": 1,
            "machine_id": i,
            "ts": NOW,
            "quality_variant": variant,
            "air_temp_k": air_k,
            "process_temp_k": process_k,
            "rotational_speed_rpm": rpm,
            "torque_nm": torque,
            "tool_wear_min": wear,
            "source": "simulator",
        },
        "latest_prediction": {
            "ts": NOW,
            "failure_probability": p,
            "is_failure_predicted": p >= 0.19,
        },
        "primary_recommendation": None
        if primary is None
        else {
            "id": primary[0],
            "action_code": "X",
            "action_name": primary[1],
            "priority": primary[2],
        },
    }
    if detail:
        data |= {
            "customer_id": 1,
            "model": "VF-2",
            "hourly_downtime_cost_eur": 400.0,
            "installed_at": date(2024, 1, 1),
            "archived_at": None,
        }
        return MachineDetail.model_validate(data)
    return MachineSummary.model_validate(data)


def reco(
    i: int,
    priority: str = "P3",
    benefit: float = 10.0,
    *,
    machine_code: str = "CNC-03",
    action: str = "Action",
    rationale: str | None = None,
    mode: str = "HDF",
    risk: float = 500.0,
    cost: float = 50.0,
    hours: float = 4.0,
    p: float = 0.72,
    downtime: float = 2.0,
) -> RecommendationOut:
    return RecommendationOut.model_validate(
        {
            "id": i,
            "prediction_id": 1,
            "machine_id": 3,
            "machine_code": machine_code,
            "action_code": "X",
            "action_name": action,
            "is_primary": True,
            "priority": priority,
            "status": "proposed",
            "risk_eur": risk,
            "action_cost_eur": cost,
            "net_benefit_eur": benefit,
            "deadline_at": NOW + timedelta(hours=hours),
            "rationale": rationale or f"because {i}",
            "factors": Factors(
                p_failure=p,
                most_likely_mode=mode,
                risk_eur=risk,
                action_cost_eur=cost,
                net_benefit_eur=benefit,
                downtime_hours=downtime,
                criticality="A",
                hourly_downtime_cost_eur=400.0,
                deadline_hours=hours,
            ),
            "decided_at": None,
            "decision_note": None,
            "created_at": NOW,
            "updated_at": NOW,
        }
    )


def work_order(
    i: int,
    status: str = "new",
    *,
    machine_code: str = "CNC-03",
    action: str = "Action",
    technician: str | None = None,
    planned: datetime | None = None,
    kind: str = "inspection",
    priority: str = "P2",
) -> WorkOrderOut:
    return WorkOrderOut.model_validate(
        {
            "id": i,
            "machine_id": 3,
            "machine_code": machine_code,
            "recommendation_id": None,
            "technician_id": None,
            "technician_name": technician,
            "action_code": "X",
            "action_name": action,
            "kind": kind,
            "priority": priority,
            "status": status,
            "planned_for": planned,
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


def records(table: dict[str, Any]) -> list[dict[str, Any]]:
    """The rows of a columns + rows table as dicts."""
    return [dict(zip(table["columns"], row, strict=True)) for row in table["rows"]]


def machine_records(snap: dict[str, Any]) -> list[dict[str, Any]]:
    """The machine rows as dicts, with the customer they are grouped under."""
    table = snap["machines"]
    return [
        {"customer": customer, **dict(zip(table["columns"], row, strict=True))}
        for customer, rows in table["rows_by_customer"].items()
        for row in rows
    ]


def serialized(snapshot: dict[str, Any]) -> str:
    return json.dumps(snapshot, ensure_ascii=False, separators=(",", ":"))


def model_report() -> ModelsReport:
    """The headline numbers of ml/reports/metrics.json; the rest is not read."""
    test = ml_models.TestScores.model_construct(
        f1=0.7943,
        pr_auc=0.8696,
        recall=0.8235,
        precision=0.7671,
        accuracy=0.9855,
        recall_per_mode={
            "twf": 0.1,
            "hdf": 0.9655,
            "pwf": 1.0,
            "osf": 1.0,
            "no_mode": 0.0,
        },
    )
    return ModelsReport.model_construct(
        active_model=ActiveModel(
            version="2026-12-06T1258-rf",
            algorithm="RandomForestClassifier",
            threshold=0.19,
            trained_at=datetime(2026, 12, 6, 12, 58, 46, tzinfo=UTC),
        ),
        dataset=DatasetSplit(
            rows=10000, positives=339, train_rows=8000, test_rows=2000
        ),
        winner=Winner(name="random_forest_raw_derived", selection_rule="f1"),
        dummy=DummyReport.model_construct(
            test=ml_models.TestScores.model_construct(accuracy=0.966)
        ),
        threshold=ThresholdReport.model_construct(value=0.19, test=test),
    )


def test_numbers_are_copied_and_temperatures_converted() -> None:
    snap, _ = ctx()

    assert snap["snapshot_at"] == "2026-12-07 10:00"
    assert snap["fleet"]["expected_loss_eur"] == 1234.56
    assert snap["fleet"]["open_recos_by_priority"]["P1"] == 1
    [m] = machine_records(snap)
    assert (m["air_c"], m["process_c"], m["delta_t_k"]) == (30.3, 38.5, 8.2)
    assert (m["rpm"], m["torque_nm"], m["wear_min"]) == (1310, 52.3, 140)
    assert m["p_fail_pct"] == 72
    assert (m["code"], m["criticality"], m["variant"]) == ("CNC-03", "A", "M")
    assert m["customer"] == "ACME"
    text = serialized(snap)
    for hidden in ("303.45", "311.65", "0.72", "overheat", "Mill"):
        assert hidden not in text


def test_recommendations_p1_first_with_rationale_and_factors() -> None:
    recos = [reco(1, "P3"), reco(2, "P1"), reco(3, "P2"), reco(4, "P1", benefit=99)]
    snap, sources = ctx(recommendations=recos)

    items = records(snap["recommendations"])
    # P1 first, within a priority the larger net benefit first
    assert [i["id"] for i in items] == [4, 2, 3, 1]
    assert [i["priority"] for i in items] == ["P1", "P1", "P2", "P3"]
    first = items[0]
    assert first["accepted"] is False
    assert first["rationale"] == "because 4"
    assert (first["risk_eur"], first["action_cost_eur"]) == (500.0, 50.0)
    assert first["net_benefit_eur"] == 99
    assert first["due_in_h"] == 4
    assert "recommendation 4" in sources


def test_size_is_bounded() -> None:
    recos = [reco(i) for i in range(1, 80)]
    wos = [work_order(i) for i in range(1, 60)] + [
        work_order(100 + i, "done") for i in range(20)
    ]
    snap, _ = ctx(recommendations=recos, work_orders=wos)

    assert len(snap["recommendations"]["rows"]) == MAX_RECOMMENDATIONS
    assert snap["recommendations"]["total"] == 79
    items = records(snap["work_orders"])
    assert len(items) == MAX_OPEN_WORK_ORDERS + MAX_RECENT_CLOSED_WORK_ORDERS
    assert sum(i["status"] == "done" for i in items) == MAX_RECENT_CLOSED_WORK_ORDERS
    assert snap["work_orders"]["open_total"] == 59


def test_empty_tables_have_no_columns() -> None:
    snap, sources = ctx()

    assert snap["recommendations"] == {"total": 0, "rows": []}
    assert snap["work_orders"] == {"open_total": 0, "rows": []}
    assert sources == ["fleet KPIs", "machines overview"]


def test_no_model_block_without_report() -> None:
    snap, sources = ctx()

    assert "model" not in snap
    assert not any(s.startswith("model ") for s in sources)


def test_focus_machine_and_sources() -> None:
    snap, sources = ctx(focus_machine=machine(detail=True))

    focus = snap["focus_machine"]
    assert focus["code"] == "CNC-03"
    assert focus["downtime_cost_eur_per_h"] == 400.0
    assert focus["air_c"] == 30.3
    assert sources[:2] == ["fleet KPIs", "machine CNC-03"]


def test_prompt_contains_snapshot_and_rules() -> None:
    snap, _ = ctx()

    prompt = build_system_prompt(snap)
    assert "Reply in Slovak if the user's last message is in Slovak" in prompt
    assert "otherwise in English" in prompt and "any other language" in prompt
    assert '"Recommendations"' in prompt and '"What-if simulator"' in prompt
    assert "CNC-03" in prompt and "read-only" in prompt
    assert "columns + rows" in prompt
    assert "overheat" not in prompt  # the simulator scenario stays hidden


def test_prompt_demands_plain_text() -> None:
    prompt = build_system_prompt(ctx()[0])

    assert "Plain text only" in prompt
    assert '"- " bullets' in prompt and "no bold" in prompt
    assert "no headings" in prompt and "no tables" in prompt


def test_prompt_defines_the_abbreviations() -> None:
    prompt = build_system_prompt(ctx()[0])

    for glossary in (
        "TWF = tool wear failure",
        "HDF = heat dissipation failure",
        "PWF = power failure",
        "OSF = overstrain failure",
        "RNF = random failure",
        "P1 most urgent",
        "criticality A/B/C, A most critical",
    ):
        assert glossary in prompt


def test_machine_points_to_its_primary_recommendation() -> None:
    snap, _ = ctx(recommendations=[reco(7)])

    [m] = machine_records(snap)
    assert m["primary_reco_id"] == 7
    [r] = records(snap["recommendations"])
    assert (r["id"], r["machine"]) == (7, "CNC-03")


def test_recommendation_rows_carry_mode_probability_and_downtime() -> None:
    snap, _ = ctx(recommendations=[reco(7, mode="OSF", p=0.881, downtime=1.5)])

    [r] = records(snap["recommendations"])
    assert (r["mode"], r["p_fail_pct"], r["downtime_h"]) == ("OSF", 88.1, 1.5)


def test_primary_recommendation_stays_past_the_cap() -> None:
    # 35 P1 recommendations outrank the machine's P4 primary one
    recos = [reco(i, "P1", machine_code="CNC-09") for i in range(1, 36)]
    primary = reco(99, "P4")
    snap, sources = ctx(
        machines=[machine(primary=(99, "Action", "P4"))],
        recommendations=[*recos, primary],
    )

    ids = [r["id"] for r in records(snap["recommendations"])]
    assert len(ids) == MAX_RECOMMENDATIONS + 1 and ids[-1] == 99
    assert machine_records(snap)[0]["primary_reco_id"] == 99
    assert "recommendation 99" in sources


def test_no_pointer_to_a_recommendation_that_is_not_given() -> None:
    snap, _ = ctx(machines=[machine(primary=(99, "Action", "P2"))])

    assert machine_records(snap)[0].get("primary_reco_id") is None


def test_model_block_keeps_dummy_baseline_next_to_accuracy() -> None:
    snap, sources = ctx(model_report=model_report())

    m = snap["model"]
    assert m["test"]["accuracy"] == 0.9855
    assert m["test"]["dummy_baseline_accuracy"] == 0.966
    assert m["threshold_pct"] == 19.0
    assert "model 2026-12-06T1258-rf" in sources


def engine_rationale(
    p: float, mode: str, risk: float, action: str, prio: str, hours: int
) -> str:
    """The rationale template of backend/app/services/prescriptive/engine.py."""
    return (
        f"Failure probability {p:.0%} (threshold 19%), most likely {mode}. "
        f"Expected loss without intervention: €{risk:,.0f}. "
        f"Recommended: {action.lower()}. "
        f"Priority {prio}: within {hours:g} h."
    )


ACTIONS = [
    "Increased monitoring and a check at the next downtime",
    "Tool (milling cutter) replacement",
    "Spindle drive and wiring diagnostics",
    "Cooling service (cleaning, fan, coolant)",
    "Tool (milling cutter) replacement",
    "Tool (milling cutter) replacement",
]
CUSTOMERS = [
    "Hornad Precision Parts s.r.o.",
    "Torysa Components a.s.",
    "Ondava Machining s.r.o.",
]
PROBABILITIES = [0.947, 0.881, 0.642, 0.413, 0.231, 0.062]
PRIORITIES = ["P1", "P1", "P2", "P2", "P3", "P3"]
MODES = ["HDF", "OSF", "PWF", "HDF", "TWF", "TWF"]
RISKS = [971.33, 1350.0, 1702.48, 492.6, 92.4, 64.8]
DEADLINES = [1, 1, 8, 8, 24, 24]
# Four rationales in the engine's own format; the last two follow the
# alternative and tool-life examples of SPEC §5.4, which state neither the
# mode nor the probability (hence the mode and p_fail_pct columns).
RATIONALES = [
    engine_rationale(
        PROBABILITIES[i], MODES[i], RISKS[i], ACTIONS[i], PRIORITIES[i], DEADLINES[i]
    )
    for i in range(4)
] + [
    "Alternative: tool (milling cutter) replacement (€183, 0.5 h downtime, "
    "net benefit €62) removes the wear risk before the next shift.",
    "The tool has run for 185 min, 15 min remain until the 200 min limit. "
    "Recommended: tool (milling cutter) replacement. Priority P3: within 24 h.",
]


def demo_fleet() -> dict[str, Any]:
    """6 machines with a reading, a prediction and a primary recommendation each,
    their 6 open recommendations, 3 open work orders and the model report."""
    priorities = PRIORITIES
    statuses = ["critical", "critical", "warning", "warning", "attention", "attention"]
    modes = MODES
    machines = [
        machine(
            i,
            customer=CUSTOMERS[(i - 1) // 2],
            criticality="ABC"[(i - 1) % 3],
            variant="LMH"[i % 3],
            status=statuses[i - 1],
            air_k=round(300.15 + i * 0.73, 2),
            process_k=round(309.85 + i * 0.61, 2),
            rpm=1300 + 97 * i,
            torque=round(31.4 + 5.3 * i, 1),
            wear=35 * i,
            p=PROBABILITIES[i - 1],
            primary=(100 + i, ACTIONS[i - 1], priorities[i - 1]),
        )
        for i in range(1, 7)
    ]
    recommendations = [
        reco(
            100 + i,
            priorities[i - 1],
            benefit=[-19.0, 957.25, 1128.4, 398.12, 61.5, 42.0][i - 1],
            machine_code=f"CNC-{i:02d}",
            action=ACTIONS[i - 1],
            rationale=RATIONALES[i - 1],
            mode=modes[i - 1],
            risk=RISKS[i - 1],
            cost=[19.0, 182.5, 450.0, 345.0, 182.5, 182.5][i - 1],
            hours=DEADLINES[i - 1],
            p=PROBABILITIES[i - 1],
            downtime=[0, 0.5, 2, 1.5, 0.5, 0.5][i - 1],
        )
        for i in range(1, 7)
    ]
    work_orders = [
        work_order(
            200 + i,
            ["new", "planned", "in_progress"][i],
            machine_code=f"CNC-0{i + 1}",
            action=ACTIONS[i + 1],
            technician=[None, "Peter Kováč", "Jana Horváthová"][i],
            planned=None if i == 0 else NOW + timedelta(hours=i),
            kind=["corrective", "preventive", "parameter_change"][i],
            priority=["P1", "P2", "P3"][i],
        )
        for i in range(3)
    ]
    return {
        "machines": machines,
        "recommendations": recommendations,
        "work_orders": work_orders,
        "model_report": model_report(),
    }


def test_snapshot_of_a_busy_demo_fleet_is_small() -> None:
    fleet = demo_fleet()
    snap, sources = ctx(**fleet)

    assert len(machine_records(snap)) == 6
    assert list(snap["machines"]["rows_by_customer"]) == CUSTOMERS
    assert len(snap["recommendations"]["rows"]) == 6
    assert len(snap["work_orders"]["rows"]) == 3
    assert "model" in snap
    # the engine's own template: 174-192 characters here, 192 on the demo DB
    assert all(len(r) >= 170 for r in RATIONALES[:4]), [len(r) for r in RATIONALES]
    assert len(sources) == 2 + 6 + 2
    size = len(serialized(snap))
    # measured 3,364 / 5,230 on 2026-12-07; ~10 % headroom
    assert size <= 3700, size
    prompt = build_system_prompt(snap)
    assert len(prompt) <= 5600, len(prompt)


def test_model_block_from_the_real_metrics() -> None:
    candidates = [
        Path(__file__).resolve().parents[3] / "ml" / "reports" / "metrics.json",
        get_settings().reports_dir / "metrics.json",
    ]
    path = next((p for p in candidates if p.is_file()), None)
    if path is None:
        pytest.skip("no metrics.json")
    metrics = json.loads(path.read_text(encoding="utf-8"))
    report = ModelsReport.model_validate({**metrics, "active_model": None})

    snap, sources = ctx(model_report=report)

    m = snap["model"]
    assert m["test"]["dummy_baseline_accuracy"] == report.dummy.test.accuracy
    assert m["test"]["f1"] == report.threshold.test.f1
    assert m["threshold_pct"] == round(report.threshold.value * 100, 1)
    text = serialized(snap)
    assert "pr_curve" not in text and "confusion" not in text
    assert f"model {report.winner.name}" in sources
