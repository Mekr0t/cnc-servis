"""Simulator runner (ARCH-08, SPEC §6): a REST client driven by a fake API."""

from __future__ import annotations

import json
from typing import Any

import httpx
import numpy as np
import pytest

from app.sim.runner import READING_KEYS, Fleet, Runner, SimSettings


def _machine(mid: int, **overrides: Any) -> dict[str, Any]:
    return {
        "id": mid,
        "code": f"CNC-0{mid}",
        "quality_variant": "M",
        "sim_scenario": "normal",
        "tool_change_seq": 0,
        "status": "ok",
        **overrides,
    }


class FakeApi:
    """Records requests; GET /machines returns ``machines``."""

    def __init__(self, machines: list[dict[str, Any]], *, down: bool = False) -> None:
        self.machines = machines
        self.down = down
        self.event_status = 201
        self.readings: list[tuple[int, dict[str, Any]]] = []
        self.events: list[tuple[int, dict[str, Any]]] = []
        self.machine_gets = 0

    def handler(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("connection refused", request=request)
        path = request.url.path.removeprefix("/api/v1")
        if request.method == "GET" and path == "/machines":
            self.machine_gets += 1
            return httpx.Response(200, json=self.machines)
        mid = int(path.split("/")[2])
        body = json.loads(request.content)
        if path.endswith("/readings"):
            self.readings.append((mid, body))
            return httpx.Response(201, json={})
        if path.endswith("/events"):
            self.events.append((mid, body))
            if self.event_status == 201:  # the API puts the machine offline
                for m in self.machines:
                    if m["id"] == mid:
                        m["status"] = "offline"
            return httpx.Response(self.event_status, json={"detail": "x"})
        return httpx.Response(404)


def _runner(api: FakeApi, **settings: Any) -> tuple[Runner, list[float]]:
    sleeps: list[float] = []
    client = httpx.Client(
        transport=httpx.MockTransport(api.handler), base_url="http://api/api/v1"
    )
    runner = Runner(
        SimSettings(sim_seed=42, **settings),
        client,
        sleep=sleeps.append,
        clock=lambda: 0.0,
    )
    return runner, sleeps


def test_each_cycle_posts_one_reading_per_machine() -> None:
    api = FakeApi([_machine(i) for i in range(1, 7)])
    runner, sleeps = _runner(api, sim_tick_seconds=5)

    runner.run(cycles=3)

    assert len(api.readings) == 18
    assert sorted({mid for mid, _ in api.readings}) == [1, 2, 3, 4, 5, 6]
    assert all(set(body) == set(READING_KEYS) for _, body in api.readings)
    assert sleeps == [5, 5, 5]


def test_machines_are_refreshed_every_n_cycles() -> None:
    api = FakeApi([_machine(1)])
    runner, _ = _runner(api, sim_refresh_cycles=5)

    runner.run(cycles=11)

    assert api.machine_gets == 3  # cycles 0, 5 and 10


def test_a_scenario_change_applies_after_the_next_refresh() -> None:
    api = FakeApi([_machine(1)])
    runner, _ = _runner(api, sim_refresh_cycles=2)
    runner.run(cycles=1)

    api.machines = [_machine(1, sim_scenario="overheat")]
    runner.run(cycles=2)

    assert runner.fleet.machines[1].scenario == "overheat"


def test_back_to_normal_recovers_at_once() -> None:
    api = FakeApi([_machine(1, sim_scenario="overheat")])
    runner, _ = _runner(api)
    runner.run(cycles=20)
    assert max(runner.fleet.machines[1].state.intensity) > 0.5

    api.machines = [_machine(1, sim_scenario="normal")]
    runner.run(cycles=1)

    # The cycle's step moves intensities only towards 0, from 0 they stay 0.
    assert max(runner.fleet.machines[1].state.intensity) == 0.0


def test_a_tool_change_resets_the_wear() -> None:
    api = FakeApi([_machine(1)])
    runner, _ = _runner(api, sim_refresh_cycles=1, sim_wear_scale=10)
    runner.run(cycles=5)
    worn = api.readings[-1][1]["tool_wear_min"]

    api.machines = [_machine(1, tool_change_seq=1)]
    runner.run(cycles=1)

    assert api.readings[-1][1]["tool_wear_min"] < worn
    assert api.readings[-1][1]["tool_wear_min"] <= 30  # 0 + one cycle of wear


def test_an_offline_machine_sends_nothing() -> None:
    api = FakeApi([_machine(1), _machine(2, status="offline")])
    runner, _ = _runner(api)

    runner.run(cycles=2)

    assert {mid for mid, _ in api.readings} == {1}


def test_the_runner_survives_an_api_outage_with_backoff() -> None:
    api = FakeApi([_machine(1)], down=True)
    runner, sleeps = _runner(api, sim_tick_seconds=5)

    runner.run(cycles=4)
    assert sleeps == [5, 10, 20, 30]
    assert api.readings == []

    api.down = False
    runner.run(cycles=1)
    assert len(api.readings) == 1


def test_simulated_failures_post_an_event_and_stop_the_machine() -> None:
    # Overload with a fully worn tool breaks the OSF/TWF rules quickly.
    api = FakeApi([_machine(1, sim_scenario="overload")])
    runner, _ = _runner(
        api, sim_failures=True, sim_wear_scale=40, sim_failure_after_cycles=3
    )

    runner.run(cycles=60)

    assert len(api.events) == 1
    assert api.events[0][1]["mode"] in {"PWF", "OSF", "HDF", "TWF"}
    assert runner.fleet.machines[1].offline


def test_without_the_events_endpoint_failures_are_skipped_quietly() -> None:
    api = FakeApi([_machine(1, sim_scenario="overload")])
    api.event_status = 501
    runner, _ = _runner(
        api, sim_failures=True, sim_wear_scale=40, sim_failure_after_cycles=3
    )

    runner.run(cycles=60)

    assert len(api.events) == 1  # tried once, then stopped trying
    assert not runner.fleet.machines[1].offline


def test_fleet_drops_machines_the_api_no_longer_reports() -> None:
    fleet = Fleet(np.random.default_rng(1))
    fleet.sync([_machine(1), _machine(2)])

    fleet.sync([_machine(2)])

    assert set(fleet.machines) == {2}


@pytest.mark.parametrize("variant", ["L", "M", "H"])
def test_readings_pass_the_ingest_bounds(variant: str) -> None:
    api = FakeApi([_machine(1, quality_variant=variant)])
    runner, _ = _runner(api)

    runner.run(cycles=50)

    for _, r in api.readings:
        assert 270 <= r["air_temp_k"] <= 330
        assert 280 <= r["process_temp_k"] <= 340
        assert 500 <= r["rotational_speed_rpm"] <= 5000
        assert 0 <= r["torque_nm"] <= 200
        assert 0 <= r["tool_wear_min"] <= 500


def test_normal_operation_never_fails() -> None:
    api = FakeApi([_machine(i) for i in range(1, 7)])
    runner, _ = _runner(api, sim_failures=True, sim_failure_after_cycles=1)

    runner.run(cycles=200)  # ~3 % of normal readings break a rule

    assert api.events == []


def test_a_failure_needs_the_rule_to_hold_for_n_cycles() -> None:
    api = FakeApi([_machine(1, sim_scenario="overheat")])
    runner, _ = _runner(api, sim_failures=True, sim_failure_after_cycles=24)

    runner.run(cycles=20)
    assert api.events == []

    runner.run(cycles=40)
    assert [body["mode"] for _, body in api.events] == ["HDF"]
