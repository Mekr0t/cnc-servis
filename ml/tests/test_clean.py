from pathlib import Path

import clean as c
import pandas as pd
import pytest

REAL_CSV = Path(__file__).resolve().parents[2] / "data" / "raw" / "ai4i2020.csv"


def make_row(uid: int = 1, **over: object) -> dict[str, object]:
    row: dict[str, object] = {
        "UDI": uid,
        "Product ID": f"M{uid}",
        "Type": "M",
        "Air temperature [K]": 298.1 + uid * 0.1,
        "Process temperature [K]": 308.6,
        "Rotational speed [rpm]": 1500,
        "Torque [Nm]": 40.0,
        "Tool wear [min]": 10,
        "Machine failure": 0,
        "TWF": 0,
        "HDF": 0,
        "PWF": 0,
        "OSF": 0,
        "RNF": 0,
    }
    row.update(over)
    return row


def frame(*rows: dict[str, object]) -> pd.DataFrame:
    return pd.DataFrame(list(rows))


def test_rename_and_drop() -> None:
    df, _ = c.clean(frame(make_row(1)))
    assert "UDI" not in df.columns and "Product ID" not in df.columns
    assert list(df.columns) == [
        "quality_variant",
        "air_temp_k",
        "process_temp_k",
        "rotational_speed_rpm",
        "torque_nm",
        "tool_wear_min",
        "failure",
        "twf",
        "hdf",
        "pwf",
        "osf",
        "rnf",
    ]


def test_rnf_fix_and_counts() -> None:
    rows = [
        make_row(1, RNF=1),  # rnf without failure -> zeroed
        make_row(2, **{"Machine failure": 1}),  # failure without mode
        make_row(3, **{"Machine failure": 1, "TWF": 1, "HDF": 1}),  # multi-mode
        make_row(4, **{"Machine failure": 1, "RNF": 1}),  # legit rnf, kept
    ]
    df, rep = c.clean(frame(*rows))
    assert rep["decisions"]["rnf_without_failure_zeroed"] == 1
    assert rep["decisions"]["failure_without_mode_kept"] == 1
    assert rep["decisions"]["multi_mode_rows"] == 1
    assert rep["raw"]["mode_counts"]["rnf"] == 2
    assert rep["after_rnf_fix"]["mode_counts"]["rnf"] == 1
    assert rep["after_rnf_fix"]["failure_count"] == 3
    assert len(df) == 4 and df["rnf"].tolist() == [0, 0, 0, 1]


def test_missing_raises() -> None:
    df = frame(make_row(1), make_row(2))
    df.loc[0, "Torque [Nm]"] = None
    with pytest.raises(c.CleaningError, match="Missing"):
        c.clean(df)


def test_duplicate_raises() -> None:
    with pytest.raises(c.CleaningError, match="Duplicate"):
        c.clean(frame(make_row(1), make_row(1)))


@pytest.mark.parametrize(
    "over",
    [
        {"Torque [Nm]": -1.0},
        {"Air temperature [K]": 10.0},
        {"Tool wear [min]": 9999},
        {"Type": "X"},
        {"Machine failure": 2},
    ],
)
def test_range_violation_raises(over: dict[str, object]) -> None:
    with pytest.raises(c.CleaningError):
        c.clean(frame(make_row(1, **over)))


def test_bad_schema_raises() -> None:
    with pytest.raises(c.CleaningError, match="columns"):
        c.clean(frame(make_row(1)).drop(columns=["RNF"]))


@pytest.mark.skipif(not REAL_CSV.exists(), reason="raw dataset missing")
def test_real_dataset_matches_spec() -> None:
    df, rep = c.clean(pd.read_csv(REAL_CSV, encoding="utf-8-sig"))
    raw, fixed = rep["raw"], rep["after_rnf_fix"]
    assert (raw["rows"], raw["cols"]) == (10000, 14)
    assert raw["nulls"] == 0 and raw["duplicate_rows"] == 0
    assert raw["failure_count"] == 339
    assert raw["mode_counts"] == {
        "twf": 46,
        "hdf": 115,
        "pwf": 95,
        "osf": 98,
        "rnf": 19,
    }
    assert fixed["mode_counts"]["rnf"] == 1
    assert rep["decisions"] == {
        "failure_without_mode_kept": 9,
        "rnf_without_failure_zeroed": 18,
        "multi_mode_rows": 24,
        "rows_dropped": 0,
    }
    assert rep["quality_variant_counts"] == {"L": 6000, "M": 2997, "H": 1003}
    assert len(df) == 10000 and df.shape[1] == 12
