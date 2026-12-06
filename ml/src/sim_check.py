"""Compare the simulator's normal mode with AI4I 2020 (SPEC section 6).

Simulates 6 machines x 5,000 cycles (seed 42) and writes ml/reports/sim_check.json.

Run from the repository root:
    PYTHONPATH=backend python ml/src/sim_check.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from app.sim.generator import VARIANTS, initial_state, step

SEED = 42
MACHINES = 6
CYCLES = 5000

ROOT = Path(__file__).resolve().parents[2]
CSV = ROOT / "data" / "raw" / "ai4i2020.csv"
OUT = ROOT / "ml" / "reports" / "sim_check.json"

AI4I_COLUMNS = [
    "Air temperature [K]",
    "Process temperature [K]",
    "Rotational speed [rpm]",
    "Torque [Nm]",
]


def simulate() -> pd.DataFrame:
    rng = np.random.default_rng(SEED)
    frames = []
    for m in range(MACHINES):
        variant = VARIANTS[m % len(VARIANTS)]
        state = initial_state(variant, rng)
        rows = []
        for _ in range(CYCLES):
            state, reading = step(state, "normal", variant, rng)
            rows.append(reading)
        frames.append(pd.DataFrame(rows))
    return pd.concat(frames, ignore_index=True)


def summarize(
    air: pd.Series, process: pd.Series, speed: pd.Series, torque: pd.Series
) -> dict[str, float]:
    delta = process - air
    return {
        "air_mean": float(air.mean()),
        "air_std": float(air.std()),
        "process_mean": float(process.mean()),
        "process_std": float(process.std()),
        "delta_t_mean": float(delta.mean()),
        "delta_t_std": float(delta.std()),
        "speed_mean": float(speed.mean()),
        "speed_std": float(speed.std()),
        "torque_mean": float(torque.mean()),
        "torque_std": float(torque.std()),
        "speed_torque_corr": float(speed.corr(torque)),
    }


def main() -> None:
    real = pd.read_csv(CSV, encoding="utf-8-sig")
    ai4i = summarize(*(real[c] for c in AI4I_COLUMNS))
    sim_df = simulate()
    sim = summarize(
        sim_df["air_temp_k"],
        sim_df["process_temp_k"],
        sim_df["rotational_speed_rpm"],
        sim_df["torque_nm"],
    )
    report = {
        "seed": SEED,
        "machines": MACHINES,
        "cycles_per_machine": CYCLES,
        "ai4i_rows": len(real),
        "metrics": {
            k: {"ai4i": round(ai4i[k], 4), "sim": round(sim[k], 4)} for k in ai4i
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for k, v in report["metrics"].items():
        print(f"{k:20s} ai4i={v['ai4i']:10.4f} sim={v['sim']:10.4f}")


if __name__ == "__main__":
    main()
