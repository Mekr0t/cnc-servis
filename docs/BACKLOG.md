# Backlog

> Generated from `scripts/backlog.json` (`python scripts/create_issues.py --markdown docs/BACKLOG.md`).
> Do not edit by hand: change the JSON and regenerate. The live task status is on the GitHub Project board.

## Overview by role

| Role | Member | Sprint 1 | Sprint 2 | Sprint 3 | Total | must |
|---|---|---|---|---|---|---|
| AI expert | Roman Šafranko | 3 | 5 | 3 | 11 | 8 |
| Domain expert | Martin Saxa | 2 | 2 | 3 | 7 | 7 |
| Software architect | Samuel Šarkan | 5 | 4 | 4 | 13 | 11 |
| Software engineer | Jakub Spišák | 2 | 3 | 5 | 10 | 6 |

## Sprint 1 – Foundation and data

*Tue 1 Dec – Sun 6 Dec: everyone knows what they are doing and docker compose up shows something*

| Key | Task | Role | Priority | Estimate | Depends on |
|---|---|---|---|---|---|
| ARCH-01 | Set up the repo, main protection and GitHub Project | Software architect | must | S | — |
| ARCH-02 | Walking skeleton: docker compose (db, api /health, web) | Software architect | must | M | ARCH-01 |
| ARCH-03 | DB schema v1, Alembic migration and seed | Software architect | must | M | ARCH-02, DOM-02 |
| ARCH-04 | CI pipeline (ruff, pytest, frontend build) | Software architect | should | S | ARCH-02 |
| ARCH-05 | API contract v1 and TS type generation | Software architect | must | M | ARCH-02 |
| AI-01 | Load and clean the AI4I 2020 dataset | AI expert | must | M | — |
| AI-02 | EDA and the 2 required visualizations | AI expert | must | M | AI-01 |
| AI-03 | Feature module features.py + tests | AI expert | must | S | AI-01 |
| DOM-01 | Domain analysis and glossary | Domain expert | must | S | — |
| DOM-02 | Action catalog, cost model and seed data | Domain expert | must | M | DOM-01 |
| ENG-01 | Frontend skeleton (Vite, React, TS, routing, API client) | Software engineer | must | M | ARCH-02 |
| ENG-02 | Screen wireframes | Software engineer | should | S | — |

## Sprint 2 – Prediction and prescription

*Mon 7 Dec – Sun 13 Dec: the whole loop works end-to-end*

| Key | Task | Role | Priority | Estimate | Depends on |
|---|---|---|---|---|---|
| AI-04 | Train and compare Random Forest vs. XGBoost | AI expert | must | L | AI-03 |
| AI-05 | Cost-based threshold and probability calibration | AI expert | should | M | AI-04, DOM-02 |
| AI-06 | Failure-mode model (multi-label) | AI expert | must | M | AI-04 |
| AI-07 | Export model artifacts and metadata.json | AI expert | must | S | AI-04, AI-06 |
| AI-08 | Telemetry generator for the fleet simulator | AI expert | must | M | AI-03 |
| ARCH-06 | Inference and reading ingest in the API | Software architect | must | L | ARCH-03, AI-03, AI-07 |
| DOM-04 | Prescriptive engine implementation | Domain expert | must | L | DOM-02, AI-03 |
| DOM-05 | Validate recommendations from a practitioner's view | Domain expert | must | S | DOM-04 |
| ARCH-07 | Recommendations and work orders in the API | Software architect | must | M | ARCH-06 |
| ARCH-08 | Simulator runner as a separate container | Software architect | must | M | ARCH-06, AI-08 |
| ARCH-12 | Azure: provisioning and first deployment of the walking skeleton | Software architect | must | M | ARCH-02 |
| ENG-03 | Fleet overview (dashboard) | Software engineer | must | M | ENG-01, ARCH-05 |
| ENG-04 | Machine detail (telemetry, prediction, scenarios) | Software engineer | must | L | ENG-03 |
| ENG-05 | Recommendations and work orders in the UI | Software engineer | must | M | ENG-01, ARCH-07 |

## Sprint 3 – Added value and hand-in

*Mon 14 Dec – Fri 18 Dec: wow effect + documentation, feature freeze Wed 16 Dec*

| Key | Task | Role | Priority | Estimate | Depends on |
|---|---|---|---|---|---|
| ENG-06 | What-if simulator | Software engineer | must | M | ENG-01, ARCH-06 |
| ENG-07 | 3D digital twin of the machine | Software engineer | should | L | ENG-04 |
| ENG-08 | Models & data page | Software engineer | must | M | AI-02, AI-04, ARCH-06 |
| AI-09 | Prediction explainability (SHAP) | AI expert | should | M | AI-07, ARCH-06 |
| ARCH-09 | Closed loop, machine status and recommendation expiry | Software architect | should | S | ARCH-07, ARCH-08 |
| ARCH-10 | Integration tests and clean-clone test | Software architect | must | M | ARCH-07, ARCH-08 |
| ARCH-13 | Azure: CD pipeline and demo deployment | Software architect | must | M | ARCH-12, ARCH-10 |
| ARCH-11 | Documentation: integration into the IS | Software architect | must | M | ARCH-07 |
| AI-10 | Documentation: data and predictive maintenance | AI expert | must | M | AI-04, AI-05, AI-06 |
| DOM-07 | Documentation: prescriptive maintenance | Domain expert | must | M | DOM-05 |
| DOM-08 | Demo scenario and rehearsal | Domain expert | must | S | ARCH-10 |
| DOM-09 | Assemble the final documentation (PDF) | Domain expert | must | M | AI-10, ARCH-11, DOM-07, ENG-09 |
| ENG-09 | Documentation: UI, solution showcase and screenshots | Software engineer | should | S | ENG-05, ENG-06 |
| ENG-10 | UX polish for the demo | Software engineer | should | S | ENG-05 |
| AI-11 | (could) Remaining tool life – regression, MAE | AI expert | could | M | AI-04 |

## Task details

<details><summary><b>ARCH-01</b> – Set up the repo, main protection and GitHub Project</summary>

**Role:** Software architect (Samuel Šarkan) · **Priority:** must · **Estimate:** S (≤ 2 h) · **Sprint:** Sprint 1 – Foundation and data

## Context
Foundation for collaboration as described in CONTRIBUTING.md.

## Tasks
- [ ] Create the repo and upload the base (docs, .github, compose, scripts)
- [ ] Protect main: PR required, 1 approval, CI must pass, force push disabled
- [ ] GitHub Project with columns Backlog / Todo / In progress / In review / Done
- [ ] Fill in GitHub usernames in .github/CODEOWNERS and CONTRIBUTING.md
- [ ] Run scripts/create_issues.py

## Acceptance criteria
- [ ] All 4 members have access
- [ ] Backlog issues are on the board with a role and milestone
- [ ] Direct push to main is rejected

**Depends on:** —

</details>

<details><summary><b>ARCH-02</b> – Walking skeleton: docker compose (db, api /health, web)</summary>

**Role:** Software architect (Samuel Šarkan) · **Priority:** must · **Estimate:** M (½–1 day) · **Sprint:** Sprint 1 – Foundation and data

## Context
Get an end-to-end skeleton as early as possible, so everyone can add their part to it. SPEC §1, §8.

## Tasks
- [ ] backend/Dockerfile with targets base / api / trainer, entrypoint.sh (alembic upgrade → seed → exec)
- [ ] FastAPI app with GET /api/v1/health
- [ ] frontend/Dockerfile (build → nginx) + nginx.conf with SPA fallback and /api/ proxy
- [ ] Verify docker-compose.yml and docker-compose.dev.yml from the repo
- [ ] Try it on Windows and on Linux/Mac

## Acceptance criteria
- [ ] docker compose up --build from a clean clone → http://localhost:8080 shows a page that loads /api/v1/health
- [ ] The API runs even without a model (health returns model_version: null)
- [ ] The CI docker job passes

**Depends on:** ARCH-01

</details>

<details><summary><b>ARCH-03</b> – DB schema v1, Alembic migration and seed</summary>

**Role:** Software architect (Samuel Šarkan) · **Priority:** must · **Estimate:** M (½–1 day) · **Sprint:** Sprint 1 – Foundation and data

## Context
Data model from SPEC §2.

## Tasks
- [ ] SQLAlchemy models for all tables from SPEC §2
- [ ] First Alembic migration including enums and indexes
- [ ] Partial unique indexes: 1 active model per task; 1 open recommendation per (machine, action)
- [ ] Seed: 3 customers, 6 machines, 3 technicians, action catalog (values from DOM-02); only if the DB is empty

## Acceptance criteria
- [ ] alembic upgrade head on an empty DB succeeds
- [ ] Seed data is in the DB after startup
- [ ] Unique indexes exist and are covered by a test

**Depends on:** ARCH-02, DOM-02

</details>

<details><summary><b>ARCH-04</b> – CI pipeline (ruff, pytest, frontend build)</summary>

**Role:** Software architect (Samuel Šarkan) · **Priority:** should · **Estimate:** S (≤ 2 h) · **Sprint:** Sprint 1 – Foundation and data

## Context
The workflow .github/workflows/ci.yml is ready and activates once code exists.

## Tasks
- [ ] requirements-dev.txt (pytest, ruff, httpx)
- [ ] Verify CI with the real backend (Postgres service) and the frontend
- [ ] Make CI a required check for merging into main

## Acceptance criteria
- [ ] A PR with a lint error or a failing test is red
- [ ] CI on a PR takes less than 5 min

**Depends on:** ARCH-02

</details>

<details><summary><b>ARCH-05</b> – API contract v1 and TS type generation</summary>

**Role:** Software architect (Samuel Šarkan) · **Priority:** must · **Estimate:** M (½–1 day) · **Sprint:** Sprint 1 – Foundation and data

## Context
Frontend and backend must be able to work in parallel. The contract is frozen on Sun 6 Dec. SPEC §3.

## Tasks
- [ ] Pydantic schemas and routers with stubs (sample data) for all endpoints from SPEC §3
- [ ] Examples in OpenAPI
- [ ] Agree with the FE on response shapes for the dashboard and machine detail
- [ ] Verify npm run gen:api in the frontend

## Acceptance criteria
- [ ] Swagger /docs contains all endpoints from SPEC §3 with examples
- [ ] The frontend can generate types and call the stubs
- [ ] The contract is frozen by Sun 6 Dec

**Depends on:** ARCH-02

</details>

<details><summary><b>AI-01</b> – Load and clean the AI4I 2020 dataset</summary>

**Role:** AI expert (Roman Šafranko) · **Priority:** must · **Estimate:** M (½–1 day) · **Sprint:** Sprint 1 – Foundation and data

## Context
Assignment: use a dataset and clean the data. Known issues are in data/README.md and SPEC §4.1.

## Tasks
- [ ] Download ai4i2020.csv from UCI into data/raw/
- [ ] ml/src/clean.py: utf-8-sig, rename columns, drop UDI and Product ID, check nulls, duplicates and ranges
- [ ] Resolve the 9 failures without a mode and the 18 RNF without a failure per SPEC §4.1
- [ ] Output data/processed/ai4i_clean.parquet + ml/reports/cleaning.json

## Acceptance criteria
- [ ] The script is idempotent and runs in the trainer container
- [ ] cleaning.json contains counts before and after each step
- [ ] Counts match SPEC §4.1 (or SPEC is corrected)

**Depends on:** —

</details>

<details><summary><b>AI-02</b> – EDA and the 2 required visualizations</summary>

**Role:** AI expert (Roman Šafranko) · **Priority:** must · **Estimate:** M (½–1 day) · **Sprint:** Sprint 1 – Foundation and data

## Context
Assignment: analyze the data and create 2 visualizations. They are also shown in the IS (ENG-08).

## Tasks
- [ ] Notebook ml/notebooks/01_eda.ipynb: distributions, correlations, failures by L/M/H
- [ ] Visualization 1: class and failure-mode distribution (imbalance)
- [ ] Visualization 2: rpm × torque, color = mode, power isolines at 3,500 W and 9,000 W
- [ ] Optional: ΔT × rpm (HDF region), tool wear × torque (OSF limits)
- [ ] ml/src/eda.py exports PNGs + ml/reports/eda.json for the frontend

## Acceptance criteria
- [ ] 2 PNGs in ml/reports/figures/ with axis labels and units
- [ ] eda.json contains data for both charts (sample of at most 2,000 points)
- [ ] 5–10 sentences of commentary on the findings for the documentation

**Depends on:** AI-01

</details>

<details><summary><b>AI-03</b> – Feature module features.py + tests</summary>

**Role:** AI expert (Roman Šafranko) · **Priority:** must · **Estimate:** S (≤ 2 h) · **Sprint:** Sprint 1 – Foundation and data

## Context
The single place where features are computed, for both training and the API. SPEC §4.2.

## Tasks
- [ ] backend/app/ml/features.py: build_features (DataFrame) and derive (single reading)
- [ ] Constants FEATURES_RAW, FEATURES_DERIVED, TOOL_LIFE_LIMIT_MIN
- [ ] Unit tests on 3 hand-calculated rows

## Acceptance criteria
- [ ] Training and the API import only this module
- [ ] Tests pass in CI

**Depends on:** AI-01

</details>

<details><summary><b>DOM-01</b> – Domain analysis and glossary</summary>

**Role:** Domain expert (Martin Saxa) · **Priority:** must · **Estimate:** S (≤ 2 h) · **Sprint:** Sprint 1 – Foundation and data

## Context
A shared language for the UI and the documentation.

## Tasks
- [ ] Description of typical CNC milling machine failures and their mapping to AI4I modes (TWF, HDF, PWF, OSF, RNF)
- [ ] Glossary of terms for the UI and the documentation
- [ ] Roles in the service company (dispatcher, technician, customer) for UI and documentation
- [ ] Draft docs/report/01-introduction.md

## Acceptance criteria
- [ ] The chapter 1 draft and the glossary are in the repo
- [ ] The team agreed on the term names in the UI

**Depends on:** —

</details>

<details><summary><b>DOM-02</b> – Action catalog, cost model and seed data</summary>

**Role:** Domain expert (Martin Saxa) · **Priority:** must · **Estimate:** M (½–1 day) · **Sprint:** Sprint 1 – Foundation and data

## Context
Assignment: at least 3 action types, at least 2 factors. Default values are in SPEC §5.2 and §5.3.

## Tasks
- [ ] Review and adjust prices, durations, effectiveness and downtime costs by criticality
- [ ] A short justification or source for each value
- [ ] Seed data: customers, 6 machines (criticality, variant), technicians, as JSON/YAML for Samuel
- [ ] Agree with Roman on C_FN and C_FP for the threshold choice

## Acceptance criteria
- [ ] SPEC §5.2–5.3 are final and have justifications
- [ ] Seed data is in the repo in a form ARCH-03 can use directly

**Depends on:** DOM-01

</details>

<details><summary><b>ENG-01</b> – Frontend skeleton (Vite, React, TS, routing, API client)</summary>

**Role:** Software engineer (Jakub Spišák) · **Priority:** must · **Estimate:** M (½–1 day) · **Sprint:** Sprint 1 – Foundation and data

## Context
The stack and screens are in SPEC §7.

## Tasks
- [ ] Vite + React + TS (strict), React Router, TanStack Query, Tailwind + shadcn/ui, Recharts
- [ ] Layout with a side menu: Fleet overview, Recommendations, Work orders, What-if, Models, Action catalog (English texts)
- [ ] npm scripts: dev, build, lint, typecheck, gen:api
- [ ] Vite proxy /api → localhost:8000
- [ ] Mock data until the API stubs are ready

## Acceptance criteria
- [ ] npm run dev and docker build both work
- [ ] All routes from SPEC §7 exist (still empty)
- [ ] The CI frontend job passes

**Depends on:** ARCH-02

</details>

<details><summary><b>ENG-02</b> – Screen wireframes</summary>

**Role:** Software engineer (Jakub Spišák) · **Priority:** should · **Estimate:** S (≤ 2 h) · **Sprint:** Sprint 1 – Foundation and data

## Context
Quickly agree on what the dispatcher needs to see before coding starts.

## Tasks
- [ ] Wireframes: Fleet overview, Machine detail, Recommendations, Work orders, What-if, Models (Figma, Excalidraw or paper)
- [ ] Review with Martin (dispatcher's view) and Roman (ML screens)

## Acceptance criteria
- [ ] Images are in docs/report/img/wireframes/
- [ ] Agreed at the sync

**Depends on:** —

</details>

<details><summary><b>AI-04</b> – Train and compare Random Forest vs. XGBoost</summary>

**Role:** AI expert (Roman Šafranko) · **Priority:** must · **Estimate:** L (1–2 days) · **Sprint:** Sprint 2 – Prediction and prescription

## Context
Assignment: implement and compare 2 ML algorithms, evaluate with suitable metrics. Methodology is in SPEC §4.4.

## Tasks
- [ ] ml/src/train.py: 80/20 split + 5-fold stratified CV
- [ ] LogReg baseline, Random Forest, XGBoost × raw and raw+derived feature sets
- [ ] Light hyperparameter tuning
- [ ] Metrics: Precision, Recall, F1, PR-AUC, ROC-AUC, Accuracy + dummy, balanced accuracy, confusion matrix
- [ ] ml/reports/metrics.json + figures (PR curves, confusion matrices)

## Acceptance criteria
- [ ] The comparison table is in metrics.json
- [ ] The winner is chosen by F1/PR-AUC, not accuracy
- [ ] Results are reproducible (random_state=42)

**Depends on:** AI-03

</details>

<details><summary><b>AI-05</b> – Cost-based threshold and probability calibration</summary>

**Role:** AI expert (Roman Šafranko) · **Priority:** should · **Estimate:** M (½–1 day) · **Sprint:** Sprint 2 – Prediction and prescription

## Context
Links prediction to costs (prescription). SPEC §4.4 point 4.

## Tasks
- [ ] OOF probabilities → expected-cost curve by threshold
- [ ] Calibration: Brier score before and after, CalibratedClassifierCV if needed
- [ ] Cost vs. threshold plot into ml/reports/figures/

## Acceptance criteria
- [ ] The threshold is written to metadata.json
- [ ] Plot + 3 sentences of explanation for the documentation

**Depends on:** AI-04, DOM-02

</details>

<details><summary><b>AI-06</b> – Failure-mode model (multi-label)</summary>

**Role:** AI expert (Roman Šafranko) · **Priority:** must · **Estimate:** M (½–1 day) · **Sprint:** Sprint 2 – Prediction and prescription

## Context
The prescriptive engine needs p_m for TWF, HDF, PWF, OSF. SPEC §4.3.

## Tasks
- [ ] Multi-label model for 4 modes (excluding the 9 failures without a mode)
- [ ] Per-mode recall; document why TWF does not work out
- [ ] Output p_m in the format the engine expects

## Acceptance criteria
- [ ] model_modes.joblib returns probabilities for 4 modes
- [ ] Per-mode recall is in metrics.json

**Depends on:** AI-04

</details>

<details><summary><b>AI-07</b> – Export model artifacts and metadata.json</summary>

**Role:** AI expert (Roman Šafranko) · **Priority:** must · **Estimate:** S (≤ 2 h) · **Sprint:** Sprint 2 – Prediction and prescription

## Context
The API loads the model from ml/artifacts/current/. Format is in SPEC §4.5. Goal: first model by Wed 9 Dec.

## Tasks
- [ ] Save model_binary.joblib, model_modes.joblib, metadata.json
- [ ] Keep the size under 20 MB (restrict RF)
- [ ] Run via docker compose --profile train run --rm trainer

## Acceptance criteria
- [ ] Clean clone + docker compose up → the API loads the model (health shows model_version)
- [ ] metadata.json contains sklearn_version, threshold, features and metrics

**Depends on:** AI-04, AI-06

</details>

<details><summary><b>AI-08</b> – Telemetry generator for the fleet simulator</summary>

**Role:** AI expert (Roman Šafranko) · **Priority:** must · **Estimate:** M (½–1 day) · **Sprint:** Sprint 2 – Prediction and prescription

## Context
A virtual model of operation (added value). SPEC §6.

## Tasks
- [ ] backend/app/sim/generator.py: normal mode + scenarios overheat, overload, power, wear
- [ ] Verify parameters against the data (means, standard deviations, rpm–torque correlation)
- [ ] Unit tests: value ranges, scenarios shift ΔT, power and strain in the right direction
- [ ] Optional: AI4I rules for simulated failures

## Acceptance criteria
- [ ] Normal mode has statistics close to AI4I (tolerance in the test)
- [ ] The overheat scenario meets the HDF conditions within ~20 cycles

**Depends on:** AI-03

</details>

<details><summary><b>ARCH-06</b> – Inference and reading ingest in the API</summary>

**Role:** Software architect (Samuel Šarkan) · **Priority:** must · **Estimate:** L (1–2 days) · **Sprint:** Sprint 2 – Prediction and prescription

## Context
The heart of the integration: reading → prediction → prescription → DB. SPEC §3, §4.5, §5.4. Until AI-07 and DOM-04 are done, a stub model and stub engine are enough.

## Tasks
- [ ] app/ml/inference.py + registry.py: load MODEL_DIR, register into ml_models, check sklearn_version
- [ ] POST /machines/{id}/readings: store → predict → engine → store prediction + recommendations (dedup per SPEC §5.4) → machine status
- [ ] POST /predict without persisting
- [ ] Without a model, return 503 with a clear message

## Acceptance criteria
- [ ] Integration test: a reading with overheating values creates a prediction and a recommendation in the DB
- [ ] Ingesting one reading takes less than 200 ms (without SHAP)

**Depends on:** ARCH-03, AI-03, AI-07

</details>

<details><summary><b>DOM-04</b> – Prescriptive engine implementation</summary>

**Role:** Domain expert (Martin Saxa) · **Priority:** must · **Estimate:** L (1–2 days) · **Sprint:** Sprint 2 – Prediction and prescription

## Context
Assignment: propose actions, take factors into account, justify them. The algorithm is in SPEC §5.4, the hybrid with the tool-life rule in ADR 0003.

## Tasks
- [ ] backend/app/services/prescriptive/engine.py as a pure function
- [ ] config.py with parameters, rationale.py with a rationale template
- [ ] Tool-life rule
- [ ] Unit tests for scenarios S1–S6 from SPEC §5.6

## Acceptance criteria
- [ ] All 6 scenarios pass
- [ ] Every recommendation has a rationale and factors
- [ ] The engine uses no DB, HTTP or datetime.now()

**Depends on:** DOM-02, AI-03

</details>

<details><summary><b>DOM-05</b> – Validate recommendations from a practitioner's view</summary>

**Role:** Domain expert (Martin Saxa) · **Priority:** must · **Estimate:** S (≤ 2 h) · **Sprint:** Sprint 2 – Prediction and prescription

## Context
Recommendations must make sense to a service technician, not just pass a test.

## Tasks
- [ ] Go through the outputs for S1–S6 and 3–4 edge cases
- [ ] If a result makes no sense, adjust parameters together with SPEC and tests
- [ ] Table of examples for chapter 4

## Acceptance criteria
- [ ] Scenarios are pytest fixtures and are documented in docs/report/04-prescriptive.md

**Depends on:** DOM-04

</details>

<details><summary><b>ARCH-07</b> – Recommendations and work orders in the API</summary>

**Role:** Software architect (Samuel Šarkan) · **Priority:** must · **Estimate:** M (½–1 day) · **Sprint:** Sprint 2 – Prediction and prescription

## Context
Closing the loop: recommendation → work order → completion. SPEC §3.

## Tasks
- [ ] GET /recommendations with filters, POST accept and reject
- [ ] CRUD /work-orders, POST complete
- [ ] On completion: recommendation done, sim_scenario=normal, for TOOL_REPLACE tool_change_seq += 1
- [ ] GET /analytics/fleet

## Acceptance criteria
- [ ] API test of the whole loop: ingest → recommendation → accept → work order → complete → machine status ok

**Depends on:** ARCH-06

</details>

<details><summary><b>ARCH-08</b> – Simulator runner as a separate container</summary>

**Role:** Software architect (Samuel Šarkan) · **Priority:** must · **Estimate:** M (½–1 day) · **Sprint:** Sprint 2 – Prediction and prescription

## Context
The simulator is an external API client, like an IoT gateway. SPEC §6.

## Tasks
- [ ] backend/app/sim/runner.py: loop, GET /machines, POST readings (httpx, retry when the API is down)
- [ ] React to sim_scenario and tool_change_seq
- [ ] Configuration via SIM_* variables, simulator service in compose

## Acceptance criteria
- [ ] After docker compose up, readings for 6 machines arrive every 5 s
- [ ] A scenario change via PATCH takes effect within 30 s

**Depends on:** ARCH-06, AI-08

</details>

<details><summary><b>ARCH-12</b> – Azure: provisioning and first deployment of the walking skeleton</summary>

**Role:** Software architect (Samuel Šarkan) · **Priority:** must · **Estimate:** M (½–1 day) · **Sprint:** Sprint 2 – Prediction and prescription

## Context
The system must also run hosted on Azure (ADR 0004: Container Apps + PostgreSQL Flexible Server + ACR). Start early to find quota and credit problems.

## Tasks
- [ ] Create the resource group, ACR, PostgreSQL Flexible Server and Container Apps environment
- [ ] infra/azure/deploy.sh + README
- [ ] Deploy db + api /health + web
- [ ] API_UPSTREAM in nginx
- [ ] Model baked into the image

## Acceptance criteria
- [ ] The public URL shows the app and /api/v1/health returns ok from Azure

**Depends on:** ARCH-02

</details>

<details><summary><b>ENG-03</b> – Fleet overview (dashboard)</summary>

**Role:** Software engineer (Jakub Spišák) · **Priority:** must · **Estimate:** M (½–1 day) · **Sprint:** Sprint 2 – Prediction and prescription

## Context
The first screen of the demo. SPEC §7.

## Tasks
- [ ] KPI tiles from GET /analytics/fleet
- [ ] Machine cards: code, customer, status (color), probability, primary recommendation
- [ ] 5 s polling, click → machine detail

## Acceptance criteria
- [ ] Status changes live following the simulator
- [ ] Loading, error and empty states are handled

**Depends on:** ENG-01, ARCH-05

</details>

<details><summary><b>ENG-04</b> – Machine detail (telemetry, prediction, scenarios)</summary>

**Role:** Software engineer (Jakub Spišák) · **Priority:** must · **Estimate:** L (1–2 days) · **Sprint:** Sprint 2 – Prediction and prescription

## Context
The main screen for showing the prediction. SPEC §7.

## Tasks
- [ ] Telemetry charts (temperatures in °C, rpm, torque, tool wear) + probability over time with a threshold line
- [ ] Current prediction panel: modes, top factors (if available)
- [ ] Simulator scenario switch (PATCH /machines/{id})
- [ ] Work order history tab

## Acceptance criteria
- [ ] With the overheat scenario, probability visibly rises within 1–2 min
- [ ] Charts handle the last 200 points without stuttering

**Depends on:** ENG-03

</details>

<details><summary><b>ENG-05</b> – Recommendations and work orders in the UI</summary>

**Role:** Software engineer (Jakub Spišák) · **Priority:** must · **Estimate:** M (½–1 day) · **Sprint:** Sprint 2 – Prediction and prescription

## Context
The dispatcher decides on recommendations. SPEC §7.

## Tasks
- [ ] /recommendations: table with a filter, detail with rationale and factor breakdown
- [ ] Accept (technician, due date) / Reject (note required)
- [ ] /work-orders: list or kanban, status change, completion

## Acceptance criteria
- [ ] The whole loop can be clicked through in the UI
- [ ] After a work order is completed, the machine status on the dashboard changes

**Depends on:** ENG-01, ARCH-07

</details>

<details><summary><b>ENG-06</b> – What-if simulator</summary>

**Role:** Software engineer (Jakub Spišák) · **Priority:** must · **Estimate:** M (½–1 day) · **Sprint:** Sprint 3 – Added value and hand-in

## Context
Added value with the best cost/benefit ratio. SPEC §7.

## Tasks
- [ ] 6 sliders + machine selection → POST /predict (300 ms debounce)
- [ ] Probability gauge, modes, recommendations
- [ ] Highlighted limits (ΔT 8.6 K, 1,380 rpm, 3,500 / 9,000 W) + derived values

## Acceptance criteria
- [ ] Crossing the 9,000 W limit visibly changes both the prediction and the recommendation
- [ ] Nothing is stored in the DB

**Depends on:** ENG-01, ARCH-06

</details>

<details><summary><b>ENG-07</b> – 3D digital twin of the machine</summary>

**Role:** Software engineer (Jakub Spišák) · **Priority:** should · **Estimate:** L (1–2 days) · **Sprint:** Sprint 3 – Added value and hand-in

## Context
Wow effect for the instructor. Timebox 2 days, fallback 2D SVG. SPEC §7.

## Tasks
- [ ] Procedural milling machine model in react-three-fiber (bed, table, column, spindle head, tool)
- [ ] Binding to live data: tool color, spindle glow, rotation, warning on P1/P2
- [ ] Use it in machine detail and in what-if
- [ ] If not done by Wed 16 Dec, switch to 2D SVG

## Acceptance criteria
- [ ] The twin reacts to the overheat scenario and to a tool change
- [ ] Smooth on an ordinary laptop

**Depends on:** ENG-04

</details>

<details><summary><b>ENG-08</b> – Models & data page</summary>

**Role:** Software engineer (Jakub Spišák) · **Priority:** must · **Estimate:** M (½–1 day) · **Sprint:** Sprint 3 – Added value and hand-in

## Context
Shows the ML results directly in the IS. SPEC §7.

## Tasks
- [ ] 2 required visualizations from GET /analytics/dataset
- [ ] Algorithm comparison, confusion matrix, PR curve from GET /models
- [ ] Active model, threshold and a short explanation of why not accuracy

## Acceptance criteria
- [ ] All numbers come from the API, nothing is hard-coded in the FE

**Depends on:** AI-02, AI-04, ARCH-06

</details>

<details><summary><b>AI-09</b> – Prediction explainability (SHAP)</summary>

**Role:** AI expert (Roman Šafranko) · **Priority:** should · **Estimate:** M (½–1 day) · **Sprint:** Sprint 3 – Added value and hand-in

## Context
An answer to the question of why the model says 72 %. SPEC §4.6.

## Tasks
- [ ] TreeExplainer over the binary model → top_factors
- [ ] Compute only when p ≥ threshold and in /predict
- [ ] Check for the documentation: does SHAP surface ΔT, power and strain?

## Acceptance criteria
- [ ] top_factors are shown in the detail and in what-if
- [ ] /predict takes less than 500 ms

**Depends on:** AI-07, ARCH-06

</details>

<details><summary><b>ARCH-09</b> – Closed loop, machine status and recommendation expiry</summary>

**Role:** Software architect (Samuel Šarkan) · **Priority:** should · **Estimate:** S (≤ 2 h) · **Sprint:** Sprint 3 – Added value and hand-in

## Context
Demo step 4 from PLAN §8. SPEC §2, §5.4.

## Tasks
- [ ] Machine status per SPEC §2 (critical / warning / attention / ok / maintenance / offline)
- [ ] Expiry of proposed recommendations (miss_count)
- [ ] Optional simulated failures: POST /events, SIM_FAILURES

## Acceptance criteria
- [ ] Demo step 4 works without manual DB intervention

**Depends on:** ARCH-07, ARCH-08

</details>

<details><summary><b>ARCH-10</b> – Integration tests and clean-clone test</summary>

**Role:** Software architect (Samuel Šarkan) · **Priority:** must · **Estimate:** M (½–1 day) · **Sprint:** Sprint 3 – Added value and hand-in

## Context
The hand-in must not fail on "it worked on my machine".

## Tasks
- [ ] API test of the whole loop runs in CI
- [ ] Test on a clean clone on another computer (Windows and Linux/Mac, if possible)
- [ ] Optional retention of simulated readings

## Acceptance criteria
- [ ] git clone → cp .env.example .env → docker compose up --build → the demo works within 5 min

**Depends on:** ARCH-07, ARCH-08

</details>

<details><summary><b>ARCH-13</b> – Azure: CD pipeline and demo deployment</summary>

**Role:** Software architect (Samuel Šarkan) · **Priority:** must · **Estimate:** M (½–1 day) · **Sprint:** Sprint 3 – Added value and hand-in

## Context
Hosted demo on Azure (ADR 0004) with local compose as a backup. Mind the credit: stop or scale down resources when not demoing.

## Tasks
- [ ] deploy.yml with OIDC
- [ ] Simulator app
- [ ] Secrets
- [ ] Smoke test of the demo scenario on Azure
- [ ] Cost check + shutdown/cleanup instructions

## Acceptance criteria
- [ ] The demo scenario from PLAN §8 works on the Azure URL
- [ ] Deployment from GitHub Actions works without manual steps

**Depends on:** ARCH-12, ARCH-10

</details>

<details><summary><b>ARCH-11</b> – Documentation: integration into the IS</summary>

**Role:** Software architect (Samuel Šarkan) · **Priority:** must · **Estimate:** M (½–1 day) · **Sprint:** Sprint 3 – Added value and hand-in

## Context
Chapter 5 of the documentation (PLAN §9).

## Tasks
- [ ] docs/report/05-integration.md: architecture (diagram), DB ER diagram, API overview, deployment (including Azure)
- [ ] Update the ADRs if anything changed

## Acceptance criteria
- [ ] The chapter is finished and matches the state of the code

**Depends on:** ARCH-07

</details>

<details><summary><b>AI-10</b> – Documentation: data and predictive maintenance</summary>

**Role:** AI expert (Roman Šafranko) · **Priority:** must · **Estimate:** M (½–1 day) · **Sprint:** Sprint 3 – Added value and hand-in

## Context
Chapters 2 and 3 of the documentation (PLAN §9).

## Tasks
- [ ] docs/report/02-data.md: source, cleaning, EDA, 2 visualizations
- [ ] docs/report/03-predictive.md: algorithms, methodology, results, comparison, limitations (TWF, synthetic data)

## Acceptance criteria
- [ ] All numbers come from metrics.json and cleaning.json
- [ ] Charts have captions and are referenced in the text

**Depends on:** AI-04, AI-05, AI-06

</details>

<details><summary><b>DOM-07</b> – Documentation: prescriptive maintenance</summary>

**Role:** Domain expert (Martin Saxa) · **Priority:** must · **Estimate:** M (½–1 day) · **Sprint:** Sprint 3 – Added value and hand-in

## Context
Chapter 4 of the documentation (PLAN §9).

## Tasks
- [ ] Action catalog, 4 factors, decision logic
- [ ] Worked example (SPEC §5.5) and validation scenarios
- [ ] Limitations and how the parameters would be calibrated from real data

## Acceptance criteria
- [ ] The chapter contains a justification of all parameters

**Depends on:** DOM-05

</details>

<details><summary><b>DOM-08</b> – Demo scenario and rehearsal</summary>

**Role:** Domain expert (Martin Saxa) · **Priority:** must · **Estimate:** S (≤ 2 h) · **Sprint:** Sprint 3 – Added value and hand-in

## Context
The demo scenario is in PLAN §8. Rehearsal on Thu 17 Dec.

## Tasks
- [ ] Finalize the scenario according to the actual state
- [ ] Who says and shows what
- [ ] Rehearsal (max 10 min) with the whole team
- [ ] Backup plan: recorded demo video

## Acceptance criteria
- [ ] The rehearsal took place and the backup video is recorded

**Depends on:** ARCH-10

</details>

<details><summary><b>DOM-09</b> – Assemble the final documentation (PDF)</summary>

**Role:** Domain expert (Martin Saxa) · **Priority:** must · **Estimate:** M (½–1 day) · **Sprint:** Sprint 3 – Added value and hand-in

## Context
Martin is the documentation editor (PLAN §9).

## Tasks
- [ ] Chapters 1 and 8 and sources (AI4I citation)
- [ ] Consistent terminology and formatting
- [ ] Export to PDF

## Acceptance criteria
- [ ] The PDF is ready for hand-in on Fri 18 Dec

**Depends on:** AI-10, ARCH-11, DOM-07, ENG-09

</details>

<details><summary><b>ENG-09</b> – Documentation: UI, solution showcase and screenshots</summary>

**Role:** Software engineer (Jakub Spišák) · **Priority:** should · **Estimate:** S (≤ 2 h) · **Sprint:** Sprint 3 – Added value and hand-in

## Context
Chapters 6 and 7 of the documentation (PLAN §9).

## Tasks
- [ ] docs/report/06-ui-and-demo.md: screens with screenshots and descriptions
- [ ] docs/report/07-added-value.md together with Roman

## Acceptance criteria
- [ ] Screenshots are from the final version

**Depends on:** ENG-05, ENG-06

</details>

<details><summary><b>ENG-10</b> – UX polish for the demo</summary>

**Role:** Software engineer (Jakub Spišák) · **Priority:** should · **Estimate:** S (≤ 2 h) · **Sprint:** Sprint 3 – Added value and hand-in

## Context
The demo will be shown on a projector.

## Tasks
- [ ] Consistent colors for statuses and priorities
- [ ] Number and currency formatting via Intl.NumberFormat('en-GB')
- [ ] Empty and error states
- [ ] Readability at 1280×720

## Acceptance criteria
- [ ] The demo looks good on a projector (tried at the rehearsal)

**Depends on:** ENG-05

</details>

<details><summary><b>AI-11</b> – (could) Remaining tool life – regression, MAE</summary>

**Role:** AI expert (Roman Šafranko) · **Priority:** could · **Estimate:** M (½–1 day) · **Sprint:** Sprint 3 – Added value and hand-in

## Context
The assignment also mentions MAE. Only if time remains.

## Tasks
- [ ] Target: minutes until tool replacement/failure (from the UDI record order)
- [ ] Regression model, MAE metric
- [ ] Display in machine detail

## Acceptance criteria
- [ ] MAE is in metrics.json; if it makes no sense, the justification is in the documentation

**Depends on:** AI-04

</details>
