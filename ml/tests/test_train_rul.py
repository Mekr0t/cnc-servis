import json
from datetime import UTC, datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest
import train_rul as tr
from app.ml.features import FEATURES, LEAKAGE_COLUMNS, TOOL_LIFE_LIMIT_MIN


def tool_frame(lengths: list[int], end_wear: list[int], seed: int = 0) -> pd.DataFrame:
    """Rows in UDI order: wear rises to end_wear[i] in lengths[i] rows, then resets."""
    rng = np.random.default_rng(seed)
    wear = np.concatenate(
        [np.linspace(0, e, n).round() for n, e in zip(lengths, end_wear, strict=True)]
    )
    n = len(wear)
    return pd.DataFrame(
        {
            "quality_variant": rng.choice(["L", "M", "H"], n),
            "air_temp_k": rng.normal(300, 2, n),
            "process_temp_k": rng.normal(310, 1, n),
            "rotational_speed_rpm": rng.normal(1500, 150, n),
            "torque_nm": rng.normal(40, 10, n),
            "tool_wear_min": wear,
            "failure": 0,
            "twf": 0,
            "hdf": 0,
            "pwf": 0,
            "osf": 0,
            "rnf": 0,
        }
    )


def test_segments_reset_target_and_censored_last_segment() -> None:
    df = pd.DataFrame(
        {"tool_wear_min": [0, 5, 10, 3, 8, 8, 0, 4]}
    )  # resets at rows 3 and 6; equal wear (rows 4, 5) is not a reset
    out = tr.add_segments(df)
    assert out["segment"].tolist() == [0, 0, 0, 1, 1, 1, 2, 2]
    assert out["segment_end_wear_min"].tolist() == [10, 10, 10, 8, 8, 8, 4, 4]
    assert out["rul_min"].tolist() == [10, 5, 0, 5, 0, 0, 4, 0]
    # only the last segment (the dataset ends while the tool is in use) is censored
    assert out["censored"].tolist() == [False] * 6 + [True] * 2
    assert df.columns.tolist() == ["tool_wear_min"]  # input is not modified


def test_single_segment_is_censored() -> None:
    out = tr.add_segments(pd.DataFrame({"tool_wear_min": [1, 2, 3]}))
    assert out["censored"].all()


def test_no_leakage_in_the_feature_list() -> None:
    cols = tr.feature_columns()
    assert cols == list(FEATURES)
    for bad in [*LEAKAGE_COLUMNS, "segment", "rul_min", "segment_end_wear_min"]:
        assert bad not in cols


def test_rule_baseline_uses_the_shared_limit() -> None:
    pred = tr.rule_predict(np.array([0, 150, 200, 230]))
    assert pred.tolist() == [TOOL_LIFE_LIMIT_MIN, TOOL_LIFE_LIMIT_MIN - 150, 0, 0]
    assert tr.rule_predict(np.array([100]), 215).tolist() == [115]


def test_typical_end_wear_is_the_median_of_segments() -> None:
    df = tr.add_segments(tool_frame([5, 5, 5], [100, 200, 300]))
    assert tr.typical_end_wear(df) == 200.0


def test_train_rul_quick_section() -> None:
    n_tools = 30
    df = tool_frame([12] * n_tools, [200 + (i % 5) * 4 for i in range(n_tools)])
    section, model = tr.train_rul(df, quick=True)
    d = section["data"]
    assert d["segments_total"] == n_tools
    assert d["segments_used"] == n_tools - 1  # the censored last one is dropped
    assert d["rows_used"] == 12 * (n_tools - 1)
    assert d["train_segments"] + d["test_segments"] == n_tools - 1
    assert section["features"] == list(FEATURES)
    assert set(section["models"]) == {
        "dummy_median",
        "rule_limit",
        "typical_replacement",
        "random_forest",
        "xgboost",
    }
    for m in section["models"].values():
        assert m["cv"]["mae_mean"] >= 0
        assert m["test"]["rmse"] >= m["test"]["mae"] >= 0
    win = section["winner"]["name"]
    assert win in {"random_forest", "xgboost"}
    cvs = {
        k: section["models"][k]["cv"]["mae_mean"] for k in ("random_forest", "xgboost")
    }
    assert cvs[win] == min(cvs.values())
    assert win in section["conclusion"]
    assert list(model.feature_names_in_) == list(FEATURES)
    json.dumps(section)  # JSON-safe


def test_split_keeps_segments_apart() -> None:
    n = 20
    df = tr.add_segments(tool_frame([10] * n, [200] * n))
    data = df.loc[~df["censored"]]
    train, test = next(
        tr.GroupShuffleSplit(
            1, test_size=tr.TEST_SIZE, random_state=tr.RANDOM_STATE
        ).split(data, groups=data["segment"])
    )
    assert not set(data.iloc[train]["segment"]) & set(data.iloc[test]["segment"])


def test_write_metrics_keeps_the_other_keys(tmp_path: Path) -> None:
    path = tmp_path / "metrics.json"
    old = {"winner": {"name": "x"}, "candidates": [1, 2], "rul": {"old": 1}}
    path.write_text(json.dumps(old, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tr.write_metrics(tmp_path, {"new": 2})
    got = json.loads(path.read_text(encoding="utf-8"))
    assert got["rul"] == {"new": 2}
    assert got["winner"] == old["winner"] and got["candidates"] == old["candidates"]
    assert path.read_text(encoding="utf-8").endswith("}\n")


def test_export_registers_the_model_and_keeps_the_rest(tmp_path: Path) -> None:
    df = tool_frame([12] * 30, [210] * 30)
    section, model = tr.train_rul(df, quick=True)
    meta = {"version": "v1", "files": {"model_binary.joblib": 7}, "binary": {"a": 1}}
    (tmp_path / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
    out = tr.export_rul(model, section, tmp_path, datetime(2026, 12, 7, tzinfo=UTC))
    assert out["version"] == "v1" and out["binary"] == {"a": 1}
    assert out["files"]["model_binary.joblib"] == 7
    assert out["files"][tr.RUL_FILE] == (tmp_path / tr.RUL_FILE).stat().st_size
    assert out["rul"]["features"] == list(FEATURES)
    assert (
        out["rul"]["metrics"]["mae_min"]
        == section["models"][section["winner"]["name"]]["test"]["mae"]
    )
    loaded = joblib.load(tmp_path / tr.RUL_FILE)
    assert list(loaded.feature_names_in_) == list(FEATURES)


def test_export_rejects_mismatching_features(tmp_path: Path) -> None:
    df = tool_frame([12] * 30, [210] * 30)
    section, model = tr.train_rul(df, quick=True)
    (tmp_path / "metadata.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError):
        tr.export_rul(
            model,
            {**section, "features": list(reversed(section["features"]))},
            tmp_path,
            datetime.now(UTC),
        )


def test_run_reads_parquet_and_writes_metrics(tmp_path: Path) -> None:
    data = tmp_path / "clean.parquet"
    tool_frame([12] * 30, [210] * 30).to_parquet(data, index=False)
    section = tr.run(data, tmp_path / "reports", quick=True)
    saved = json.loads((tmp_path / "reports" / "metrics.json").read_text("utf-8"))
    assert saved["rul"] == section
