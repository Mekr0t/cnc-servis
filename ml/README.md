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
- `reports/oof_probabilities.parquet`: out-of-fold probabilities per candidate, input for the cost-based threshold (AI-05)
- `reports/figures/04_pr_curves.png`, `05_confusion_matrices.png`

The winner is chosen by CV PR-AUC (F1 as tie-breaker), never by accuracy. Test metrics use the provisional threshold 0.5.

`ml/requirements.txt` is a stopgap until `backend/requirements.txt` exists (ARCH-02). The final numbers for the documentation must be regenerated in the `trainer` container once ARCH-02 is done.

Rules:

- No numbers in documentation that the script did not generate
- `random_state=42` everywhere
- Production code belongs in `src/`, not in notebooks
