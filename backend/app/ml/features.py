"""Feature computation shared by training and the API (SPEC section 4.2).

This module is the single place where model features are computed. Training
(``ml/src/train.py``) calls :func:`build_features` on the cleaned dataset, and
the API calls :func:`derive` for one reading. Both use the same formula helpers
below, so the two paths cannot diverge.

Values are returned unrounded; consumers round for display.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any, TypeVar

import numpy as np
import pandas as pd

FEATURES_RAW: list[str] = [
    "variant_code",
    "air_temp_k",
    "process_temp_k",
    "rotational_speed_rpm",
    "torque_nm",
    "tool_wear_min",
]
FEATURES_DERIVED: list[str] = [
    "delta_t_k",  # process_temp_k - air_temp_k
    "power_w",  # torque_nm * rotational_speed_rpm * 2*pi / 60
    "strain_min_nm",  # tool_wear_min * torque_nm
]
FEATURES: list[str] = FEATURES_RAW + FEATURES_DERIVED

# Quality variant -> integer code used as a model feature (SPEC section 4.2).
VARIANT_CODES: dict[str, int] = {"L": 0, "M": 1, "H": 2}

# The single definition of the tool life limit (SPEC section 5.3). The
# prescriptive config must import it from here rather than repeat the number.
TOOL_LIFE_LIMIT_MIN: int = 200

# Columns that must never enter the binary model: failure flags and the
# failure-mode labels (SPEC section 4.1, leakage rule in CLAUDE.md).
LEAKAGE_COLUMNS: list[str] = ["failure", "twf", "hdf", "pwf", "osf", "rnf"]

# Cleaned input columns required by build_features.
_INPUT_RAW_COLUMNS: list[str] = ["quality_variant", *FEATURES_RAW[1:]]

# Numeric raw inputs required by derive (quality_variant is not needed there).
_DERIVE_INPUT_COLUMNS: list[str] = FEATURES_RAW[1:]

_Num = TypeVar("_Num", float, np.ndarray, pd.Series)


def _delta_t(air_temp_k: _Num, process_temp_k: _Num) -> _Num:
    """Temperature difference between process and air, in K."""
    return process_temp_k - air_temp_k


def _power(torque_nm: _Num, rotational_speed_rpm: _Num) -> _Num:
    """Mechanical power in W from torque (N m) and speed (rpm)."""
    return torque_nm * rotational_speed_rpm * (2 * math.pi / 60)


def _strain(tool_wear_min: _Num, torque_nm: _Num) -> _Num:
    """Tool strain proxy: wear (min) times torque (N m)."""
    return tool_wear_min * torque_nm


def _tool_life_remaining(tool_wear_min: _Num) -> _Num:
    """Remaining tool life in min. May be negative when wear exceeds the limit.

    The value is intentionally not clipped at zero: a negative value means the
    tool is past the TOOL_LIFE_LIMIT_MIN reference and the magnitude is information.
    """
    return TOOL_LIFE_LIMIT_MIN - tool_wear_min


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Build the model feature matrix from cleaned data.

    Args:
        df: Cleaned dataset with the columns produced by ``ml/src/clean.py``
            (``quality_variant``, ``air_temp_k``, ``process_temp_k``,
            ``rotational_speed_rpm``, ``torque_nm``, ``tool_wear_min``). Label
            columns, if present, are ignored. The input is not modified.

    Returns:
        A new DataFrame with exactly the columns ``FEATURES``, in that order,
        and the same index as ``df``.

    Raises:
        ValueError: If a required column is missing or ``quality_variant``
            contains a value outside ``VARIANT_CODES``.
    """
    missing = [c for c in _INPUT_RAW_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"build_features: missing columns: {', '.join(missing)}")

    unknown = {str(v) for v in pd.unique(df["quality_variant"])} - set(VARIANT_CODES)
    if unknown:
        raise ValueError(
            "build_features: unknown quality_variant value(s): "
            f"{', '.join(sorted(unknown))}; expected one of {', '.join(VARIANT_CODES)}"
        )

    air = df["air_temp_k"].to_numpy(dtype="float64")
    process = df["process_temp_k"].to_numpy(dtype="float64")
    rpm = df["rotational_speed_rpm"].to_numpy(dtype="float64")
    torque = df["torque_nm"].to_numpy(dtype="float64")
    wear = df["tool_wear_min"].to_numpy(dtype="float64")

    out = pd.DataFrame(index=df.index)
    out["variant_code"] = (
        df["quality_variant"].map(VARIANT_CODES).to_numpy(dtype="int64")
    )
    out["air_temp_k"] = air
    out["process_temp_k"] = process
    out["rotational_speed_rpm"] = rpm
    out["torque_nm"] = torque
    out["tool_wear_min"] = wear
    out["delta_t_k"] = _delta_t(air, process)
    out["power_w"] = _power(torque, rpm)
    out["strain_min_nm"] = _strain(wear, torque)
    return out[FEATURES]


def derive(reading: Mapping[str, Any]) -> dict[str, float]:
    """Compute derived values for a single reading.

    Args:
        reading: Mapping with the numeric raw keys ``air_temp_k``,
            ``process_temp_k``, ``rotational_speed_rpm``, ``torque_nm`` and
            ``tool_wear_min``. ``quality_variant`` is not needed.

    Returns:
        ``delta_t_k``, ``power_w``, ``strain_min_nm`` and
        ``tool_life_remaining_min``, as unrounded floats.

    Raises:
        ValueError: If a required key is missing.
    """
    missing = [k for k in _DERIVE_INPUT_COLUMNS if k not in reading]
    if missing:
        raise ValueError(f"derive: missing keys: {', '.join(missing)}")

    air = float(reading["air_temp_k"])
    process = float(reading["process_temp_k"])
    rpm = float(reading["rotational_speed_rpm"])
    torque = float(reading["torque_nm"])
    wear = float(reading["tool_wear_min"])

    return {
        "delta_t_k": _delta_t(air, process),
        "power_w": _power(torque, rpm),
        "strain_min_nm": _strain(wear, torque),
        "tool_life_remaining_min": _tool_life_remaining(wear),
    }
