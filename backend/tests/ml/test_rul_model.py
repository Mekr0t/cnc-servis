"""Optional remaining tool life model: inference and registry (AI-11).

Self-contained like test_registry.py (no ml/ source needed).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pytest
from sklearn.ensemble import RandomForestRegressor
from test_registry import _frame, exported  # noqa: F401

from app.ml.features import FEATURES, build_features
from app.ml.inference import remaining_tool_life
from app.ml.registry import RUL_FILE, load_model_bundle


def _fit() -> RandomForestRegressor:
    x = build_features(_frame())
    y = 250 - x["tool_wear_min"]
    return RandomForestRegressor(n_estimators=5, random_state=42).fit(x, y)


def _add_rul(model_dir: Path, model: Any, features: list[str] | None = None) -> None:
    joblib.dump(model, model_dir / RUL_FILE)
    p = model_dir / "metadata.json"
    meta = json.loads(p.read_text(encoding="utf-8"))
    meta["rul"] = {
        "algorithm": "RandomForestRegressor",
        "features": features or list(FEATURES),
    }
    p.write_text(json.dumps(meta), encoding="utf-8")


def test_remaining_tool_life_is_clipped_at_zero() -> None:
    class Neg:
        def predict(self, x: Any) -> np.ndarray:
            return np.array([-5.0, 0.0, 12.5])

    assert remaining_tool_life(Neg(), build_features(_frame(3))) == [0.0, 0.0, 12.5]


def test_bundle_without_rul_file(exported: Path) -> None:  # noqa: F811
    bundle = load_model_bundle(exported)
    assert bundle.rul is None
    assert bundle.rul_features is None


def test_bundle_loads_the_rul_model(exported: Path) -> None:  # noqa: F811
    _add_rul(exported, _fit())
    bundle = load_model_bundle(exported)
    assert bundle.rul is not None
    assert bundle.rul_features == list(FEATURES)
    x = build_features(_frame(4))[bundle.rul_features]
    out = remaining_tool_life(bundle.rul, x)
    assert len(out) == 4
    assert all(v >= 0 for v in out)


def test_file_without_metadata_section_is_ignored(exported: Path) -> None:  # noqa: F811
    joblib.dump(_fit(), exported / RUL_FILE)  # metadata.json has no "rul"
    assert load_model_bundle(exported).rul is None


def test_unusable_rul_file_does_not_break_loading(
    exported: Path,  # noqa: F811
    caplog: pytest.LogCaptureFixture,
) -> None:
    _add_rul(exported, _fit())
    (exported / RUL_FILE).write_bytes(b"not a joblib file")
    with caplog.at_level(logging.WARNING):
        bundle = load_model_bundle(exported)
    assert bundle.rul is None
    assert bundle.binary is not None
    assert "RUL model not used" in caplog.text


def test_rul_feature_mismatch_is_ignored(exported: Path) -> None:  # noqa: F811
    _add_rul(exported, _fit(), features=list(reversed(FEATURES)))
    assert load_model_bundle(exported).rul is None
