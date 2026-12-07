import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
import train as t
from app.ml.features import LEAKAGE_COLUMNS


def synthetic(n: int = 400, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    torque = rng.normal(40, 10, n)
    wear = rng.integers(0, 250, n)
    failure = ((torque > 52) | (wear > 225)).astype(int)
    return pd.DataFrame(
        {
            "quality_variant": rng.choice(["L", "M", "H"], n),
            "air_temp_k": rng.normal(300, 2, n),
            "process_temp_k": rng.normal(310, 1, n),
            "rotational_speed_rpm": rng.normal(1500, 150, n),
            "torque_nm": torque,
            "tool_wear_min": wear,
            "failure": failure,
            "twf": (wear > 225).astype(int),
            "hdf": 0,
            "pwf": 0,
            "osf": ((torque > 52) & (wear <= 225)).astype(int),
            "rnf": 0,
        }
    )


def run_once(tmp: Path, name: str) -> dict[str, Any]:
    data = tmp / "clean.parquet"
    synthetic().to_parquet(data, index=False)
    out = tmp / name
    t.run(data, out, out / "figures", quick=True)
    return json.loads((out / "metrics.json").read_text(encoding="utf-8"))


def test_pipeline_quick(tmp_path: Path) -> None:
    m = run_once(tmp_path, "a")
    names = {c["name"] for c in m["candidates"]}
    assert "dummy" in names
    assert len(names) == 7
    assert m["winner"]["name"] != "dummy"
    assert m["winner"]["name"] in names
    assert "PR-AUC" in m["winner"]["selection_rule"]
    for c in m["candidates"]:
        assert not set(c["features"]) & set(LEAKAGE_COLUMNS)
        assert "recall_per_mode" in c["test"]
    assert m["dataset"]["train_rows"] + m["dataset"]["test_rows"] == 400
    out = tmp_path / "a"
    assert (out / "oof_probabilities.parquet").exists()
    assert (out / "figures" / "04_pr_curves.png").exists()
    assert (out / "figures" / "05_confusion_matrices.png").exists()
    assert (out / "figures" / "06_cost_vs_threshold.png").exists()
    assert (out / "figures" / "07_calibration.png").exists()
    oof = pd.read_parquet(out / "oof_probabilities.parquet")
    assert f"proba_{m['winner']['name']}_calibrated" in oof.columns


def test_threshold_block(tmp_path: Path) -> None:
    m = run_once(tmp_path, "a")
    th = m["threshold"]
    assert 0 < th["value"] < 1
    assert th["calibration"] in {"isotonic", "none"}
    assert th["theoretical"] == pytest.approx(0.0625)
    b = th["brier"]
    assert set(b) == {
        "oof_uncalibrated",
        "oof_calibrated",
        "test_uncalibrated",
        "test_calibrated",
    }
    assert (th["calibration"] == "isotonic") == (
        b["oof_calibrated"] < b["oof_uncalibrated"]
    )
    cost = th["expected_cost_eur"]
    assert cost["at_threshold"] <= cost["at_0_5"]
    assert len(th["curve"]) == 99
    assert th["test"]["threshold"] == th["value"]
    assert "recall_per_mode" in th["test"]
    assert "provisional" not in m["threshold_note"]


def test_reproducible(tmp_path: Path) -> None:
    a = run_once(tmp_path, "a")
    b = run_once(tmp_path, "b")
    assert a["candidates"] == b["candidates"]
    assert a["winner"] == b["winner"]


def test_make_estimator_n_jobs() -> None:
    assert t.make_estimator("random_forest", 1.0, n_jobs=1).n_jobs == 1
    assert t.make_estimator("xgboost", 1.0, n_jobs=1).n_jobs == 1
    assert t.make_estimator("random_forest", 1.0, n_jobs=-1).n_jobs == -1


class _StopAfterFirstEstimator(Exception):
    pass


def test_n_jobs_passed_by_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    real = t.make_estimator
    seen: list[tuple[str, int]] = []

    def spy(algorithm: str, scale_pos_weight: float, n_jobs: int) -> Any:
        seen.append((algorithm, n_jobs))
        return real(algorithm, scale_pos_weight, n_jobs)

    monkeypatch.setattr(t, "make_estimator", spy)
    df = synthetic()

    t.compare(df, quick=True)
    assert {a for a, _ in seen} == set(t.ALGORITHMS)
    assert {n for _, n in seen} == {1}

    seen.clear()

    def stop(algorithm: str, scale_pos_weight: float, n_jobs: int) -> Any:
        seen.append((algorithm, n_jobs))
        raise _StopAfterFirstEstimator

    monkeypatch.setattr(t, "make_estimator", stop)
    with pytest.raises(_StopAfterFirstEstimator):
        t.compare(df, quick=False)
    assert seen == [("logreg", -1)]


def test_missing_data_message(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="clean.py"):
        t.run(tmp_path / "nope.parquet", tmp_path, tmp_path)
