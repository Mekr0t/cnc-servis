"""Parameters of the prescriptive engine (SPEC §5.3, ⚙️ defaults).

Owned by the domain expert (DOM-02/DOM-04). Action prices and effectiveness are
in the action catalog (DB, seeded from app/seed/data.py), not here.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from app.ml.features import TOOL_LIFE_LIMIT_MIN


def _frozen(values: dict[str, float]) -> Mapping[str, float]:
    return MappingProxyType(values)


@dataclass(frozen=True)
class EngineConfig:
    labor_rate_eur_h: float = 45.0
    # Unplanned failure C_fail(m) = repair_eur[m] + downtime_h[m] * hourly cost.
    repair_eur: Mapping[str, float] = field(
        default_factory=lambda: _frozen(
            {"TWF": 250.0, "HDF": 600.0, "PWF": 1500.0, "OSF": 900.0}
        )
    )
    downtime_h: Mapping[str, float] = field(
        default_factory=lambda: _frozen(
            {"TWF": 1.0, "HDF": 4.0, "PWF": 8.0, "OSF": 3.0}
        )
    )
    min_net_benefit_eur: float = 50.0
    tool_life_limit_min: int = TOOL_LIFE_LIMIT_MIN
    max_recommendations: int = 3
    # Predictions without the need after which a proposed recommendation expires.
    # 36 misses = about 3 minutes at the simulator's 5 s tick (15 s with 3).
    expire_after_misses: int = 36
    # The failure signal must hold in this many consecutive predictions of the
    # machine before it drives a recommendation (applied at ingest, SPEC 5.4);
    # 3 = 15 s at the 5 s simulator tick.
    confirm_predictions: int = 3

    # Priority rules (SPEC §5.4, step 2).
    p1_probability: float = 0.8
    p1_probability_criticality_a: float = 0.5
    p2_probability: float = 0.5
    p2_tool_life_min: float = 10.0
    p3_tool_life_min: float = 30.0
    # Deadline per priority, hours from the prediction (P4 = no recommendation).
    deadline_hours: Mapping[str, float] = field(
        default_factory=lambda: _frozen({"P1": 1.0, "P2": 8.0, "P3": 72.0})
    )

    # A mode is "the most likely" only above this probability; below it the
    # cause is unknown (SPEC §5.6, S6).
    mode_signal_min: float = 0.05
    fallback_action: str = "MONITOR"
    # The tool-life rule (ADR 0003) recommends this catalog action.
    tool_life_action: str = "TOOL_REPLACE"

    # Machine context of POST /predict without machine_id (SPEC §3).
    default_criticality: str = "B"
    default_hourly_downtime_cost_eur: float = 150.0


DEFAULT_CONFIG = EngineConfig()
