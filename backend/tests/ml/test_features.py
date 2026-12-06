"""Unit tests for app.ml.features (SPEC section 4.2)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from app.ml.features import (
    FEATURES,
    FEATURES_DERIVED,
    FEATURES_RAW,
    LEAKAGE_COLUMNS,
    TOOL_LIFE_LIMIT_MIN,
    build_features,
    derive,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
CLEAN_PARQUET = REPO_ROOT / "data" / "processed" / "ai4i_clean.parquet"

# Hand-calculated rows. Expected values are given in the comments.
# Row 1 is the SPEC section 3 example (POST /api/v1/predict).
#   delta_t  = 310.4 - 302.1 = 8.3
#   power    = 52.3 * 1310 * 2*pi / 60 = 68513 * 0.10471976 = 7174.6646
#   strain   = 140 * 52.3 = 7322.0
#   life     = 200 - 140 = 60
ROW_M = {
    "quality_variant": "M",
    "air_temp_k": 302.1,
    "process_temp_k": 310.4,
    "rotational_speed_rpm": 1310,
    "torque_nm": 52.3,
    "tool_wear_min": 140,
}
# Row 2: L variant, no wear.
#   delta_t  = 308.0 - 298.0 = 10.0
#   power    = 40.0 * 1500 * 2*pi / 60 = 60000 * pi / 30 = 2000 * pi = 6283.1853
#   strain   = 0 * 40.0 = 0.0
#   life     = 200 - 0 = 200
ROW_L = {
    "quality_variant": "L",
    "air_temp_k": 298.0,
    "process_temp_k": 308.0,
    "rotational_speed_rpm": 1500,
    "torque_nm": 40.0,
    "tool_wear_min": 0,
}
# Row 3: H variant, wear beyond the limit (life is negative, not clipped).
#   delta_t  = 309.5 - 300.0 = 9.5
#   power    = 35.0 * 1400 * 2*pi / 60 = 49000 * pi / 30 = 5131.2680
#   strain   = 220 * 35.0 = 7700.0
#   life     = 200 - 220 = -20
ROW_H = {
    "quality_variant": "H",
    "air_temp_k": 300.0,
    "process_temp_k": 309.5,
    "rotational_speed_rpm": 1400,
    "torque_nm": 35.0,
    "tool_wear_min": 220,
}
LEAKAGE_VALUES = {"failure": 1, "twf": 0, "hdf": 1, "pwf": 0, "osf": 0, "rnf": 0}


def _frame(*rows: dict[str, object]) -> pd.DataFrame:
    return pd.DataFrame(list(rows), index=[f"r{i}" for i in range(len(rows))])


def test_constants_are_consistent() -> None:
    assert FEATURES == FEATURES_RAW + FEATURES_DERIVED
    assert FEATURES_RAW[0] == "variant_code"
    assert TOOL_LIFE_LIMIT_MIN == 200


def test_derive_spec_example() -> None:
    values = derive(ROW_M)
    assert values["delta_t_k"] == pytest.approx(8.3)
    assert values["power_w"] == pytest.approx(7174.6646, abs=1e-3)
    assert round(values["power_w"]) == 7175
    assert values["strain_min_nm"] == pytest.approx(7322.0)
    assert values["tool_life_remaining_min"] == pytest.approx(60)


def test_derive_hand_calculated_rows() -> None:
    low = derive(ROW_L)
    assert low["delta_t_k"] == pytest.approx(10.0)
    assert low["power_w"] == pytest.approx(6283.1853, abs=1e-3)
    assert low["strain_min_nm"] == pytest.approx(0.0)
    assert low["tool_life_remaining_min"] == pytest.approx(200)

    high = derive(ROW_H)
    assert high["delta_t_k"] == pytest.approx(9.5)
    assert high["power_w"] == pytest.approx(5131.2680, abs=1e-3)
    assert high["strain_min_nm"] == pytest.approx(7700.0)
    assert high["tool_life_remaining_min"] == pytest.approx(-20)


def test_build_features_values_and_column_order() -> None:
    df = _frame(ROW_M, ROW_L, ROW_H)
    out = build_features(df)

    assert list(out.columns) == FEATURES
    assert out.index.equals(df.index)
    for col in FEATURES_DERIVED:
        assert pd.api.types.is_float_dtype(out[col]), col

    assert out.loc["r0", "delta_t_k"] == pytest.approx(8.3)
    assert out.loc["r0", "power_w"] == pytest.approx(7174.6646, abs=1e-3)
    assert out.loc["r0", "strain_min_nm"] == pytest.approx(7322.0)
    assert out.loc["r1", "power_w"] == pytest.approx(6283.1853, abs=1e-3)
    assert out.loc["r2", "power_w"] == pytest.approx(5131.2680, abs=1e-3)
    assert out.loc["r2", "strain_min_nm"] == pytest.approx(7700.0)


def test_build_features_variant_mapping() -> None:
    out = build_features(_frame(ROW_L, ROW_M, ROW_H))
    assert out["variant_code"].tolist() == [0, 1, 2]


def test_build_features_does_not_mutate_input() -> None:
    df = _frame(ROW_M, ROW_L, ROW_H)
    for col, value in LEAKAGE_VALUES.items():
        df[col] = value
    before = df.copy()
    build_features(df)
    pd.testing.assert_frame_equal(df, before)


def test_build_features_excludes_leakage_columns() -> None:
    df = _frame(ROW_M)
    for col, value in LEAKAGE_VALUES.items():
        df[col] = value
    out = build_features(df)
    assert list(out.columns) == FEATURES
    assert not set(LEAKAGE_COLUMNS) & set(out.columns)


def test_build_features_missing_column_raises() -> None:
    df = _frame(ROW_M).drop(columns=["torque_nm"])
    with pytest.raises(ValueError, match="torque_nm"):
        build_features(df)


def test_build_features_unknown_variant_raises() -> None:
    df = _frame(ROW_M, {**ROW_L, "quality_variant": "X"})
    with pytest.raises(ValueError, match="unknown quality_variant.*X"):
        build_features(df)


def test_derive_and_build_features_agree() -> None:
    out = build_features(_frame(ROW_M))
    single = derive(ROW_M)
    for col in FEATURES_DERIVED:
        assert out.iloc[0][col] == pytest.approx(single[col]), col


@pytest.mark.skipif(not CLEAN_PARQUET.exists(), reason="cleaned dataset not built")
def test_real_dataset_features() -> None:
    clean = pd.read_parquet(CLEAN_PARQUET)
    out = build_features(clean)
    assert len(out) == 10_000
    assert list(out.columns) == FEATURES
    assert not out.isna().any().any()
    assert 0 < out["power_w"].min()
    assert out["power_w"].max() < 20_000
