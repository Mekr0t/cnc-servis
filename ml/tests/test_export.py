import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import export as ex
import joblib
import numpy as np
import pytest
import sklearn
import train as t
from app.ml.features import FEATURES, build_features
from app.ml.inference import MODE_LABELS
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from test_train import synthetic

TRAINED_AT = datetime(2026, 12, 9, 14, 0, 0, tzinfo=UTC)


def tiny_models(n: int = 200) -> tuple[Any, Any]:
    x = build_features(synthetic(n))
    y = (x["torque_nm"] > 45).astype(int)
    binary = CalibratedClassifierCV(
        RandomForestClassifier(n_estimators=5, random_state=42), method="isotonic", cv=3
    ).fit(x, y)
    ym = np.column_stack(
        [y, x["tool_wear_min"] > 200, x["air_temp_k"] > 300, x["torque_nm"] > 50]
    ).astype(int)
    modes = RandomForestClassifier(n_estimators=5, random_state=42).fit(x, ym)
    return binary, modes


def fake_metrics() -> dict[str, Any]:
    return {
        "dataset": {"rows": 200, "positives": 17},
        "input_ranges": {
            "split": "train",
            "columns": {
                "air_temp_k": {"min": 295.3, "max": 304.5},
                "tool_wear_min": {"min": 0, "max": 253},
            },
        },
        "winner": {"name": "random_forest_raw_derived"},
        "candidates": [
            {"name": "dummy", "features": ["air_temp_k"], "cv": {"pr_auc": 0.03}},
            {
                "name": "random_forest_raw_derived",
                "features": list(FEATURES),
                "cv": {"pr_auc": 0.8948},
            },
        ],
        "threshold": {
            "value": 0.19,
            "calibration": "isotonic",
            "test": {
                "f1": 0.7943,
                "pr_auc": 0.8696,
                "precision": 0.7671,
                "recall": 0.8235,
                "brier": 0.0079,
            },
        },
        "modes": {
            "labels": list(MODE_LABELS),
            "features": list(FEATURES),
            "test": {
                "recall_per_mode": {"TWF": 0.0, "HDF": 0.8621, "PWF": 1.0, "OSF": 1.0},
                "per_mode": {
                    m: {"pr_auc": 0.5 + i / 10} for i, m in enumerate(MODE_LABELS)
                },
                "top_mode_accuracy": {"accuracy": 0.9688, "rows": 64},
            },
        },
    }


def test_files_and_metadata(tmp_path: Path) -> None:
    binary, modes = tiny_models()
    m = fake_metrics()
    out = tmp_path / "out"
    meta = ex.export_artifacts(binary, modes, m, out, TRAINED_AT)
    for name in (ex.BINARY_FILE, ex.MODES_FILE, ex.METADATA_FILE):
        assert (out / name).is_file()
    raw = (out / ex.METADATA_FILE).read_bytes()
    assert b"\r" not in raw
    assert json.loads(raw) == meta
    assert meta["version"] == "2026-12-09T1400-rf"
    assert meta["trained_at"] == "2026-12-09T14:00:00Z"
    assert meta["sklearn_version"] == sklearn.__version__
    assert set(meta["versions"]) == {"xgboost", "numpy", "pandas", "python"}
    b = meta["binary"]
    assert b["algorithm"] == "RandomForestClassifier"
    assert b["calibration"] == "isotonic"
    assert b["features"] == FEATURES
    assert b["threshold"] == m["threshold"]["value"]
    assert b["metrics"] == {**m["threshold"]["test"], "cv_pr_auc": 0.8948}
    md = meta["modes"]
    assert md["labels"] == ["TWF", "HDF", "PWF", "OSF"]
    assert md["metrics"]["recall_per_mode"] == m["modes"]["test"]["recall_per_mode"]
    assert md["metrics"]["pr_auc_per_mode"]["PWF"] == 0.7
    assert md["metrics"]["top_mode_accuracy"] == 0.9688
    assert meta["dataset"] == {"name": "AI4I 2020", "rows": 200, "positives": 17}
    assert meta["input_ranges"] == m["input_ranges"]
    assert meta["files"] == {
        ex.BINARY_FILE: (out / ex.BINARY_FILE).stat().st_size,
        ex.MODES_FILE: (out / ex.MODES_FILE).stat().st_size,
    }
    loaded = joblib.load(out / ex.BINARY_FILE)
    x = build_features(synthetic(200)).iloc[:3]
    assert loaded.predict_proba(x).shape == (3, 2)


def test_size_guard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    binary, modes = tiny_models()
    monkeypatch.setattr(ex, "MAX_ARTIFACT_BYTES", 100)
    with pytest.raises(ValueError, match="over the limit"):
        ex.export_artifacts(binary, modes, fake_metrics(), tmp_path / "o", TRAINED_AT)
    assert not (tmp_path / "o").exists()


def test_feature_order_asserted(tmp_path: Path) -> None:
    binary, modes = tiny_models()
    m = fake_metrics()
    m["candidates"][1]["features"] = list(reversed(FEATURES))
    with pytest.raises(ValueError, match="feature_names_in_"):
        ex.export_artifacts(binary, modes, m, tmp_path, TRAINED_AT)
    m = fake_metrics()
    m["modes"]["features"] = []
    with pytest.raises(ValueError, match="empty"):
        ex.export_artifacts(binary, modes, m, tmp_path, TRAINED_AT)


def test_missing_input_ranges_raises(tmp_path: Path) -> None:
    binary, modes = tiny_models()
    m = fake_metrics()
    del m["input_ranges"]
    with pytest.raises(ValueError, match="input_ranges"):
        ex.export_artifacts(binary, modes, m, tmp_path / "o", TRAINED_AT)
    assert not (tmp_path / "o").exists()


def test_input_ranges_use_train_split_only() -> None:
    df = synthetic()
    idx_train, idx_test = t.split_indices(df)
    got = t.input_ranges(df, idx_train)
    assert got["split"] == "train"
    assert list(got["columns"]) == t.RANGE_COLUMNS
    for col, rng in got["columns"].items():
        assert rng == {
            "min": df.loc[idx_train, col].min(),
            "max": df.loc[idx_train, col].max(),
        }
    # make a test-only outlier: the ranges must ignore it
    df2 = df.copy()
    df2.loc[idx_test[0], "torque_nm"] = 1e6
    assert t.input_ranges(df2, idx_train) == got
    assert df2["torque_nm"].max() > got["columns"]["torque_nm"]["max"]


def test_run_writes_input_ranges(tmp_path: Path) -> None:
    metrics = _run(tmp_path, tmp_path / "art")
    on_disk = json.loads((tmp_path / "rep" / "metrics.json").read_text("utf-8"))
    assert on_disk["input_ranges"] == metrics["input_ranges"]
    meta = json.loads((tmp_path / "art" / ex.METADATA_FILE).read_text("utf-8"))
    assert meta["input_ranges"] == metrics["input_ranges"]
    assert set(meta["input_ranges"]["columns"]) == set(t.RANGE_COLUMNS)


def _run(tmp: Path, artifacts_dir: Path | None) -> dict[str, Any]:
    data = tmp / "clean.parquet"
    synthetic().to_parquet(data, index=False)
    return t.run(
        data, tmp / "rep", tmp / "rep" / "fig", quick=True, artifacts_dir=artifacts_dir
    )


def test_no_export_without_artifacts_dir(tmp_path: Path) -> None:
    _run(tmp_path, None)
    assert not list(tmp_path.rglob("*.joblib"))
    assert not list(tmp_path.rglob("metadata.json"))


def test_run_exports(tmp_path: Path) -> None:
    metrics = _run(tmp_path, tmp_path / "art")
    art = tmp_path / "art"
    assert {p.name for p in art.iterdir()} == {
        ex.BINARY_FILE,
        ex.MODES_FILE,
        ex.METADATA_FILE,
    }
    meta = json.loads((art / ex.METADATA_FILE).read_text(encoding="utf-8"))
    assert meta["binary"]["threshold"] == metrics["threshold"]["value"]
    assert meta["binary"]["calibration"] == metrics["threshold"]["calibration"]
    binary = joblib.load(art / ex.BINARY_FILE)
    modes = joblib.load(art / ex.MODES_FILE)
    full = build_features(synthetic()).iloc[:5]
    assert binary.predict_proba(full[meta["binary"]["features"]]).shape == (5, 2)
    assert len(modes.predict_proba(full[meta["modes"]["features"]])) == 4
