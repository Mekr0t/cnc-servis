"""Unit tests for app.sim.generator (SPEC section 6)."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from app.ml.features import TOOL_LIFE_LIMIT_MIN, derive
from app.sim.generator import (
    HDF_DELTA_T_MAX_K,
    HDF_SPEED_MAX_RPM,
    PWF_POWER_MAX_W,
    PWF_POWER_MIN_W,
    SCENARIOS,
    VARIANTS,
    MachineState,
    draw_twf_limit,
    failure_modes,
    initial_state,
    reset_tool,
    step,
)

SEED = 42
READING_KEYS = {
    "quality_variant",
    "air_temp_k",
    "process_temp_k",
    "rotational_speed_rpm",
    "torque_nm",
    "tool_wear_min",
    "source",
}
AI4I_CSV = Path(__file__).resolve().parents[3] / "data" / "raw" / "ai4i2020.csv"


def run(
    scenario: str,
    cycles: int,
    seed: int = SEED,
    variant: str = "M",
    state: MachineState | None = None,
    wear_scale: float = 1.0,
) -> tuple[MachineState, list[dict[str, Any]]]:
    rng = np.random.default_rng(seed)
    if state is None:
        state = initial_state(variant, rng)
    readings = []
    for _ in range(cycles):
        state, reading = step(state, scenario, variant, rng, wear_scale=wear_scale)
        readings.append(reading)
    return state, readings


def steady_state(
    seed: int, variant: str = "M"
) -> tuple[MachineState, np.random.Generator]:
    rng = np.random.default_rng(seed)
    state = initial_state(variant, rng)
    for _ in range(50):
        state, _ = step(state, "normal", variant, rng)
    return state, rng


def frame(readings: list[dict[str, Any]]) -> pd.DataFrame:
    df = pd.DataFrame(readings)
    derived = pd.DataFrame([derive(r) for r in readings])
    return pd.concat([df, derived], axis=1)


def normal_fleet(machines: int = 6, cycles: int = 5000) -> pd.DataFrame:
    frames = [
        frame(run("normal", cycles, seed=SEED + m, variant=VARIANTS[m % 3])[1])
        for m in range(machines)
    ]
    return pd.concat(frames, ignore_index=True)


@pytest.fixture(scope="module")
def normal_df() -> pd.DataFrame:
    return normal_fleet()


@pytest.fixture(scope="module")
def ai4i() -> pd.DataFrame:
    if not AI4I_CSV.is_file():
        pytest.skip(f"AI4I dataset not found at {AI4I_CSV} (data/ is not mounted)")
    return pd.read_csv(AI4I_CSV, encoding="utf-8-sig")


def test_reading_has_exact_keys_and_types() -> None:
    _, readings = run("normal", 5)
    for r in readings:
        assert set(r) == READING_KEYS
        assert r["source"] == "simulator"
        assert r["quality_variant"] == "M"
        assert isinstance(r["rotational_speed_rpm"], int)
        assert isinstance(r["tool_wear_min"], int)
        assert round(r["air_temp_k"], 1) == r["air_temp_k"]
        assert round(r["torque_nm"], 1) == r["torque_nm"]


def test_normal_ranges_are_plausible(normal_df: pd.DataFrame) -> None:
    assert np.isfinite(normal_df.select_dtypes("number").to_numpy()).all()
    assert (normal_df["torque_nm"] >= 3.0).all()
    assert (normal_df["rotational_speed_rpm"] > 0).all()
    assert normal_df["air_temp_k"].between(290, 310).all()


def test_wear_non_decreasing_between_tool_changes() -> None:
    rng = np.random.default_rng(SEED)
    state = initial_state("H", rng)
    previous = -1
    for i in range(200):
        if i == 100:
            state = reset_tool(state)
            previous = -1
        state, reading = step(state, "normal", "H", rng)
        assert reading["tool_wear_min"] >= previous
        previous = reading["tool_wear_min"]


def test_normal_statistics_close_to_ai4i(
    normal_df: pd.DataFrame, ai4i: pd.DataFrame
) -> None:
    real_delta = ai4i["Process temperature [K]"] - ai4i["Air temperature [K]"]
    # AR(1) with phi 0.995 mixes slowly, so the air mean of 6 machines is loose.
    assert normal_df["air_temp_k"].mean() == pytest.approx(
        ai4i["Air temperature [K]"].mean(), abs=0.5
    )
    assert normal_df["process_temp_k"].mean() == pytest.approx(
        ai4i["Process temperature [K]"].mean(), abs=0.5
    )
    assert normal_df["rotational_speed_rpm"].mean() == pytest.approx(
        ai4i["Rotational speed [rpm]"].mean(), abs=30
    )
    assert normal_df["torque_nm"].mean() == pytest.approx(
        ai4i["Torque [Nm]"].mean(), abs=2
    )
    assert normal_df["delta_t_k"].mean() == pytest.approx(real_delta.mean(), abs=0.3)
    assert normal_df["delta_t_k"].std() == pytest.approx(real_delta.std(), abs=0.3)
    assert normal_df["rotational_speed_rpm"].std() == pytest.approx(
        ai4i["Rotational speed [rpm]"].std(), rel=0.1
    )
    assert normal_df["torque_nm"].std() == pytest.approx(
        ai4i["Torque [Nm]"].std(), rel=0.1
    )
    corr = normal_df["rotational_speed_rpm"].corr(normal_df["torque_nm"])
    assert -0.95 < corr < -0.80


def mean_over_seeds(scenario: str, column: str) -> float:
    values = []
    for seed in range(10):
        state, rng = steady_state(seed)
        rows = []
        for _ in range(40):
            state, reading = step(state, scenario, "M", rng)
            rows.append(reading)
        values.append(frame(rows).iloc[20:][column].mean())
    return float(np.mean(values))


def test_overheat_lowers_delta_t_and_speed() -> None:
    assert (
        mean_over_seeds("overheat", "delta_t_k")
        < mean_over_seeds("normal", "delta_t_k") - 1.0
    )
    assert (
        mean_over_seeds("overheat", "rotational_speed_rpm")
        < mean_over_seeds("normal", "rotational_speed_rpm") - 100
    )
    assert (
        mean_over_seeds("overheat", "air_temp_k")
        > mean_over_seeds("normal", "air_temp_k") + 2
    )


def test_overload_raises_torque_and_strain() -> None:
    assert (
        mean_over_seeds("overload", "torque_nm")
        > mean_over_seeds("normal", "torque_nm") + 10
    )
    assert mean_over_seeds("overload", "strain_min_nm") > mean_over_seeds(
        "normal", "strain_min_nm"
    )


def test_power_scenario_leaves_the_normal_power_band() -> None:
    seen_high = seen_low = False
    for seed in range(12):
        state, rng = steady_state(seed)
        for _ in range(30):
            state, reading = step(state, "power", "M", rng)
        power = derive(reading)["power_w"]
        assert not PWF_POWER_MIN_W <= power <= PWF_POWER_MAX_W
        seen_high |= power > PWF_POWER_MAX_W
        seen_low |= power < PWF_POWER_MIN_W
    assert seen_high and seen_low


def test_wear_scenario_grows_wear_ten_times_faster() -> None:
    _, normal = run("normal", 20, variant="L")
    _, worn = run("wear", 20, variant="L")
    assert worn[-1]["tool_wear_min"] - worn[0]["tool_wear_min"] == pytest.approx(
        10 * (normal[-1]["tool_wear_min"] - normal[0]["tool_wear_min"]), abs=2
    )


def test_wear_scale_parameter_scales_wear() -> None:
    _, base = run("normal", 10, variant="H", wear_scale=1.0)
    _, scaled = run("normal", 10, variant="H", wear_scale=4.0)
    assert scaled[-1]["tool_wear_min"] - scaled[0]["tool_wear_min"] == 4 * (
        base[-1]["tool_wear_min"] - base[0]["tool_wear_min"]
    )


@pytest.mark.parametrize("seed", range(20))
def test_overheat_meets_hdf_within_20_cycles(seed: int) -> None:
    state, rng = steady_state(seed)
    for _ in range(20):
        state, reading = step(state, "overheat", "M", rng)
        d = derive(reading)
        if (
            d["delta_t_k"] < HDF_DELTA_T_MAX_K
            and reading["rotational_speed_rpm"] < HDF_SPEED_MAX_RPM
        ):
            return
    pytest.fail("overheat did not reach the HDF condition within 20 cycles")


def test_overheat_is_gradual() -> None:
    state, rng = steady_state(SEED)
    _, first = step(state, "overheat", "M", rng)
    # One cycle in, the air temperature has not jumped to its target yet.
    assert first["air_temp_k"] < 303.0


def test_relaxes_back_to_normal() -> None:
    state, rng = steady_state(SEED)
    for _ in range(30):
        state, _ = step(state, "overheat", "M", rng)
    assert state.intensity[0] > 0.99
    rows = []
    for _ in range(40):
        state, reading = step(state, "normal", "M", rng)
        rows.append(reading)
    assert max(state.intensity) < 1e-3
    tail = frame(rows[-10:])
    # Air has an AR(1) memory of the +3.5 K shift only through the intensity,
    # so the delta T is back to its normal regime.
    assert tail["delta_t_k"].mean() > 9.0


def test_determinism_same_seed_same_sequence() -> None:
    assert run("overload", 50, seed=7)[1] == run("overload", 50, seed=7)[1]
    assert run("normal", 50, seed=7)[1] != run("normal", 50, seed=8)[1]


def test_reset_tool_sets_wear_to_zero() -> None:
    state, _ = steady_state(SEED)
    assert state.tool_wear_min > 0
    assert reset_tool(state).tool_wear_min == 0.0
    _, reading = step(reset_tool(state), "normal", "L", np.random.default_rng(1))
    assert reading["tool_wear_min"] == 2


def test_unknown_scenario_or_variant_rejected() -> None:
    state, rng = steady_state(SEED)
    with pytest.raises(ValueError):
        step(state, "meltdown", "M", rng)
    with pytest.raises(ValueError):
        step(state, "normal", "X", rng)
    assert set(SCENARIOS) == {"normal", "overheat", "overload", "power", "wear"}


def reading_of(**kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "quality_variant": "M",
        "air_temp_k": 300.0,
        "process_temp_k": 310.0,
        "rotational_speed_rpm": 1500,
        "torque_nm": 40.0,
        "tool_wear_min": 50,
        "source": "simulator",
    }
    return base | kw


def test_failure_modes_hand_made_readings() -> None:
    assert failure_modes(reading_of(), 220) == set()
    assert failure_modes(
        reading_of(process_temp_k=308.0, rotational_speed_rpm=1300), 220
    ) == {"HDF"}
    # Cold delta T alone, or slow speed alone, is not an HDF.
    assert failure_modes(reading_of(process_temp_k=308.0), 220) == set()
    assert failure_modes(reading_of(rotational_speed_rpm=1300), 220) == set()
    assert failure_modes(
        reading_of(torque_nm=70.0, rotational_speed_rpm=1450), 220
    ) == {"PWF"}
    assert failure_modes(reading_of(torque_nm=10.0), 220) == {"PWF"}
    # Strain 60 * 210 = 12,600: above the L limit (11,000), below H (13,000).
    strained = reading_of(torque_nm=60.0, tool_wear_min=210, rotational_speed_rpm=1300)
    assert failure_modes(strained | {"quality_variant": "L"}, 230) == {"OSF"}
    assert failure_modes(strained | {"quality_variant": "H"}, 230) == set()
    assert failure_modes(reading_of(tool_wear_min=TOOL_LIFE_LIMIT_MIN), 200) == {"TWF"}
    assert failure_modes(reading_of(tool_wear_min=TOOL_LIFE_LIMIT_MIN), 230) == set()


def test_draw_twf_limit_in_range() -> None:
    rng = np.random.default_rng(SEED)
    limits = {draw_twf_limit(rng) for _ in range(500)}
    assert min(limits) >= TOOL_LIFE_LIMIT_MIN
    assert max(limits) <= 240
    assert all(math.isfinite(x) for x in limits)
