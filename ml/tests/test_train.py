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


def test_reproducible(tmp_path: Path) -> None:
    a = run_once(tmp_path, "a")
    b = run_once(tmp_path, "b")
    assert a["candidates"] == b["candidates"]
    assert a["winner"] == b["winner"]


def test_missing_data_message(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="clean.py"):
        t.run(tmp_path / "nope.parquet", tmp_path, tmp_path)
