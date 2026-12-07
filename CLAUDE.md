# CLAUDE.md — CNC Servis

An information system for a service company with a fleet of CNC milling machines, with a **predictive** maintenance module (ML prediction of a failure and its type) and a **prescriptive** one (recommending an action by risk, cost, time and priority). University assignment 2, a team of 4, submission ~18 Dec 2026.

`AGENTS.md` points here for non-Claude agents, so this file is the single source of project instructions.

- **What we are building:** `docs/SPEC.md` (source of truth: data model, API, ML, prescription, simulator, UI)
- **Why and when:** `docs/PLAN.md` (mapping to the assignment, schedule, roles, demo)
- **Decisions:** `docs/adr/`
- **How the team works:** `CONTRIBUTING.md`

If a change would weaken any point of the assignment (table below), stop and ask.

## Assignment → solution

| Requirement | Solution | Where |
|---|---|---|
| Dataset ≥ 1 000 records, cleaning, analysis, 2 visualizations | AI4I 2020 (10 000), `clean.py`, `eda.py` | `ml/`, `data/` |
| 2 ML algorithms + comparison by metrics | Random Forest vs. XGBoost (+ LogReg baseline); F1, PR-AUC, Recall, Precision, Accuracy vs. dummy | `ml/src/train.py` |
| ≥ 3 action types, ≥ 2 factors, rationale | 8 actions in 5 types; risk × cost × time × priority; textual `rationale` | `backend/app/services/prescriptive/` |
| API, frontend, storage in a DB, hosted on Azure | FastAPI `/api/v1`, React, PostgreSQL; Azure Container Apps + Azure PostgreSQL (ADR 0004) | `backend/`, `frontend/`, `infra/azure/` |
| Documentation | Markdown chapters → PDF | `docs/report/` |

## Architecture

```text
simulator ──POST /api/v1/machines/{id}/readings──▶ api (FastAPI :8000) ──▶ db (PostgreSQL :5433→5432)
                                                   │ app/ml: features → model (ml/artifacts/current)
                                                   │ app/services/prescriptive: engine (pure function)
web (nginx :8080) ── /api/* proxy ─────────────────┘   + built React SPA
trainer (profile train) ── ml/src/train.py → ml/artifacts/current/
```

The API, simulator and trainer use **one image** from `backend/Dockerfile` (targets `api`, `trainer`).

Production runs the same containers on Azure Container Apps + Azure PostgreSQL Flexible Server (ADR 0004).

## Commands

```bash
cp .env.example .env                                   # once after cloning
docker compose up --build                              # the whole demo: http://localhost:8080, Swagger :8000/docs
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build   # dev: db + api (reload) + simulator
cd frontend && npm install && npm run dev              # FE dev server :5173 on sample data (no API needed)
npm run dev -- --mode live                             # FE dev server against the API (proxy /api → :8000)
npm run gen:api                                        # TS types from http://localhost:8000/openapi.json
docker compose exec api pytest                         # backend tests (own DB <name>_test, created on first run)
docker compose exec api ruff check . && docker compose exec api ruff format --check .
docker compose exec api alembic revision --autogenerate -m "description"   # new migration
docker compose --profile train run --rm trainer        # retrain the model → ml/artifacts/current/
docker compose cp scripts/smoke_test.py api:/tmp/smoke_test.py && docker compose exec api python /tmp/smoke_test.py   # end-to-end demo check through the API
docker compose down -v                                 # delete the DB too (clean start)
```

## Structure

```text
backend/app/
  main.py, core/ (config, db), models/ (SQLAlchemy), schemas/ (Pydantic), api/v1/ (routers)
  services/ (prediction_service, recommendation_service, work_order_service)
  services/prescriptive/ (engine.py, config.py, rationale.py)
  ml/ (features.py ← the ONLY place features are computed, inference.py, registry.py)
  sim/ (generator.py, runner.py), seed/
backend/alembic/, backend/tests/
frontend/src/ pages/, components/, api/ (client + generated schema.d.ts), twin/ (3D twin), lib/
ml/ src/ (clean, eda, train, evaluate), notebooks/, artifacts/current/, reports/
data/raw/ai4i2020.csv (do not edit)   docs/ PLAN, SPEC, BACKLOG, adr/, report/
infra/azure/ (deploy.sh, README.md)   scripts/smoke_test.py (end-to-end check)   AGENTS.md (pointer to this file)
```

## Conventions

- **Language:** English for code, identifiers, JSON keys, commits, UI texts, README and technical docs (SPEC, ADRs). The final report is in **Slovak** (team decision, 7 Dec).
- **Python:** 3.12, type hints everywhere, Pydantic v2, SQLAlchemy 2.0 style (`select()`, `Mapped[]`), synchronous sessions. Routers are thin, logic belongs in `services/`. Ruff (lint + format).
- **API:** prefix `/api/v1`, `snake_case`, errors `{"detail": ...}`. Every endpoint has a `response_model`. A contract change = a PR approved by the architect and FE.
- **DB:** schema changes **only** through a new Alembic migration; never edit an already merged migration. Enums per SPEC §2.
- **TypeScript:** strict, no `any`. API types only from `src/api/schema.d.ts` (generated, never edit by hand). Data through TanStack Query hooks in `src/api/`. Every screen handles loading, error and empty states.
- **Units:** API/DB in K, rpm, Nm, min, W, €. The UI shows °C.
- **Tests:** new logic in `services/`, `ml/` or `sim/` = a new unit test. The prescriptive engine must pass scenarios S1–S6 (SPEC §5.6).

## ML rules

- Features only via `app/ml/features.py` (`build_features`, `derive`). Training and the API call the same function.
- **Leakage:** `twf, hdf, pwf, osf, rnf` are never features of the binary model. The dataset generation rules (ΔT < 8.6 K…) are used only in the simulator and for checks, not as features or labels.
- Accuracy is never reported without the dummy baseline (96.6 %). The main metrics are F1 and PR-AUC.
- The threshold is not 0.5; it is taken from `metadata.json` (chosen by cost).
- `random_state=42`. No numbers in the documentation that a script did not generate.
- After changing the `scikit-learn`/`xgboost`/`numpy` version, retrain the model.

## Prescriptive engine

- `engine.recommend(...)` is a pure function: no DB, HTTP or `datetime.now()` (time is passed as a parameter). Persistence and deduplication are handled by `recommendation_service`.
- Parameters (prices, effectiveness, priority thresholds) are in `config.py` and in the catalog seed. Do not repeat magic numbers in code.
- Every recommendation must have a `rationale` (a one-sentence explanation in English) and `factors` (a breakdown of risk, cost, benefit, deadline).

## How to work (for Claude Code)

1. Before a change, read the relevant section of `docs/SPEC.md` and the issue. If SPEC and the request contradict each other, ask; do not invent.
2. Propose a short plan, then work in small steps. One branch = one issue.
3. After a change, run the tests and linter for the affected part; for FE `npm run typecheck && npm run lint && npm run build`.
4. When changing the API, DB or configuration, update SPEC and `.env.example` in the same PR.
5. Do not add dependencies without a reason in the PR description. Do not edit `data/raw/`, merged migrations or `schema.d.ts` by hand.
6. Do not commit `.env`, secrets, large files (> 20 MB) or notebook outputs.

## Known pitfalls

- **Windows/CRLF:** `entrypoint.sh` with CRLF causes a "no such file or directory" error in the container. `.gitattributes` enforces LF; if it happens, `git add --renormalize .`.
- **BOM in the CSV:** read with `pd.read_csv(..., encoding="utf-8-sig")`, otherwise the first column is named `﻿UDI`.
- **Port 5432 taken** by a local Postgres: that is why we map `5433`.
- **Model does not load** after a library change: retrain via `trainer`, never train outside Docker into `artifacts/current/`.
- **The simulator floods the DB** if it runs for long: `SIM_ENABLED=false` or `docker compose down -v`.
- **Hot reload on Windows bind mounts** may miss changes: Vite `server.watch.usePolling`, or run the FE natively.
- **TWF has a low recall:** this is a property of the data (random failure at 200–240 min), not a bug. The tool-life rule handles it (ADR 0003).
- **Azure, PostgreSQL TLS:** the managed server requires TLS, so `DATABASE_URL` needs `?sslmode=require`, otherwise the api cannot connect.
- **Azure, model baked into the image:** the api image contains `ml/artifacts/current`, so after retraining you must rebuild and redeploy the image (the local bind mount hides this).
- **Azure, credit:** stop the PostgreSQL server and the simulator app when not demoing, and delete the resource group `rg-cnc-servis` after grading.
