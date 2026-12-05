"""Cost-based decision threshold (SPEC section 4.4, point 4).

Pure functions on arrays. A row is predicted positive when ``proba >= threshold``,
the same convention as ``evaluate.binary_metrics``.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np

# SPEC 4.4: default values the domain expert may change. Defined only here.
C_FN_EUR = 1500.0  # missed failure (average unplanned failure)
C_FP_EUR = 100.0  # false alarm (unnecessary inspection)
THRESHOLD_GRID: np.ndarray = np.round(np.arange(0.01, 1.0, 0.01), 2)  # 0.01..0.99


def _validate(
    y_true: Sequence[int] | np.ndarray,
    proba: Sequence[float] | np.ndarray,
    c_fn: float,
    c_fp: float,
) -> tuple[np.ndarray, np.ndarray]:
    y = np.asarray(y_true)
    p = np.asarray(proba, dtype=float)
    if y.ndim != 1 or p.ndim != 1 or len(y) != len(p):
        raise ValueError("y_true and proba must be 1-D arrays of the same length")
    if len(y) == 0:
        raise ValueError("y_true must not be empty")
    if not np.isin(y, (0, 1)).all():
        raise ValueError("y_true must be binary (0/1)")
    if not c_fn > 0 or not c_fp > 0:
        raise ValueError("c_fn and c_fp must be > 0")
    return y.astype(int), p


def cost_curve(
    y_true: Sequence[int] | np.ndarray,
    proba: Sequence[float] | np.ndarray,
    c_fn: float = C_FN_EUR,
    c_fp: float = C_FP_EUR,
    thresholds: Sequence[float] | np.ndarray = THRESHOLD_GRID,
) -> list[dict[str, Any]]:
    """Per threshold: false positives, false negatives and ``FN*c_fn + FP*c_fp``."""
    y, p = _validate(y_true, proba, c_fn, c_fp)
    out: list[dict[str, Any]] = []
    for t in np.asarray(thresholds, dtype=float):
        pred = p >= t
        fp = int(np.sum(pred & (y == 0)))
        fn = int(np.sum(~pred & (y == 1)))
        out.append(
            {
                "threshold": float(t),
                "fp": fp,
                "fn": fn,
                "cost_eur": float(fn * c_fn + fp * c_fp),
            }
        )
    return out


def select_threshold(
    y_true: Sequence[int] | np.ndarray,
    proba: Sequence[float] | np.ndarray,
    c_fn: float = C_FN_EUR,
    c_fp: float = C_FP_EUR,
    thresholds: Sequence[float] | np.ndarray = THRESHOLD_GRID,
) -> float:
    """Threshold with minimum expected cost; ties go to the largest threshold."""
    curve = cost_curve(y_true, proba, c_fn, c_fp, thresholds)
    if not curve:
        raise ValueError("thresholds must not be empty")
    best = min(curve, key=lambda r: (r["cost_eur"], -r["threshold"]))
    return float(best["threshold"])


def theoretical_threshold(c_fn: float = C_FN_EUR, c_fp: float = C_FP_EUR) -> float:
    """Optimum for perfectly calibrated probabilities: ``c_fp / (c_fp + c_fn)``."""
    if not c_fn > 0 or not c_fp > 0:
        raise ValueError("c_fn and c_fp must be > 0")
    return c_fp / (c_fp + c_fn)


def expected_cost(
    y_true: Sequence[int] | np.ndarray,
    proba: Sequence[float] | np.ndarray,
    threshold: float,
    c_fn: float = C_FN_EUR,
    c_fp: float = C_FP_EUR,
) -> float:
    """Expected cost in EUR at a single threshold."""
    return cost_curve(y_true, proba, c_fn, c_fp, [threshold])[0]["cost_eur"]
