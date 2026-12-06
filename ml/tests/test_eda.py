import json
import math
from pathlib import Path

import eda
import numpy as np
import pandas as pd
import pytest

REAL_PARQUET = (
    Path(__file__).resolve().parents[2] / "data" / "processed" / "ai4i_clean.parquet"
)


def synthetic(n: int = 5000, n_fail: int = 120) -> pd.DataFrame:
    rng = np.random.default_rng(0)
    df = pd.DataFrame(
        {
            "quality_variant": rng.choice(["L", "M", "H"], size=n, p=[0.6, 0.3, 0.1]),
            "air_temp_k": 300.0,
            "process_temp_k": 310.0,
            "rotational_speed_rpm": rng.integers(1200, 2800, n).astype(float),
            "torque_nm": rng.normal(40, 10, n).round(1),
            "tool_wear_min": rng.integers(0, 250, n).astype(float),
            "failure": 0,
            **{m: 0 for m in eda.MODE_COLUMNS},
        }
    )
    df.loc[: n_fail - 1, "failure"] = 1
    df.loc[0:29, "twf"] = 1
    df.loc[30:59, "hdf"] = 1
    df.loc[60:64, ["pwf", "osf"]] = 1  # multi-mode rows
    # rows 65..119: failure without mode
    return df


def test_mode_label() -> None:
    lab = eda.mode_label(synthetic())
    assert lab[0] == "twf"
    assert lab[30] == "hdf"
    assert lab[60] == "multiple"
    assert lab[100] == "none"
    assert lab[4000] == "no_failure"


def test_summary_and_class_distribution() -> None:
    df = synthetic()
    s = eda.dataset_summary(df)
    assert s["rows"] == 5000 and s["failure_count"] == 120
    assert s["dummy_accuracy"] == pytest.approx(1 - 120 / 5000)
    assert s["mode_counts"]["twf"] == 30 and s["mode_counts"]["pwf"] == 5
    assert s["failure_without_mode"] == 55
    assert s["multi_mode_rows"] == 5
    assert sum(s["variant_counts"].values()) == 5000
    cd = eda.class_distribution(df)
    assert [c["count"] for c in cd["classes"]] == [4880, 120]
    assert cd["classes"][1]["percent"] == pytest.approx(2.4)
    assert cd["modes"][-1] == {
        "mode": "none",
        "label": "Failure without mode",
        "count": 55,
    }


def test_sample_cap_keeps_all_failures() -> None:
    df = synthetic()
    out = eda.sample_points(df)
    assert len(out) <= eda.MAX_POINTS
    assert out["failure"].sum() == 120
    assert len(out) > 1900
    assert set(out["quality_variant"]) == {"L", "M", "H"}
    small = eda.sample_points(df, max_points=500)
    assert len(small) <= 500 and small["failure"].sum() == 120


def test_sample_small_frame_returned_whole() -> None:
    df = synthetic(n=300, n_fail=10)
    assert len(eda.sample_points(df)) == 300


def test_isoline_math() -> None:
    pts = eda.power_isoline(9000, [1500])
    assert pts[0]["torque"] == pytest.approx(57.3, abs=0.01)
    for p in eda.power_isoline(3500, [1000, 2000, 2800]):
        power = p["torque"] * p["rpm"] * 2 * math.pi / 60
        assert power == pytest.approx(3500, rel=1e-3)


def test_determinism() -> None:
    df = synthetic()
    a = json.dumps(eda.build_eda(df), sort_keys=True)
    b = json.dumps(eda.build_eda(df.copy()), sort_keys=True)
    assert a == b
    data = eda.build_eda(df)
    assert len(data["speed_torque"]["points"]) <= eda.MAX_POINTS
    assert set(data["mode_colors"]) >= set(eda.MODE_COLUMNS)


@pytest.mark.skipif(not REAL_PARQUET.exists(), reason="run ml/src/clean.py first")
def test_real_data() -> None:
    df = pd.read_parquet(REAL_PARQUET)
    d = eda.build_eda(df)
    assert d["summary"]["rows"] == 10000
    assert d["summary"]["failure_count"] == 339
    assert d["summary"]["dummy_accuracy"] == pytest.approx(0.9661)
    st = d["speed_torque"]
    assert len(st["points"]) <= 2000
    assert sum(p["failure"] for p in st["points"]) == 339
