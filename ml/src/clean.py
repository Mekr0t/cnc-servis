"""Clean the AI4I 2020 dataset (SPEC section 4.1).

data/raw/ai4i2020.csv -> data/processed/ai4i_clean.parquet + ml/reports/cleaning.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RAW = REPO_ROOT / "data" / "raw" / "ai4i2020.csv"
DEFAULT_OUT = REPO_ROOT / "data" / "processed" / "ai4i_clean.parquet"
DEFAULT_REPORT = REPO_ROOT / "ml" / "reports" / "cleaning.json"

RAW_COLUMNS: list[str] = [
    "UDI",
    "Product ID",
    "Type",
    "Air temperature [K]",
    "Process temperature [K]",
    "Rotational speed [rpm]",
    "Torque [Nm]",
    "Tool wear [min]",
    "Machine failure",
    "TWF",
    "HDF",
    "PWF",
    "OSF",
    "RNF",
]
RENAME: dict[str, str] = {
    "Type": "quality_variant",
    "Air temperature [K]": "air_temp_k",
    "Process temperature [K]": "process_temp_k",
    "Rotational speed [rpm]": "rotational_speed_rpm",
    "Torque [Nm]": "torque_nm",
    "Tool wear [min]": "tool_wear_min",
    "Machine failure": "failure",
    "TWF": "twf",
    "HDF": "hdf",
    "PWF": "pwf",
    "OSF": "osf",
    "RNF": "rnf",
}
DROP_COLUMNS: list[str] = ["UDI", "Product ID"]
MODE_COLUMNS: list[str] = ["twf", "hdf", "pwf", "osf", "rnf"]
FLAG_COLUMNS: list[str] = ["failure", *MODE_COLUMNS]
NUMERIC_COLUMNS: list[str] = [
    "air_temp_k",
    "process_temp_k",
    "rotational_speed_rpm",
    "torque_nm",
    "tool_wear_min",
]
VARIANTS: list[str] = ["L", "M", "H"]

# Plausible physical bounds (inclusive), checked against the real data.
BOUNDS: dict[str, tuple[float, float]] = {
    "air_temp_k": (270.0, 330.0),
    "process_temp_k": (280.0, 340.0),
    "rotational_speed_rpm": (500.0, 5000.0),
    "torque_nm": (0.0, 200.0),
    "tool_wear_min": (0.0, 500.0),
}
RATE_DECIMALS = 6
CSV_ENCODING = "utf-8-sig"


class CleaningError(ValueError):
    """Raised when a hard data invariant is violated."""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _profile(df: pd.DataFrame) -> dict[str, Any]:
    """Counts describing the frame at one point of the pipeline."""
    out: dict[str, Any] = {
        "rows": len(df),
        "cols": int(df.shape[1]),
        "nulls": int(df.isna().sum().sum()),
        "duplicate_rows": int(df.duplicated().sum()),
    }
    if "failure" in df.columns:
        n = int(df["failure"].sum())
        out["failure_count"] = n
        out["failure_rate"] = round(n / len(df), RATE_DECIMALS) if len(df) else 0.0
        out["mode_counts"] = {
            m: int(df[m].sum()) for m in MODE_COLUMNS if m in df.columns
        }
    return out


def _check_schema(df: pd.DataFrame) -> None:
    if list(df.columns) != RAW_COLUMNS:
        raise CleaningError(
            f"Unexpected columns: {list(df.columns)}; expected {RAW_COLUMNS}"
        )


def _check_domains(df: pd.DataFrame) -> None:
    bad_variant = sorted(set(df["quality_variant"].unique()) - set(VARIANTS))
    if bad_variant:
        raise CleaningError(f"quality_variant outside {VARIANTS}: {bad_variant}")
    for col in FLAG_COLUMNS:
        bad = sorted(set(df[col].unique()) - {0, 1})
        if bad:
            raise CleaningError(f"{col} must be 0/1, found {bad}")
    for col, (lo, hi) in BOUNDS.items():
        cmin, cmax = df[col].min(), df[col].max()
        if cmin < lo or cmax > hi:
            raise CleaningError(f"{col} outside [{lo}, {hi}]: min={cmin}, max={cmax}")


def clean(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Validate, rename and fix the raw frame. Returns (clean frame, report)."""
    _check_schema(raw)
    renamed = raw.rename(columns=RENAME)
    report: dict[str, Any] = {"raw": _profile(renamed)}

    df = renamed.drop(columns=DROP_COLUMNS)
    report["after_rename_drop"] = _profile(df)

    # Hard invariants: nothing is imputed or dropped, so any violation is fatal.
    if report["raw"]["nulls"]:
        raise CleaningError(f"Missing values found: {report['raw']['nulls']}")
    if report["after_rename_drop"]["duplicate_rows"]:
        raise CleaningError(
            f"Duplicate rows found: {report['after_rename_drop']['duplicate_rows']}"
        )
    _check_domains(df)

    modes_sum = df[MODE_COLUMNS].sum(axis=1)
    rnf_without_failure = (df["rnf"] == 1) & (df["failure"] == 0)
    report["decisions"] = {
        "failure_without_mode_kept": int(
            ((df["failure"] == 1) & (modes_sum == 0)).sum()
        ),
        "rnf_without_failure_zeroed": int(rnf_without_failure.sum()),
        "multi_mode_rows": int((modes_sum > 1).sum()),
        "rows_dropped": 0,
    }
    df = df.copy()
    df.loc[rnf_without_failure, "rnf"] = 0
    report["after_rnf_fix"] = _profile(df)

    report["quality_variant_counts"] = {
        v: int((df["quality_variant"] == v).sum()) for v in VARIANTS
    }
    report["numeric_ranges"] = {
        c: {"min": float(df[c].min()), "max": float(df[c].max())}
        for c in NUMERIC_COLUMNS
    }
    report["bounds"] = {c: list(b) for c, b in BOUNDS.items()}
    report["final"] = _profile(df)
    return df.reset_index(drop=True), report


def run(raw_path: Path, out_path: Path, report_path: Path) -> dict[str, Any]:
    raw = pd.read_csv(raw_path, encoding=CSV_ENCODING)
    df, report = clean(raw)
    report = {"source_sha256": _sha256(raw_path), **report}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out_path, engine="pyarrow", index=False)
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return report


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", type=Path, default=DEFAULT_RAW)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    a = p.parse_args()
    r = run(a.raw, a.out, a.report)
    print(f"cleaned {r['final']['rows']} rows -> {a.out}; report -> {a.report}")


if __name__ == "__main__":
    main()
