# ML

Owner: Roman Šafranko (AI expert). Specification: [`../docs/SPEC.md`](../docs/SPEC.md) §4.

```text
ml/
├── notebooks/          # exploration only (EDA, experiments); clear outputs before committing
├── src/
│   ├── clean.py        # data/raw → data/processed + reports/cleaning.json
│   ├── eda.py          # 2 required visualizations → reports/figures + reports/eda.json
│   ├── train.py        # model comparison, threshold, export to artifacts/current
│   └── evaluate.py     # metrics, confusion matrices, PR curves → reports/metrics.json
├── artifacts/current/  # model_binary.joblib, model_modes.joblib, metadata.json (committed)
└── reports/            # metrics.json, eda.json, cleaning.json, figures/*.png
```

Features are computed **only** in `backend/app/ml/features.py`; `train.py` imports them (`PYTHONPATH` includes `backend/`).

Running in Docker (same library versions as the API):

```bash
docker compose --profile train run --rm trainer                      # train.py
docker compose --profile train run --rm trainer python ml/src/eda.py
```

## Training and comparison (`train.py`)

Locally (from the repo root, Python 3.12; `train.py` adds `backend/` to `sys.path` itself):

```bash
pip install -r ml/requirements.txt -r ml/requirements-dev.txt
python ml/src/clean.py        # once: creates data/processed/ai4i_clean.parquet
python ml/src/train.py        # a few minutes; --quick = tiny grid, 3 folds
```

Outputs (nothing is written to `artifacts/`):

- `reports/metrics.json`: CV (out-of-fold) and test metrics, recall per failure mode, PR-curve points, winner and selection rule
- `reports/oof_probabilities.parquet`: out-of-fold probabilities per candidate, input for the cost-based threshold; the winner also has a `<winner>_calibrated` column
- `reports/figures/04_pr_curves.png`, `05_confusion_matrices.png`, `06_cost_vs_threshold.png`, `07_calibration.png`

The winner is chosen by CV PR-AUC (F1 as tie-breaker), never by accuracy. The algorithm comparison (all candidates) is made at threshold 0.5; the deployed threshold is chosen separately (next section).

## Threshold and calibration (`threshold.py`, AI-05)

Done in `train.py` for the winner, on out-of-fold (OOF) probabilities of the training set; the test set is only reported, never used for a choice.

1. **Calibration:** the winner is wrapped in `CalibratedClassifierCV(method="isotonic")` and its OOF probabilities are computed with the same outer CV splitter. The calibrated model is used iff its OOF Brier score is strictly lower (`threshold.calibration_rule`).
2. **Threshold:** minimum of `FN * C_FN + FP * C_FP` over the grid 0.01..0.99 on the OOF probabilities of the chosen variant (`C_FN` = EUR 1,500, `C_FP` = EUR 100, defined only in `threshold.py`). Predicted positive means `proba >= threshold`; ties go to the largest threshold.
3. **Where it is written:** `reports/metrics.json` key `threshold` (`value`, `calibration`, `theoretical`, Brier before/after, OOF cost, cost `curve`, `test` metrics at the chosen threshold), the calibrated OOF probabilities in `oof_probabilities.parquet`, and figures `06_cost_vs_threshold.png` and `07_calibration.png`. AI-07 copies `value` and `calibration` into `metadata.json`.

### For the documentation

The default threshold of 0.5 is not suitable because a missed failure (EUR 1,500) costs 15 times more than a false alarm (EUR 100), so the cost-based threshold of 0.19 lowers the out-of-fold expected cost on the training set from EUR 84,100 at 0.5 to EUR 66,900 (never raising an alarm would cost EUR 406,500); on the test set it gives precision 0.7671, recall 0.8235 and F1 0.7943. The theoretical optimum for perfectly calibrated probabilities is 0.0625; the cost curve is fairly flat around its minimum (EUR 74,400 at 0.06, EUR 70,500 at 0.10, EUR 66,900 at 0.19), so the empirical choice differs from it by only a modest cost. Isotonic calibration was kept because it lowered the out-of-fold Brier score from 0.0089 to 0.0077 (test set, reporting only: 0.0099 to 0.0079).

`ml/requirements.txt` is a stopgap until `backend/requirements.txt` exists (ARCH-02). The final numbers for the documentation must be regenerated in the `trainer` container once ARCH-02 is done.

Rules:

- No numbers in documentation that the script did not generate
- `random_state=42` everywhere
- Production code belongs in `src/`, not in notebooks

## Simulator generator

`backend/app/sim/generator.py` is the pure telemetry generator for the fleet simulator (SPEC §6). `ml/src/sim_check.py` simulates normal mode (6 machines × 5,000 cycles, seed 42) and compares it with `data/raw/ai4i2020.csv`:

```bash
PYTHONPATH=backend python ml/src/sim_check.py     # writes reports/sim_check.json
```

| Metric | AI4I | Simulator |
|---|---|---|
| air mean / std (K) | 300.005 / 2.000 | 299.671 / 2.125 |
| process mean / std (K) | 310.006 / 1.484 | 309.762 / 1.537 |
| ΔT mean / std (K) | 10.001 / 1.001 | 10.091 / 1.036 |
| speed mean / std (rpm) | 1538.8 / 179.3 | 1540.6 / 179.0 |
| torque mean / std (Nm) | 39.99 / 9.97 | 39.97 / 10.01 |
| speed–torque correlation | -0.875 | -0.893 |

The air temperature AR(1) (phi 0.995) mixes slowly, so its mean varies noticeably between short runs.
