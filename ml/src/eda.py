"""Exploratory data analysis of the cleaned AI4I 2020 dataset (SPEC section 4).

data/processed/ai4i_clean.parquet -> ml/reports/figures/*.png + ml/reports/eda.json

Required visualizations (assignment: at least 2):
  01_class_and_mode_distribution.png  class imbalance + failure-mode counts
  02_speed_torque_power.png           speed x torque scatter with power isolines
Optional:
  03_wear_torque_osf.png              tool wear x torque with OSF limit curves

``eda.json`` shape (consumed by the frontend, ENG-08, and ``GET /analytics/dataset``).
Keys are sorted, floats rounded, no timestamps; the file is deterministic::

    {
      "summary": {
        "rows": int, "failure_count": int, "failure_rate": float,
        "dummy_accuracy": float,              # accuracy of "never fails"
        "mode_counts": {"twf": int, ...},     # a row with several modes counts in each
        "failure_without_mode": int,
        "multi_mode_rows": int,
        "variant_counts": {"L": int, "M": int, "H": int},
        "failure_rate_by_variant": {"L": float, "M": float, "H": float}
      },
      "class_distribution": {
        "classes": [{"label": "no failure"|"failure", "failure": 0|1,
                     "count": int, "percent": float}, ...],
        "modes":   [{"mode": "twf"|...|"none", "label": str, "count": int}, ...]
      },
      "speed_torque": {
        "x": "rotational_speed_rpm", "y": "torque_nm",
        "total_rows": int, "failures_included": int, "non_failures_sampled": int,
        "points": [{"rpm": float, "torque": float, "failure": 0|1, "mode": str}, ...],
        "isolines": [{"power_w": 3500, "label": str,
                      "points": [{"rpm": float, "torque": float}, ...]}, ...]
      },
      "mode_colors": {"twf": "#RRGGBB", ..., "multiple": ...,
                      "none": ..., "no_failure": ...}
    }

``mode`` of a point is one of twf/hdf/pwf/osf/rnf, ``multiple`` (several modes at once),
``none`` (failure without any mode) or ``no_failure``.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.figure import Figure

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = REPO_ROOT / "data" / "processed" / "ai4i_clean.parquet"
DEFAULT_REPORTS = REPO_ROOT / "ml" / "reports"

RANDOM_STATE = 42
MAX_POINTS = 2000
DPI = 150
FIG_WIDTH_IN = 11.0  # 11 in x 150 dpi = 1650 px
RATE_DECIMALS = 6
COORD_DECIMALS = 2
RPM_STEP = 50

MODE_COLUMNS: list[str] = ["twf", "hdf", "pwf", "osf", "rnf"]
MODE_NAMES: dict[str, str] = {
    "twf": "TWF (tool wear failure)",
    "hdf": "HDF (heat dissipation)",
    "pwf": "PWF (power failure)",
    "osf": "OSF (overstrain)",
    "rnf": "RNF (random failure)",
    "multiple": "Multiple modes",
    "none": "Failure without mode",
    "no_failure": "No failure",
}
VARIANTS: list[str] = ["L", "M", "H"]

# Okabe-Ito colorblind-safe palette; shared by all figures and exported to eda.json.
MODE_COLORS: dict[str, str] = {
    "twf": "#E69F00",
    "hdf": "#D55E00",
    "pwf": "#0072B2",
    "osf": "#009E73",
    "rnf": "#CC79A7",
    "multiple": "#000000",
    "none": "#56B4E9",
    "no_failure": "#BBBBBB",
}
INK = "#333333"

# Reference curves from the dataset documentation (power limits for PWF and the
# OSF strain limits per variant). Used for visualization ONLY - never as
# features or labels (CLAUDE.md, ML rules: leakage).
POWER_LIMITS_W: list[int] = [3500, 9000]
OSF_LIMITS_MIN_NM: dict[str, int] = {"L": 11000, "M": 12000, "H": 13000}
ISOLINE_STYLES: dict[int, str] = {3500: "--", 9000: "-."}
OSF_STYLES: dict[str, str] = {"L": ":", "M": "--", "H": "-"}


# --------------------------------------------------------------------------
# Pure chart-data functions (no plotting, no I/O)
# --------------------------------------------------------------------------


def mode_label(df: pd.DataFrame) -> pd.Series:
    """Per-row label: single mode name, 'multiple', 'none' or 'no_failure'."""
    n_modes = df[MODE_COLUMNS].sum(axis=1)
    first = df[MODE_COLUMNS].idxmax(axis=1)
    label = pd.Series("no_failure", index=df.index, dtype=object)
    failed = df["failure"] == 1
    label[failed & (n_modes == 0)] = "none"
    label[failed & (n_modes == 1)] = first[failed & (n_modes == 1)]
    label[n_modes > 1] = "multiple"
    return label


def dataset_summary(df: pd.DataFrame) -> dict[str, Any]:
    rows = len(df)
    n_fail = int(df["failure"].sum())
    n_modes = df[MODE_COLUMNS].sum(axis=1)
    by_variant = df.groupby("quality_variant")["failure"].agg(["sum", "size"])
    return {
        "rows": rows,
        "failure_count": n_fail,
        "failure_rate": round(n_fail / rows, RATE_DECIMALS),
        "dummy_accuracy": round((rows - n_fail) / rows, RATE_DECIMALS),
        "mode_counts": {m: int(df[m].sum()) for m in MODE_COLUMNS},
        "failure_without_mode": int(((df["failure"] == 1) & (n_modes == 0)).sum()),
        "multi_mode_rows": int((n_modes > 1).sum()),
        "variant_counts": {v: int(by_variant.loc[v, "size"]) for v in VARIANTS},
        "failure_rate_by_variant": {
            v: round(
                float(by_variant.loc[v, "sum"]) / float(by_variant.loc[v, "size"]),
                RATE_DECIMALS,
            )
            for v in VARIANTS
        },
    }


def class_distribution(df: pd.DataFrame) -> dict[str, Any]:
    """Data for figure 1: class counts/percentages and failure-mode counts."""
    rows = len(df)
    n_fail = int(df["failure"].sum())
    classes: list[dict[str, Any]] = [
        {"label": "no failure", "failure": 0, "count": rows - n_fail},
        {"label": "failure", "failure": 1, "count": n_fail},
    ]
    for c in classes:
        c["percent"] = round(100.0 * int(c["count"]) / rows, 2)
    summ = dataset_summary(df)
    modes: list[dict[str, Any]] = [
        {"mode": m, "label": MODE_NAMES[m], "count": summ["mode_counts"][m]}
        for m in MODE_COLUMNS
    ]
    modes.append(
        {
            "mode": "none",
            "label": MODE_NAMES["none"],
            "count": summ["failure_without_mode"],
        }
    )
    return {"classes": classes, "modes": modes}


def sample_points(
    df: pd.DataFrame, max_points: int = MAX_POINTS, seed: int = RANDOM_STATE
) -> pd.DataFrame:
    """All failures + a sample of non-failures stratified by variant (<= max_points)."""
    failures = df[df["failure"] == 1]
    rest = df[df["failure"] == 0]
    budget = max(max_points - len(failures), 0)
    if budget >= len(rest):
        sampled = rest
    elif budget == 0:
        sampled = rest.iloc[0:0]
    else:
        frac = budget / len(rest)
        parts = [
            g.sample(n=math.floor(len(g) * frac), random_state=seed)
            for _, g in rest.groupby("quality_variant", sort=True)
        ]
        sampled = pd.concat(parts)
    out = pd.concat([failures, sampled]).sort_index()
    return out.head(max_points) if len(out) > max_points else out


def power_isoline(
    power_w: float, rpm_grid: np.ndarray | list[float]
) -> list[dict[str, float]]:
    """Torque [Nm] giving a constant power: torque = P * 60 / (2 pi rpm)."""
    rpm = np.asarray(rpm_grid, dtype=float)
    torque = power_w * 60.0 / (2.0 * math.pi * rpm)
    return [
        {
            "rpm": round(float(r), COORD_DECIMALS),
            "torque": round(float(t), COORD_DECIMALS),
        }
        for r, t in zip(rpm, torque, strict=True)
    ]


def rpm_grid(df: pd.DataFrame, step: int = RPM_STEP) -> np.ndarray:
    lo = math.floor(df["rotational_speed_rpm"].min() / step) * step
    hi = math.ceil(df["rotational_speed_rpm"].max() / step) * step
    return np.arange(lo, hi + step, step, dtype=float)


def speed_torque_data(
    df: pd.DataFrame, max_points: int = MAX_POINTS, seed: int = RANDOM_STATE
) -> dict[str, Any]:
    """Data for figure 2: sampled points and power isolines."""
    pts = sample_points(df, max_points, seed)
    labels = mode_label(pts)
    points = [
        {
            "rpm": float(r),
            "torque": round(float(t), 1),
            "failure": int(f),
            "mode": str(m),
        }
        for r, t, f, m in zip(
            pts["rotational_speed_rpm"],
            pts["torque_nm"],
            pts["failure"],
            labels,
            strict=True,
        )
    ]
    grid = rpm_grid(df)
    n_fail = int(pts["failure"].sum())
    return {
        "x": "rotational_speed_rpm",
        "y": "torque_nm",
        "total_rows": len(df),
        "failures_included": n_fail,
        "non_failures_sampled": len(pts) - n_fail,
        "points": points,
        "isolines": [
            {
                "power_w": p,
                "label": f"P = {p:,} W".replace(",", " "),
                "points": power_isoline(p, grid),
            }
            for p in POWER_LIMITS_W
        ],
    }


def build_eda(df: pd.DataFrame) -> dict[str, Any]:
    return {
        "summary": dataset_summary(df),
        "class_distribution": class_distribution(df),
        "speed_torque": speed_torque_data(df),
        "mode_colors": dict(MODE_COLORS),
    }


# --------------------------------------------------------------------------
# Plotting
# --------------------------------------------------------------------------


def _style(ax: Axes) -> None:
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(True, color="#E5E5E5", linewidth=0.6)
    ax.set_axisbelow(True)


def _fmt(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def plot_class_and_modes(df: pd.DataFrame) -> Figure:
    data = class_distribution(df)
    summ = dataset_summary(df)
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(FIG_WIDTH_IN, 5.4), gridspec_kw={"width_ratios": [1, 1.5]}
    )
    classes = data["classes"]
    colors = [MODE_COLORS["no_failure"], MODE_COLORS["hdf"]]
    bars = ax1.bar(
        [c["label"] for c in classes], [c["count"] for c in classes], color=colors
    )
    top = max(c["count"] for c in classes)
    for bar, c in zip(bars, classes, strict=True):
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            c["count"] + top * 0.015,
            f"{_fmt(c['count'])}\n({c['percent']:.2f} %)",
            ha="center",
            va="bottom",
            fontsize=11,
            color=INK,
        )
    ax1.set_ylim(0, top * 1.18)
    ax1.set_ylabel("Number of records [-]")
    ax1.set_title("Class imbalance (machine failure)", fontsize=12)
    _style(ax1)

    modes = data["modes"]
    labels = [m["label"] for m in modes][::-1]
    counts = [m["count"] for m in modes][::-1]
    cols = [MODE_COLORS[m["mode"]] for m in modes][::-1]
    bars2 = ax2.barh(labels, counts, color=cols)
    for bar, n in zip(bars2, counts, strict=True):
        ax2.text(
            n + max(counts) * 0.01,
            bar.get_y() + bar.get_height() / 2,
            str(n),
            va="center",
            fontsize=11,
            color=INK,
        )
    ax2.set_xlim(0, max(counts) * 1.12)
    ax2.set_xlabel("Number of records [-]")
    ax2.set_title("Failure modes (rows with several modes count in each)", fontsize=12)
    _style(ax2)

    fig.suptitle("AI4I 2020: class and failure-mode distribution", fontsize=15, y=0.98)
    fig.text(
        0.5,
        0.90,
        f"A dummy 'never fails' classifier already reaches "
        f"{summ['dummy_accuracy'] * 100:.1f} % accuracy, so accuracy alone is "
        "meaningless; we report F1 and PR-AUC.",
        ha="center",
        fontsize=11,
        color=INK,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.89))
    return fig


def _mode_scatter(ax: Axes, x: str, y: str, pts: pd.DataFrame) -> None:
    labels = mode_label(pts)
    bg = pts[labels == "no_failure"]
    ax.scatter(
        bg[x],
        bg[y],
        s=8,
        color=MODE_COLORS["no_failure"],
        alpha=0.45,
        linewidths=0,
        label=f"{MODE_NAMES['no_failure']} (sample of {_fmt(len(bg))})",
        zorder=2,
    )
    for key in [*MODE_COLUMNS, "multiple", "none"]:
        sub = pts[labels == key]
        if sub.empty:
            continue
        ax.scatter(
            sub[x],
            sub[y],
            s=28,
            color=MODE_COLORS[key],
            edgecolors="white",
            linewidths=0.5,
            label=f"{MODE_NAMES[key]} ({len(sub)})",
            zorder=3,
        )


def plot_speed_torque(df: pd.DataFrame) -> Figure:
    pts = sample_points(df)
    data = speed_torque_data(df)
    fig, ax = plt.subplots(figsize=(FIG_WIDTH_IN, 6.6))
    _mode_scatter(ax, "rotational_speed_rpm", "torque_nm", pts)
    for iso in data["isolines"]:
        ax.plot(
            [p["rpm"] for p in iso["points"]],
            [p["torque"] for p in iso["points"]],
            color=INK,
            linestyle=ISOLINE_STYLES[iso["power_w"]],
            linewidth=1.5,
            label=f"{iso['label']} (documented limit)",
            zorder=4,
        )
    ax.set_xlim(
        df["rotational_speed_rpm"].min() - 50, df["rotational_speed_rpm"].max() + 50
    )
    ax.set_ylim(max(df["torque_nm"].min() - 2, 0), df["torque_nm"].max() + 3)
    ax.set_xlabel("Rotational speed [rpm]")
    ax.set_ylabel("Torque [Nm]")
    ax.set_title(
        f"Rotational speed vs. torque: all {data['failures_included']} failures by "
        f"mode, {_fmt(data['non_failures_sampled'])} sampled non-failures",
        fontsize=13,
    )
    ax.legend(loc="upper right", fontsize=9.5, framealpha=0.95)
    _style(ax)
    fig.tight_layout()
    return fig


def plot_wear_torque(df: pd.DataFrame) -> Figure:
    pts = sample_points(df)
    fig, ax = plt.subplots(figsize=(FIG_WIDTH_IN, 6.6))
    _mode_scatter(ax, "tool_wear_min", "torque_nm", pts)
    wear = np.linspace(
        max(df["tool_wear_min"].min(), 1.0), df["tool_wear_min"].max(), 300
    )
    for v, lim in OSF_LIMITS_MIN_NM.items():
        ax.plot(
            wear,
            lim / wear,
            color=INK,
            linestyle=OSF_STYLES[v],
            linewidth=1.5,
            label=f"OSF limit, variant {v}: wear x torque = {_fmt(lim)} minNm",
            zorder=4,
        )
    ax.set_xlim(-5, df["tool_wear_min"].max() + 5)
    ax.set_ylim(max(df["torque_nm"].min() - 2, 0), df["torque_nm"].max() + 3)
    ax.set_xlabel("Tool wear [min]")
    ax.set_ylabel("Torque [Nm]")
    ax.set_title(
        "Tool wear vs. torque with documented overstrain (OSF) limits", fontsize=13
    )
    # Legend below the axes so it does not cover the data or the limit curves.
    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, -0.12),
        ncol=3,
        fontsize=9.5,
        framealpha=0.95,
    )
    _style(ax)
    fig.tight_layout()
    return fig


# --------------------------------------------------------------------------
# I/O
# --------------------------------------------------------------------------


def save_figure(fig: Figure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=DPI, metadata={"Software": None})
    plt.close(fig)


def run(input_path: Path, reports_dir: Path) -> dict[str, Any]:
    df = pd.read_parquet(input_path)
    eda = build_eda(df)
    figures = reports_dir / "figures"
    save_figure(
        plot_class_and_modes(df), figures / "01_class_and_mode_distribution.png"
    )
    save_figure(plot_speed_torque(df), figures / "02_speed_torque_power.png")
    save_figure(plot_wear_torque(df), figures / "03_wear_torque_osf.png")
    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / "eda.json").write_text(
        json.dumps(eda, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return eda


def main() -> None:
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    p.add_argument("--reports-dir", type=Path, default=DEFAULT_REPORTS)
    a = p.parse_args()
    if not a.input.exists():
        raise SystemExit(f"{a.input} not found; run `python ml/src/clean.py` first")
    eda = run(a.input, a.reports_dir)
    n = len(eda["speed_torque"]["points"])
    print(f"eda: {eda['summary']['rows']} rows, {n} scatter points -> {a.reports_dir}")


if __name__ == "__main__":
    main()
