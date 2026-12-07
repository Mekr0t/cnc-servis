# Project plan — CNC machine service: predictive and prescriptive maintenance

> Assignment 2 (15 points). Team: Roman Šafranko (AI expert), Martin Saxa (domain expert), Samuel Šarkan (software architect), Jakub Spišák (software engineer).
> Technical details (data model, API, ML, prescriptive logic) are in [`SPEC.md`](SPEC.md). Tasks are in [`BACKLOG.md`](BACKLOG.md) and in GitHub Issues.

## 1. Goal

Build a new information system for a service company that maintains a fleet of CNC milling machines at customers' sites. The system:

1. collects machine telemetry (temperatures, rotational speed, torque, tool wear),
2. **predicts** the probability of a failure and its type (an ML model trained on AI4I 2020),
3. **recommends** a specific action with a priority, deadline, cost and rationale (the prescriptive engine),
4. lets the dispatcher accept a recommendation, create a work order from it and close it,
5. stores everything in PostgreSQL, exposes it through a REST API and shows it in a React frontend,
6. runs entirely via `docker compose up` locally and is deployed on Azure (Azure Container Apps + Azure Database for PostgreSQL, ADR 0004).

**Added value** (what the instructor will appreciate on top): a fleet simulator that generates telemetry in real time (a virtual model of operations), an interactive what-if simulator, a 3D digital twin of the machine and an explanation of the prediction (why the model says 72 %). Details in section 5.

## 2. Assignment → deliverable → responsibility

| Area of the assignment | What we deliver | Where in the repo | Owner | Collaborates |
|---|---|---|---|---|
| **Data preparation** | AI4I 2020 (10 000 records), a cleaning script with documented decisions, EDA, 2 required visualizations (+ more in the notebook) | `ml/src/clean.py`, `ml/notebooks/01_eda.ipynb`, `ml/reports/figures/` | Roman | Martin (interpretation) |
| **Predictive maintenance** | Random Forest vs. XGBoost (+ logistic regression as a reference baseline), stratified cross-validation, Accuracy / Precision / Recall / F1 / PR-AUC / ROC-AUC, confusion matrix, threshold chosen by cost; a failure-type model | `ml/src/train.py`, `ml/reports/metrics.json` | Roman | Samuel (model deployment) |
| **Prescriptive maintenance** | 8 actions in 5 types; decisions by 4 factors (risk, cost, time, priority); a textual rationale for every recommendation | `backend/app/services/prescriptive/`, `SPEC.md` §5 | Martin | Roman |
| **Integration into the IS** | A new IS: FastAPI REST API, PostgreSQL, React frontend, Docker Compose, hosted on Azure (Container Apps + PostgreSQL Flexible Server, ADR 0004); predictions and recommendations are stored in the DB | `backend/`, `frontend/`, `docker-compose.yml`, `infra/azure/` | Samuel (backend, infra), Jakub (frontend) | everyone |
| **Documentation** | Algorithms, results, decision logic, a demonstration of the working solution (screenshots + live demo) | `docs/report/` | Martin (editor) | everyone writes their own part |
| *Added value* | Fleet simulator, what-if simulator, 3D digital twin, explainability (SHAP), closed loop | various | Jakub, Roman, Samuel | — |

## 3. Dataset — decision

**We stay with the UCI AI4I 2020 Predictive Maintenance Dataset.** Main reasons:

- it is modeled on a real milling machine, so it is exactly our domain (CNC),
- it has 10 000 records (the assignment wants at least 1 000), license CC BY 4.0,
- **the 5 failure types map directly to maintenance actions** (tool wear → tool replacement, heat dissipation → cooling service, …). Thanks to this the prescriptive part is not artificially bolted on,
- it is clean and small, so there is no need to struggle with big-data infrastructure.

Weaknesses (we admit them openly in the documentation, which looks better than hiding them):

- **The data is synthetic and the HDF/PWF/OSF failures arise from deterministic rules.** We verified that the rules from the dataset documentation reproduce these labels 100 %. That is why the scores are high and must be interpreted carefully.
- **Tool wear (TWF) and random failures (RNF) are random**, and the model hardly sees them (a pre-training quick check caught 3 of 46 TWF; final: TWF recall 0.1 on the test set, see `ml/reports/metrics.json`). That is why we handle TWF with a domain tool-life rule (a hybrid of ML + rules, see ADR 0003).
- The dataset has no machine ID or timestamps. We therefore simulate the machine fleet with a generator that uses the same rules as the dataset author. This limitation becomes added value (the digital twin).
- The inconsistencies we found (9 failures without a type, 18 records with RNF = 1 without a failure, count mismatches with the documentation) are described in [`data/README.md`](../data/README.md) and serve as real material for "clean the data".

**Alternatives considered:**

| Dataset | Why not (as the main one) |
|---|---|
| Microsoft Azure Predictive Maintenance (Kaggle: telemetry, errors, maintenance, failures; 100 machines, hourly data for a year) | Closest to a "service" IS (maintenance history, several machines, time), but it is not CNC, has 876 k telemetry rows and needs time windows and aggregations, so significantly more work in 3 weeks. A good candidate if we developed the project further. |
| CNC Mill Tool Wear (Univ. of Michigan, Kaggle) | Real CNC data, but only 18 experiments, so there are too few labeled cases for failure prediction. |
| Milling tool wear (Leibniz Univ. Hannover, Mendeley) | Real high-frequency wear time series (HDF5), suitable for RUL. But it is signal processing, not a task for an IS. |

## 4. The solution in brief

```text
 fleet simulator ──POST /readings──▶ API (FastAPI) ──▶ features ──▶ ML model ──▶ prescriptive engine
 (6 virtual CNCs)                          │                        (RF/XGB)        (risk × cost × time × priority)
                                           ▼                                                 │
                                     PostgreSQL ◀── readings, predictions, recommendations ◀──┘
                                           │
 React frontend ◀── GET dashboard, detail, recommendations, work orders, models, what-if, digital twin
     │
     └── dispatcher: accept recommendation → work order → technician → done → machine state restored
```

Containers: `db` (PostgreSQL), `api` (FastAPI + model), `simulator` (same image, different command), `web` (nginx + built React); `trainer` runs only on demand (profile `train`). On Azure the same images run as Container Apps with a managed PostgreSQL (ADR 0004).

The secured demo adds internal sign-in, administrator-managed accounts and machine registration, and a dedicated simulator identity. Dispatchers retain the current maintenance workflow. Technicians remain assignable service records. Public registration, customer access and email-based password recovery are outside v1. The proposed permissions and API are in [SPEC §3](SPEC.md#secured-demo-proposed-in-eng-11).

Delivery order: review the contract with Samuel and Martin (#87), build session handling and the login/account UI (#88 and #89), add API and UI machine management (#90 and #91), then verify the reviewed build via nginx in Compose and Azure (#92).

## 5. Added value (ordered by value / effort ratio)

| # | Feature | What the instructor sees | Effort | Priority | Who |
|---|---|---|---|---|---|
| 1 | **Fleet simulator** (a virtual model of operations) | 6 machines "live", charts move, scenarios *overheating / overstrain / power / wear* can be switched on | M | must | Roman (generator), Samuel (runner) |
| 2 | **Closed loop** | Recommendation → work order → completion → the simulator replaces the tool → risk drops | S | must | Samuel, Jakub |
| 3 | **What-if simulator** | Sliders (speed, torque, temperatures, wear) → instant probability + recommendation; the power limits 3 500 / 9 000 W are visible | S | must | Jakub |
| 4 | **Explainability (SHAP)** | For a prediction the top 3 factors: "ΔT 8.3 K and speed 1 310 rpm increase the risk" | M | should | Roman |
| 5 | **3D digital twin** (react-three-fiber) | A procedural model of the milling machine: the tool changes color with wear, the spindle glows with temperature, a red warning pulses at risk | L (timebox 2 days) | should | Jakub |
| 6 | **Cost vs. threshold chart** | Why the threshold is not 0.5: the expected-cost curve by threshold | S | could | Roman |
| 7 | **Simulated failures** | If a recommendation is ignored, the machine "breaks" and a corrective work order is created | S | could | Samuel |

Fallback for #5: a 2D SVG diagram of the machine with the same colors. If 3D is not done by Wed 16 Dec, we go with 2D.

## 6. Roles and responsibilities

| Role | Member | Owns | Reviews | Deputy |
|---|---|---|---|---|
| AI expert | Roman Šafranko | data, cleaning, EDA, visualizations, models, metrics, threshold, failure-type model, SHAP, simulator generator, the ML part of the documentation | `ml/`, `data/`, `backend/app/ml/` | Samuel |
| Domain expert | Martin Saxa | knowledge of CNC and failures, action catalog and cost model, **prescriptive engine** (design and implementation), validation scenarios, demo scenario, documentation editor | `backend/app/services/prescriptive/`, `docs/` | Roman |
| Software architect | Samuel Šarkan | architecture, Docker, Azure deployment and CD, DB schema and migrations, API contract, CI, model integration into the API, simulator runner, ADRs, the architecture part of the documentation | `backend/`, infra, `docker-compose*.yml` | Jakub |
| Software engineer | Jakub Spišák | frontend (all screens), UX, charts in the IS, what-if simulator, 3D twin, the user part of the documentation, screenshots | `frontend/` | Samuel |

Rule: every area has an owner (decides) and a deputy (can take over when the owner drops out). The prescriptive engine is deliberately with the domain expert because it is domain logic. It is pure Python without a database and can be written and tested on its own.

## 7. Schedule

Assumption: submission **on Friday 18 Dec 2026**. If the deadline is different, only sprint 3 shifts.

| Sprint | Dates | Goal | Outputs at the end of the sprint |
|---|---|---|---|
| **1 — Foundation and data** | Tue 1 Dec – Sun 6 Dec | Everyone knows what they do and `docker compose up` shows something | Repo + board + issues; walking skeleton (db + api `/health` + web); DB schema v1 + seed; API contract v1; cleaned dataset + EDA + 2 visualizations; `features.py`; action catalog + cost model; FE skeleton + wireframes |
| **2 — Prediction and prescription** | Mon 7 Dec – Sun 13 Dec | The whole loop works end-to-end, even if rough | Compared models + artifacts; inference in the API; prescriptive engine + tests; telemetry ingest; simulator; dashboard, machine detail, recommendations, work orders; **first Azure deployment of the walking skeleton** |
| **3 — Added value and submission** | Mon 14 Dec – Fri 18 Dec | Wow effect + submittable documentation | What-if, 3D twin (or 2D), SHAP, the Models & data page, closed loop, documentation, demo rehearsal; **demo running on Azure (CD pipeline, simulator app)** |

Key dates:

- **Sun 6 Dec**: API contract frozen (changes only via PR approved by Samuel and Jakub)
- **Wed 9 Dec**: first model in `ml/artifacts/current/`, the API loads it
- **Sun 13 Dec**: the end-to-end loop works in `docker compose up` from a clean clone, and the walking skeleton runs on Azure
- **Wed 16 Dec**: feature freeze (afterwards only fixes and documentation)
- **Thu 17 Dec**: demo rehearsal on the Azure URL (whole team, max. 10 min) + clean-clone test on another computer
- **Fri 18 Dec**: submission

Rhythm: a short sync on Monday and Thursday (15 min: what I did, what I'm going to do, what blocks me); a sprint review on Sunday evening (20 min, a demo of what is done on `main`).

## 8. Demo scenario (≈ 8 min)

1. **Fleet overview**: 6 machines, all green, telemetry moves (simulator).
2. On **CNC-03** we switch on the *overheating* scenario: ΔT drops below 8.6 K, speed falls → the probability grows → the machine turns orange. A recommendation appears: **"Adjust spindle speed" (P2, no downtime)** with the alternative **"Cooling service"**, a rationale and costs.
3. **Machine detail**: charts, top factors (SHAP), the digital twin with a glowing spindle.
4. The dispatcher **accepts** the recommendation → a work order is created → assigns a technician → **completes** it → the risk drops (closed loop).
5. On **CNC-05** the *wear* scenario runs: we explain that ML does not predict tool wear (it is random), so the tool-life rule kicks in → **"Tool replacement" (P3)**. A demonstration of the hybrid of ML + domain knowledge.
6. **What-if**: with the sliders we cross the 9 000 W power limit → a power failure.
7. **Models & data**: RF vs. XGBoost; why an accuracy of 96.6 % means nothing (a model that says "nothing ever breaks" has it too).

The demo runs from the public Azure URL; local `docker compose up` is the backup.

Use the [secured demo runbook](secured-demo-runbook.md) for role, machine and simulator verification in Compose and Azure after the secured changes are integrated.

## 9. Documentation outline and who writes it

| Chapter | Author |
|---|---|
| 1. Introduction, the CNC service domain, goals | Martin |
| 2. Data: source, cleaning (decisions), EDA, 2 visualizations | Roman |
| 3. Predictive maintenance: algorithms, methodology (CV, imbalance, threshold), results, comparison, limitations | Roman |
| 4. Prescriptive maintenance: action catalog, factors, decision logic, a worked example, validation scenarios | Martin |
| 5. Integration into the IS: architecture, DB, API, deployment (Docker Compose, Azure) | Samuel |
| 6. User interface and demonstration of the solution (screenshots) | Jakub |
| 7. Added value: simulator, digital twin, what-if, SHAP | Jakub + Roman |
| 8. Conclusion, limitations, further development | Martin |
| Sources (AI4I citation: Matzka 2020) | Martin |

Chapters are written in `docs/report/` in Markdown. At the end Martin merges them into a PDF (e.g. via pandoc or an export from the editor).

## 10. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Synthetic data → suspiciously high scores | The instructor questions the results | Be transparent: comparison of raw and derived features, CV, threshold by cost, admitted limitations |
| TWF/RNF cannot be predicted | Weak recall on wear | Hybrid: the tool-life rule (ADR 0003); we turn the limitation into an argument |
| Last-minute integration | Nothing works together | Walking skeleton in week 1, API contract frozen on 6 Dec, FE first on mock data |
| Docker on Windows (CRLF in scripts, slow bind mounts) | "It doesn't work for me" | `.gitattributes` enforces LF; the frontend runs natively in dev; clean-clone test on 17 Dec |
| scikit-learn version mismatch between training and the API | The model does not load | Training runs in the same image as the API (`trainer` target) |
| Scope creep (3D) | We miss the mandatory things | Timebox 2 days, 2D fallback, feature freeze 16 Dec |
| Azure credit, quotas or cold start | The hosted demo fails or the credit runs out | Keep local Docker Compose as the backup; start the Azure deployment early (sprint 2); stop the DB and simulator when not demoing; min replicas 1 for the api |
| A member drops out | A hole in the project | Deputies in the roles table, small PRs, everything on the board |

## 11. Questions for the instructor

1. Is the synthetic AI4I 2020 dataset acceptable? (It is a common benchmark, modeled on a real milling machine.)
2. Form of submission: PDF documentation + repo + live demo? Expected length of the documentation?
3. The exact date of submission and presentation.
4. Internal login and roles are included in the secured demo (see §4).
5. Is documentation and UI in English acceptable?

## 12. Day one — checklist

- [ ] Samuel: create the GitHub repo, upload this foundation, enable `main` protection (PR + 1 approval), create a GitHub Project.
- [x] Everyone: send their GitHub username → fill in `.github/CODEOWNERS`.
- [ ] Samuel: run `python scripts/create_issues.py` (creates labels, milestones and issues assigned by role).
- [ ] Roman: download the dataset from UCI into `data/raw/ai4i2020.csv`.
- [ ] Kickoff (30 min): go through PLAN and SPEC, confirm the action catalog and the demo scenario.
- [ ] Martin: send the instructor the questions from chapter 11.
