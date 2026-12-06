"""API contract v1 (ARCH-05, SPEC §3): routes, schemas, validation, snapshot."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.openapi import SNAPSHOT, render

P = "/api/v1"

# Every endpoint of SPEC §3.
SPEC_ENDPOINTS: set[tuple[str, str]] = {
    ("get", "/health"),
    ("get", "/machines"),
    ("get", "/machines/{id}"),
    ("patch", "/machines/{id}"),
    ("post", "/machines/{id}/readings"),
    ("get", "/machines/{id}/readings"),
    ("get", "/machines/{id}/predictions"),
    ("post", "/machines/{id}/events"),
    ("post", "/predict"),
    ("get", "/recommendations"),
    ("post", "/recommendations/{id}/accept"),
    ("post", "/recommendations/{id}/reject"),
    ("get", "/work-orders"),
    ("post", "/work-orders"),
    ("patch", "/work-orders/{id}"),
    ("post", "/work-orders/{id}/complete"),
    ("get", "/actions"),
    ("get", "/technicians"),
    ("get", "/models"),
    ("get", "/analytics/fleet"),
    ("get", "/analytics/dataset"),
}

READING = {
    "air_temp_k": 302.1,
    "process_temp_k": 310.4,
    "rotational_speed_rpm": 1310,
    "torque_nm": 52.3,
    "tool_wear_min": 140,
}


@pytest.fixture(scope="module")
def openapi() -> dict[str, Any]:
    return app.openapi()


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


def _schema(openapi: dict[str, Any], name: str) -> dict[str, Any]:
    return openapi["components"]["schemas"][name]


def test_all_spec_endpoints_exist(openapi: dict[str, Any]) -> None:
    actual = {
        (method, path.removeprefix(P))
        for path, ops in openapi["paths"].items()
        for method in ops
    }
    assert actual == SPEC_ENDPOINTS


def test_every_endpoint_has_a_json_response_model(openapi: dict[str, Any]) -> None:
    for path, ops in openapi["paths"].items():
        for method, op in ops.items():
            ok = [c for c in op["responses"] if c.startswith("2")]
            assert ok, f"{method} {path}: no 2xx response"
            content = op["responses"][ok[0]].get("content", {})
            assert "application/json" in content, f"{method} {path}: no schema"


def test_snapshot_is_up_to_date(openapi: dict[str, Any]) -> None:
    assert SNAPSHOT.is_file(), "run: python -m app.openapi"
    assert SNAPSHOT.read_text(encoding="utf-8") == render(openapi), (
        "backend/openapi.json is out of date: run `python -m app.openapi` "
        "(a contract change needs the architect's and FE's approval)"
    )


# --- decisions of contract v1 (SPEC §3) ---


def test_mode_probabilities_have_fixed_keys(openapi: dict[str, Any]) -> None:
    s = _schema(openapi, "ModeProbabilities")
    assert sorted(s["required"]) == ["HDF", "OSF", "PWF", "TWF"]


def test_recommendations_carry_is_primary(openapi: dict[str, Any]) -> None:
    assert "is_primary" in _schema(openapi, "RecommendationOut")["required"]
    assert "is_primary" in _schema(openapi, "WhatIfRecommendation")["required"]


def test_fleet_kpis_use_expected_loss(openapi: dict[str, Any]) -> None:
    props = _schema(openapi, "FleetKpis")["properties"]
    assert "expected_loss_eur" in props
    assert "risk_eur" not in props


def test_factors_fields(openapi: dict[str, Any]) -> None:
    assert set(_schema(openapi, "Factors")["required"]) == {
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


def test_machine_list_carries_what_the_simulator_reads(openapi: dict[str, Any]) -> None:
    # SPEC §6: the simulator follows these fields of GET /machines.
    required = set(_schema(openapi, "MachineSummary")["required"])
    assert {"sim_scenario", "quality_variant", "tool_change_seq", "status"} <= required


def test_models_report_has_input_ranges(openapi: dict[str, Any]) -> None:
    assert "input_ranges" in _schema(openapi, "ModelsReport")["required"]


# --- stubs and validation ---


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("get", "/machines", None),
        ("get", "/machines/1", None),
        ("patch", "/machines/1", {"sim_scenario": "overheat"}),
        ("post", "/machines/1/readings", READING),
        ("get", "/machines/1/readings?limit=10", None),
        ("get", "/machines/1/predictions", None),
        ("post", "/predict", {**READING, "quality_variant": "M"}),
        ("get", "/recommendations?status=proposed&priority=P2", None),
        ("post", "/recommendations/1/accept", {}),
        ("post", "/recommendations/1/reject", {"note": "not now"}),
        ("get", "/work-orders", None),
        ("patch", "/work-orders/1", {"status": "in_progress"}),
        ("post", "/work-orders/1/complete", {"actual_cost_eur": 120}),
        ("get", "/actions", None),
        ("get", "/models", None),
        ("get", "/analytics/fleet", None),
    ],
)
def test_stub_returns_501(
    client: TestClient, method: str, path: str, body: dict[str, Any] | None
) -> None:
    r = client.request(method, P + path, json=body)
    assert r.status_code == 501, r.text
    assert r.json()["detail"].startswith("Not implemented yet (")


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        # what-if input outside the physical bounds
        ("post", "/predict", {**READING, "quality_variant": "M", "torque_nm": 500}),
        ("post", "/predict", {**READING, "quality_variant": "X"}),
        ("post", "/machines/1/readings", {**READING, "air_temp_k": 10}),
        # empty PATCH bodies
        ("patch", "/machines/1", {}),
        ("patch", "/work-orders/1", {}),
        # done only via .../complete
        ("patch", "/work-orders/1", {"status": "done"}),
        # rejection needs a rationale
        ("post", "/recommendations/1/reject", {"note": "   "}),
        ("post", "/recommendations/1/reject", {}),
        # negative cost
        ("post", "/work-orders/1/complete", {"actual_cost_eur": -1}),
        # limit is capped
        ("get", "/machines/1/readings?limit=1001", None),
        ("get", "/recommendations?status=unknown", None),
    ],
)
def test_invalid_input_returns_422(
    client: TestClient, method: str, path: str, body: dict[str, Any] | None
) -> None:
    r = client.request(method, P + path, json=body)
    assert r.status_code == 422, r.text
