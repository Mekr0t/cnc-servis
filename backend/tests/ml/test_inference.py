"""Unit tests for app.ml.inference (SPEC section 4.3)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import RandomForestClassifier

from app.ml.inference import MODE_LABELS, mode_probabilities


def _data(n: int = 120) -> tuple[pd.DataFrame, np.ndarray]:
    rng = np.random.default_rng(0)
    x = pd.DataFrame({"a": rng.normal(size=n), "b": rng.normal(size=n)})
    y = np.column_stack(
        [x["a"] > 1, x["b"] > 1, (x["a"] + x["b"]) > 1.5, x["a"] < -1]
    ).astype(int)
    return x, y


def test_labels() -> None:
    assert MODE_LABELS == ("TWF", "HDF", "PWF", "OSF")


def test_multioutput_forest() -> None:
    x, y = _data()
    model = RandomForestClassifier(n_estimators=10, random_state=42).fit(x, y)
    assert isinstance(model.predict_proba(x), list)
    out = mode_probabilities(model, x.iloc[:7])
    assert len(out) == 7
    for row in out:
        assert tuple(row) == MODE_LABELS
        assert all(isinstance(v, float) and 0.0 <= v <= 1.0 for v in row.values())
    expected = model.predict_proba(x.iloc[:7])[1][:, 1]
    assert [r["HDF"] for r in out] == pytest.approx(expected)


def test_single_class_output_is_zero() -> None:
    x, y = _data()
    y[:, 0] = 0  # TWF never positive in training
    model = RandomForestClassifier(n_estimators=5, random_state=42).fit(x, y)
    assert model.predict_proba(x)[0].shape[1] == 1
    out = mode_probabilities(model, x.iloc[:5])
    assert all(r["TWF"] == 0.0 for r in out)


def test_single_class_positive_is_one() -> None:
    x, y = _data()
    y[:, 3] = 1
    model = RandomForestClassifier(n_estimators=5, random_state=42).fit(x, y)
    out = mode_probabilities(model, x.iloc[:3])
    assert all(r["OSF"] == 1.0 for r in out)


def test_wrong_output_count() -> None:
    x, y = _data()
    model = RandomForestClassifier(n_estimators=5, random_state=42).fit(x, y[:, :2])
    with pytest.raises(ValueError):
        mode_probabilities(model, x)
