"""Failure-mode probabilities in the format the prescriptive engine expects.

Training (``ml/src/train_modes.py``) and the API call :func:`mode_probabilities`,
so both share one code path (like ``features.build_features``). No DB or HTTP.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

# Order of the model's outputs (SPEC section 4.3); the data columns are lowercase.
MODE_LABELS: tuple[str, ...] = ("TWF", "HDF", "PWF", "OSF")


def mode_probabilities(model: Any, x: pd.DataFrame) -> list[dict[str, float]]:
    """Return P(mode m fails | reading) for every row of ``x``.

    ``model`` is a multi-output classifier fitted with the targets in
    ``MODE_LABELS`` order. sklearn returns ``predict_proba`` as a list with one
    ``(n_rows, n_classes)`` array per output; an output whose training data had
    a single class has one column (probability 0.0 if that class is 0, else 1.0).
    The result has one dict per row with the keys ``MODE_LABELS`` and floats in
    [0, 1].
    """
    raw = model.predict_proba(x)
    arrays = [raw] if isinstance(raw, np.ndarray) else list(raw)
    if len(arrays) != len(MODE_LABELS):
        raise ValueError(
            f"model returned {len(arrays)} outputs, expected {len(MODE_LABELS)}"
        )
    classes = getattr(model, "classes_", None)
    if isinstance(classes, np.ndarray):
        classes = [classes]
    columns: list[np.ndarray] = []
    for i, arr in enumerate(arrays):
        a = np.asarray(arr, dtype=float)
        out_classes = list(classes[i]) if classes is not None else None
        if a.shape[1] >= 2:
            col = a[:, 1]
        elif out_classes is not None and int(out_classes[0]) == 1:
            col = a[:, 0]
        else:
            col = np.zeros(a.shape[0])
        columns.append(np.clip(col, 0.0, 1.0))
    return [
        {label: float(columns[j][r]) for j, label in enumerate(MODE_LABELS)}
        for r in range(len(x))
    ]


def failure_probability(model: Any, x: pd.DataFrame) -> list[float]:
    """Return P(failure) (class 1) for every row of ``x``.

    Works for a plain classifier and for ``CalibratedClassifierCV``. If the model
    saw a single class in training, the probability is 0.0 (class 0) or 1.0.
    """
    proba = np.asarray(model.predict_proba(x), dtype=float)
    if proba.shape[1] >= 2:
        col = proba[:, 1]
    else:
        classes = getattr(model, "classes_", [0])
        col = proba[:, 0] if int(classes[0]) == 1 else np.zeros(proba.shape[0])
    return [float(v) for v in np.clip(col, 0.0, 1.0)]


def remaining_tool_life(model: Any, x: pd.DataFrame) -> list[float]:
    """Predicted remaining tool life in minutes of tool use, clipped at 0.

    ``model`` is the regressor of ``ml/src/train_rul.py`` (target: wear at the end
    of the tool's segment minus the current wear, SPEC section 4.3). Training and
    the API call this function, so metrics and API values share one code path.
    """
    pred = np.asarray(model.predict(x), dtype=float).reshape(-1)
    return [float(v) for v in np.clip(pred, 0.0, None)]
