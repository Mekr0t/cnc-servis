"""Telemetry generator for the fleet simulator (SPEC section 6).

Pure logic: no HTTP, no database, no environment, no clock and no global RNG.
All randomness comes from an injected ``numpy.random.Generator``; the runner owns
the loop, the timestamps and the configuration (for example ``wear_scale``).

Normal mode reproduces the AI4I 2020 statistics (checked by
``ml/src/sim_check.py``). Scenarios move the machine gradually towards a target
regime: every scenario has an intensity in [0, 1] that ramps up while the
scenario is active and relaxes back to zero otherwise.

The AI4I failure rules in :func:`failure_modes` are used only here, for
simulated failures. They must never be imported from ``app/ml`` (leakage rule).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np

from app.ml.features import TOOL_LIFE_LIMIT_MIN, derive

SCENARIOS: tuple[str, ...] = ("normal", "overheat", "overload", "power", "wear")
# Scenarios that move the state gradually (the wear scenario only scales wear).
BLENDED_SCENARIOS: tuple[str, ...] = ("overheat", "overload", "power")
VARIANTS: tuple[str, ...] = ("L", "M", "H")
SOURCE = "simulator"

# AI4I failure rules (used for simulated failures only).
HDF_DELTA_T_MAX_K = 8.6
HDF_SPEED_MAX_RPM = 1380
PWF_POWER_MIN_W = 3500.0
PWF_POWER_MAX_W = 9000.0
OSF_STRAIN_LIMIT_MIN_NM: dict[str, float] = {"L": 11000.0, "M": 12000.0, "H": 13000.0}
# Per-tool random tool-wear failure limit, drawn by the caller (min).
TWF_LIMIT_RANGE_MIN: tuple[int, int] = (TOOL_LIFE_LIMIT_MIN, 240)

_MIN_TORQUE_NM = 3.0
_ROUND_TEMP_DECIMALS = 1
_ROUND_TORQUE_DECIMALS = 1
_POWER_HIGH_PROBABILITY = 0.5


@dataclass(frozen=True)
class Target:
    """Target regime of a scenario at full intensity (SPEC section 6 table)."""

    air_shift_k: float = 0.0
    delta_t_k: float | None = None  # mean process - air temperature
    offset_scale: float = 1.0  # shrinks the delta-T fluctuation
    torque_mean_nm: float | None = None
    torque_sd_nm: float | None = None
    speed_mean_rpm: float | None = None  # None: speed follows torque
    speed_sd_rpm: float | None = None


@dataclass(frozen=True)
class GeneratorParams:
    """Generator parameters; defaults follow SPEC section 6 and sim_check.json."""

    air_mean_k: float = 300.0
    air_phi: float = 0.995
    air_noise_sd_k: float = 0.2
    delta_t_mean_k: float = 10.0
    offset_sd_k: float = 1.0  # total sd of the delta-T fluctuation
    offset_phi: float = 0.95
    # delta-T fluctuation = coupling * air deviation + independent AR(1) part.
    # Negative: warmer air gives a smaller delta T, as in AI4I (process sd 1.5 K).
    offset_air_coupling: float = -0.35
    torque_mean_nm: float = 40.0
    torque_sd_nm: float = 10.0
    speed_base_rpm: float = 1540.0
    speed_torque_slope: float = -16.0  # rpm per Nm around torque_mean_nm
    speed_noise_sd_rpm: float = 80.0
    wear_per_cycle_min: Mapping[str, float] = field(
        default_factory=lambda: {"L": 2.0, "M": 3.0, "H": 5.0}
    )
    start_wear_max_min: float = 150.0
    blend_rate: float = 0.3  # share of the remaining gap closed per cycle
    wear_scenario_factor: float = 10.0
    # Power scenario branches: torque ~ 70 Nm at ~1,450 rpm (> 9,000 W) or 10 Nm.
    power_high: Target = Target(
        torque_mean_nm=70.0,
        torque_sd_nm=3.0,
        speed_mean_rpm=1450.0,
        speed_sd_rpm=40.0,
    )
    power_low: Target = Target(
        torque_mean_nm=10.0,
        torque_sd_nm=2.0,
        speed_mean_rpm=1500.0,
        speed_sd_rpm=40.0,
    )
    overheat: Target = Target(
        air_shift_k=3.5,
        delta_t_k=8.0,
        offset_scale=0.25,
        speed_mean_rpm=1300.0,
        speed_sd_rpm=50.0,
    )
    overload: Target = Target(torque_mean_nm=60.0, torque_sd_nm=5.0)


DEFAULT_PARAMS = GeneratorParams()


@dataclass(frozen=True)
class MachineState:
    """Hidden state of one machine between cycles."""

    air_dev_k: float  # air temperature deviation from air_mean_k
    offset_ind_k: float  # independent AR(1) part of the delta-T fluctuation
    tool_wear_min: float
    # Intensities in BLENDED_SCENARIOS order.
    intensity: tuple[float, ...] = (0.0,) * len(BLENDED_SCENARIOS)
    power_high: bool = True  # branch of the power scenario


def _ar_sd(noise_sd: float, phi: float) -> float:
    """Stationary standard deviation of an AR(1) process."""
    return noise_sd / math.sqrt(1.0 - phi**2)


def _independent_offset_sd(p: GeneratorParams) -> float:
    """Stationary sd of the part of the delta-T fluctuation independent of air."""
    air_sd = _ar_sd(p.air_noise_sd_k, p.air_phi)
    return math.sqrt(p.offset_sd_k**2 - (p.offset_air_coupling * air_sd) ** 2)


def initial_state(
    variant: str,
    rng: np.random.Generator,
    params: GeneratorParams = DEFAULT_PARAMS,
) -> MachineState:
    """Draw a stationary start state with random wear so machines are desynchronized."""
    if variant not in VARIANTS:
        raise ValueError(f"unknown quality variant: {variant!r}")
    return MachineState(
        air_dev_k=float(rng.normal(0.0, _ar_sd(params.air_noise_sd_k, params.air_phi))),
        offset_ind_k=float(rng.normal(0.0, _independent_offset_sd(params))),
        tool_wear_min=float(rng.uniform(0.0, params.start_wear_max_min)),
    )


def reset_tool(state: MachineState) -> MachineState:
    """Tool change: wear goes back to 0."""
    return replace(state, tool_wear_min=0.0)


def _next_intensity(
    intensity: tuple[float, ...], scenario: str, rate: float
) -> tuple[float, ...]:
    return tuple(
        w + ((1.0 if name == scenario else 0.0) - w) * rate
        for name, w in zip(BLENDED_SCENARIOS, intensity, strict=True)
    )


def step(
    state: MachineState,
    scenario: str,
    variant: str,
    rng: np.random.Generator,
    params: GeneratorParams = DEFAULT_PARAMS,
    wear_scale: float = 1.0,
) -> tuple[MachineState, dict[str, Any]]:
    """Advance one cycle and return the next state and the reading values.

    The reading has exactly the ``sensor_readings`` value keys (SPEC section 2).
    """
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario: {scenario!r}")
    if variant not in VARIANTS:
        raise ValueError(f"unknown quality variant: {variant!r}")

    power_high = state.power_high
    if scenario == "power" and max(state.intensity) == 0.0:
        power_high = bool(rng.random() < _POWER_HIGH_PROBABILITY)
    intensity = _next_intensity(state.intensity, scenario, params.blend_rate)
    targets = [
        params.overheat,
        params.overload,
        params.power_high if power_high else params.power_low,
    ]
    weighted = list(zip(intensity, targets, strict=True))

    # Air and delta T: AR(1) processes plus the scenario shifts.
    air_dev = params.air_phi * state.air_dev_k + rng.normal(0.0, params.air_noise_sd_k)
    ind_noise = _independent_offset_sd(params) * math.sqrt(1.0 - params.offset_phi**2)
    offset_ind = params.offset_phi * state.offset_ind_k + rng.normal(0.0, ind_noise)
    offset = params.offset_air_coupling * air_dev + offset_ind
    air_shift = sum(w * t.air_shift_k for w, t in weighted)
    offset_scale = 1.0 + sum(w * (t.offset_scale - 1.0) for w, t in weighted)
    delta_mean = params.delta_t_mean_k + sum(
        w * (t.delta_t_k - params.delta_t_mean_k)
        for w, t in weighted
        if t.delta_t_k is not None
    )
    air = params.air_mean_k + air_dev + air_shift
    process = air + delta_mean + offset_scale * offset

    # Torque: normal N(mean, sd) blended towards the scenario regimes.
    torque_mean = params.torque_mean_nm + sum(
        w * (t.torque_mean_nm - params.torque_mean_nm)
        for w, t in weighted
        if t.torque_mean_nm is not None
    )
    torque_sd = params.torque_sd_nm + sum(
        w * (t.torque_sd_nm - params.torque_sd_nm)
        for w, t in weighted
        if t.torque_sd_nm is not None
    )
    torque = max(_MIN_TORQUE_NM, float(rng.normal(torque_mean, torque_sd)))
    torque = round(torque, _ROUND_TORQUE_DECIMALS)

    # Speed follows torque, unless a scenario pins it to an explicit target.
    coupled = params.speed_base_rpm + params.speed_torque_slope * (
        torque - params.torque_mean_nm
    )
    speed_mean = coupled + sum(
        w * (t.speed_mean_rpm - coupled)
        for w, t in weighted
        if t.speed_mean_rpm is not None
    )
    speed_sd = params.speed_noise_sd_rpm + sum(
        w * (t.speed_sd_rpm - params.speed_noise_sd_rpm)
        for w, t in weighted
        if t.speed_sd_rpm is not None
    )
    speed = max(1, round(float(rng.normal(speed_mean, speed_sd))))

    # Tool wear grows by a variant specific amount; the wear scenario speeds it up.
    factor = params.wear_scenario_factor if scenario == "wear" else 1.0
    wear = (
        state.tool_wear_min + params.wear_per_cycle_min[variant] * wear_scale * factor
    )

    reading: dict[str, Any] = {
        "quality_variant": variant,
        "air_temp_k": round(air, _ROUND_TEMP_DECIMALS),
        "process_temp_k": round(process, _ROUND_TEMP_DECIMALS),
        "rotational_speed_rpm": int(speed),
        "torque_nm": torque,
        "tool_wear_min": round(wear),
        "source": SOURCE,
    }
    next_state = MachineState(
        air_dev_k=float(air_dev),
        offset_ind_k=float(offset_ind),
        tool_wear_min=wear,
        intensity=intensity,
        power_high=power_high,
    )
    return next_state, reading


def draw_twf_limit(rng: np.random.Generator) -> int:
    """Random tool-wear failure limit (min) for a new tool, 200-240 as in AI4I."""
    low, high = TWF_LIMIT_RANGE_MIN
    return int(rng.integers(low, high + 1))


def failure_modes(reading: Mapping[str, Any], twf_limit_min: float) -> set[str]:
    """AI4I failure rules applied to a reading (HDF, PWF, OSF, TWF).

    Args:
        reading: A reading dict as returned by :func:`step`.
        twf_limit_min: The tool's random wear limit, drawn by the caller per tool.
    """
    derived = derive(reading)
    modes: set[str] = set()
    if (
        derived["delta_t_k"] < HDF_DELTA_T_MAX_K
        and reading["rotational_speed_rpm"] < HDF_SPEED_MAX_RPM
    ):
        modes.add("HDF")
    if not PWF_POWER_MIN_W <= derived["power_w"] <= PWF_POWER_MAX_W:
        modes.add("PWF")
    if derived["strain_min_nm"] > OSF_STRAIN_LIMIT_MIN_NM[reading["quality_variant"]]:
        modes.add("OSF")
    if reading["tool_wear_min"] >= twf_limit_min:
        modes.add("TWF")
    return modes
