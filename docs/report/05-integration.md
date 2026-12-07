# 5. Integration into the information system

This chapter covers how the predictive model (Chapter [3](03-predictive.md)) and the prescriptive engine (Chapter [4](04-prescriptive.md)) become part of a working information system:
- the architecture and the path of one sensor reading;
- the database;
- the REST API;
- how the model is deployed;
- the dispatcher workflow that closes the loop;
- the deployment with Docker Compose and on Azure;
- how we verify that the whole system works.

The decisions are recorded in the architecture decision records (ADRs) in `docs/adr/`. The detailed specification is `docs/SPEC.md`.

## 5.1 Architecture

The system consists of four runtime components (Figure 5.1):
- **web:** nginx serving the built React application and forwarding `/api/*` to the API;
- **api:** a FastAPI application with the REST API, the model and the prescriptive engine;
- **db:** PostgreSQL 16;
- **simulator:** a virtual fleet of six milling machines.

A fifth component, **trainer**, runs only on demand and produces the model artifacts.

```mermaid
flowchart LR
    user([Dispatcher<br/>browser])
    subgraph rt[Docker Compose locally / Azure Container Apps hosted]
        web["web<br/>nginx + React SPA"]
        api["api<br/>FastAPI /api/v1"]
        sim["simulator<br/>app.sim.runner"]
        db[("db<br/>PostgreSQL 16")]
    end
    trainer["trainer<br/>(on demand, local)"]
    artifacts[["ml/artifacts/current<br/>binary + modes model,<br/>metadata.json"]]
    user -- HTTPS --> web
    web -- "/api/* proxy" --> api
    sim -- "POST /machines/{id}/readings<br/>GET /machines" --> api
    api -- "SQLAlchemy" --> db
    trainer -- "train + export" --> artifacts
    artifacts -- "baked into the api image,<br/>loaded at startup" --> api
```

*Figure 5.1. Components and their communication.*

Four principles shape the design.

1. **One Python codebase.** The API, the simulator and the training share `backend/` and one Docker image with two build targets (`api`, `trainer`).
   - Features are computed in a single function, `app/ml/features.py`, which both training and inference call. Training and inference therefore cannot compute features differently (training–serving skew).
   - Training runs in the same image as the API, so the model is always loaded with the library versions it was trained with.
2. **The simulator is an external client.** It never touches the database. It sends readings through the same public endpoint a real IoT gateway would use, and it learns about scenario changes and repairs only from `GET /machines`. Every simulated reading thus also exercises the API.
3. **The prescriptive engine is a pure function.** `recommend(prediction, reading, machine, catalog, now)` has no database access, no HTTP calls and no hidden clock; the time is passed in as `now`. It is tested in isolation. Storing and deduplicating its output belongs to `recommendation_service`.
4. **The model is an artifact, not code.** The API loads `ml/artifacts/current/` at startup and records it in the `ml_models` table. Retraining replaces files, not code.

Inside the API, routers are thin: they validate the request with Pydantic schemas and call a service. The services (`prediction_service`, `recommendation_service`, `work_order_service`, `machine_service`, `insights_service`) contain the logic and own the database transaction. Service errors (`NotFoundError`, `ConflictError`, `UnavailableError`) are mapped centrally to HTTP 404, 409 and 503 with the body `{"detail": ...}`.

## 5.2 Processing one reading

Figure 5.2 shows the central use case: a new sensor reading arrives, and in the same request it is stored, scored by both models and turned into recommendations.

```mermaid
sequenceDiagram
    autonumber
    participant S as simulator / gateway
    participant A as api (prediction_service)
    participant M as app/ml (model bundle)
    participant E as prescriptive engine
    participant R as recommendation_service
    participant D as PostgreSQL
    S->>A: POST /machines/3/readings
    A->>A: validate physical bounds (422 outside)
    A->>D: INSERT sensor_readings
    A->>M: build_features → binary + modes model
    M-->>A: p_failure, mode probabilities, derived values
    A->>D: INSERT predictions
    A->>E: recommend(prediction, reading, machine, catalog, now)
    E-->>A: priority + recommendations (rationale, factors)
    A->>R: persist
    R->>D: deduplicate, escalate, expire
    R->>D: UPDATE machines.status
    A-->>S: 201 {reading_id, prediction, recommendations}
```

*Figure 5.2. Ingest of one reading.*

The request is validated against physical bounds, the same ones the data cleaning uses (for example 270–330 K air temperature and 500–5,000 rpm), so the model never sees impossible values. The server takes `quality_variant` from the machine and sets the timestamp itself.

`recommendation_service` makes a stream of readings every 5 seconds usable for a dispatcher:
- **Deduplication:** at most one open (`proposed` or `accepted`) recommendation per machine and action. The database guarantees it with a partial unique index. A repeated need updates the existing recommendation instead of creating a new one.
- **Escalation:** if a later reading raises the priority, the proposed recommendation is raised and gets the shorter deadline. An accepted recommendation is never changed automatically.
- **Expiry:** a proposed recommendation that consecutive readings no longer confirm (`miss_count`) expires.
- **Machine status:** recomputed from the highest open priority: P1 → `critical`, P2 → `warning`, P3 → `attention`, otherwise `ok`. In addition, `maintenance` covers a work order in progress that needs downtime, and `offline` a simulated failure.

On the local Docker stack, with the simulator running, the whole ingest takes a median of 54 ms (90th percentile 117 ms; 50 requests over HTTP). The automated test sets a limit of 200 ms.

## 5.3 Database

The data model has ten tables (Figure 5.3). The schema is created only through Alembic migrations, and a seed script fills the reference data: 3 customers, 6 machines, 3 technicians and the action catalog of Chapter 4.

```mermaid
erDiagram
    customers ||--o{ machines : owns
    machines ||--o{ sensor_readings : sends
    sensor_readings ||--|| predictions : "scored as"
    ml_models ||--o{ predictions : "made by"
    predictions ||--o{ recommendations : "leads to"
    action_catalog ||--o{ recommendations : proposes
    recommendations |o--o| work_orders : "accepted as"
    machines ||--o{ work_orders : ""
    technicians |o--o{ work_orders : assigned
    machines ||--o{ machine_events : "fails (simulated)"
    customers {
        int id PK
    }
    machines {
        int id PK
        string code UK
        enum criticality
        numeric hourly_downtime_cost_eur
        enum status
        enum sim_scenario
        int tool_change_seq
    }
    sensor_readings {
        bigint id PK
        int machine_id FK
        timestamptz ts
    }
    predictions {
        bigint id PK
        bigint reading_id FK
        int model_id FK
        float failure_probability
        jsonb mode_probabilities
    }
    ml_models {
        int id PK
        string version
        enum task
        float threshold
        bool is_active
    }
    action_catalog {
        string code PK
        enum action_type
        jsonb effectiveness
    }
    recommendations {
        int id PK
        bigint prediction_id FK
        string action_code FK
        enum priority
        numeric risk_eur
        numeric net_benefit_eur
        text rationale
        jsonb factors
        enum status
    }
    work_orders {
        int id PK
        int recommendation_id FK
        int technician_id FK
        enum kind
        enum status
    }
    technicians {
        int id PK
    }
    machine_events {
        int id PK
        enum mode
    }
```

*Figure 5.3. Entity–relationship diagram (main columns only; machines also link to readings, predictions and recommendations).*

Wherever possible the invariants live in the schema, not only in application code:
- Enumerations (machine status, priorities, recommendation and work-order states, action types) are PostgreSQL enum types with the same values as the API.
- Money and hours are `numeric`; probabilities are `double precision`.
- Check constraints keep costs, hours and counters non-negative and probabilities and the threshold within their ranges.
- `predictions.reading_id` is unique: one prediction per reading.
- `work_orders.recommendation_id` is unique: one work order per recommendation.
- `ml_models` has a unique `(version, task)`. A partial unique index allows at most one active model per task.
- The partial unique index on open recommendations implements the deduplication described in Section 5.2.

Readings and predictions use `bigint` keys and an index on `(machine_id, ts)`, which the latest-reading and time-series queries scan backwards.

The simulator produces about 100,000 readings a day. Measured locally, one reading with its prediction takes about 1 kB, which is acceptable for the demonstration.

## 5.4 REST API

The API has the prefix `/api/v1` and 33 endpoints (method and path pairs). Table 5.1 groups them by resource.

| Resource | Endpoints | Purpose |
|---|---|---|
| Health | `GET /health` | Database and model status (`model_version`) |
| Auth | `POST /auth/login`, `POST /auth/logout`, `GET /auth/session` | Sign-in with a session cookie and CSRF token, sign-out, the signed-in user |
| Accounts | `GET/POST /accounts`, `POST /accounts/{id}/disable` | User accounts with the roles admin and dispatcher (admin only) |
| Machines | `GET /machines`, `GET /machines/{id}`, `GET /machines/archived` | Fleet overview with the latest reading, prediction and primary recommendation; machine detail; archived machines |
| Machine records | `POST /machines`, `PATCH /machines/{id}/record`, `POST /machines/{id}/archive` | Register, edit and archive a machine (admin only) |
| Demo control | `PATCH /machines/{id}` | Change the simulator scenario (`sim_scenario`, the only field it accepts) |
| Telemetry | `POST /machines/{id}/readings`, `GET .../readings`, `GET .../predictions` | Ingest (Section 5.2) and time series for the charts |
| Prediction | `POST /predict` | What-if: prediction and recommendations for arbitrary inputs; stores nothing |
| Recommendations | `GET /recommendations`, `POST .../{id}/accept`, `POST .../{id}/reject` | The dispatcher's decision |
| Work orders | `GET/POST /work-orders`, `PATCH /work-orders/{id}`, `POST .../{id}/complete` | Planning and completing maintenance |
| Events | `POST /machines/{id}/events` | Simulated failure (optional feature) |
| Catalog | `GET /actions`, `GET /technicians` | Reference data |
| Customers | `GET /customers` | Customers for the machine form |
| Insights | `GET /models`, `GET /analytics/fleet`, `GET /analytics/dataset` | Model comparison and threshold, fleet KPIs (expected and avoided loss), dataset analysis |
| Assistant | `POST /assistant/chat` | Read-only AI assistant for signed-in users |

*Table 5.1. Overview of the REST API.*

**The contract is the OpenAPI document of the API.**
- Every endpoint declares a response model, so every response is validated and documented. Interactive documentation (Swagger UI) is served at `/docs`.
- A snapshot of the document, `backend/openapi.json`, is committed in the repository, and a test fails when it differs from the code. Every contract change is therefore visible in code review.
- The frontend generates its TypeScript types from the same document, so a field renamed in the backend breaks the frontend build rather than the running application.
- Conventions: `snake_case` JSON, the dataset's units (K, rpm, Nm, min, W, €), time in UTC (ISO 8601), pagination with `limit` and `offset`.
- Errors: `{"detail": ...}`, with 404 for an unknown id, 409 for an action not allowed in the current state, 422 for invalid input and 503 when no model is loaded.

## 5.5 Model deployment

At startup the API loads the model bundle from `MODEL_DIR`:
- the binary failure model;
- the failure-mode model;
- `metadata.json` with the version, features, cost-based threshold and library versions.

The API then registers the bundle in `ml_models` as two rows with the same version and deactivates the previous version. Every prediction stores the model that made it, so a chart shows each historical point with the threshold it was judged by, even after a retrain.

Some details matter in operation:
- **Version check.** The loader compares the scikit-learn version in the metadata with the installed one and logs a warning on a mismatch.
- **Startup without a model.** The API still starts; prediction endpoints answer 503 with instructions for training, so the rest of the information system stays usable.
- **Single-threaded inference.** The forests are trained with all CPU cores (`n_jobs=-1`). For a single reading the thread pool costs more than the prediction itself, so the API sets `n_jobs=1` after loading. This cut one prediction from about 240 ms to about 45 ms, with identical probabilities.
- **Model inside the image.** The artifacts (about 2.6 MB) are copied into the API image, so the same image runs locally and on Azure without a shared volume. After retraining, the image is rebuilt.

## 5.6 The closed loop: from a recommendation to a healthy machine

The dispatcher's work follows the state machines in Figure 5.4.

```mermaid
stateDiagram-v2
    direction LR
    state "Recommendation" as R {
        [*] --> proposed: engine
        proposed --> accepted: accept
        proposed --> rejected: reject (with a reason)
        proposed --> expired: no longer confirmed / machine serviced
        accepted --> done: work order completed
        accepted --> rejected: work order cancelled
    }
    state "Work order" as W {
        [*] --> new
        [*] --> planned: technician or date given
        new --> planned
        new --> in_progress
        planned --> in_progress
        in_progress --> completed: complete
        new --> cancelled
        planned --> cancelled
        in_progress --> cancelled
    }
```

*Figure 5.4. Life cycle of a recommendation and of a work order (`completed` is the `done` state of a work order).*

Accepting a recommendation creates a work order with the recommendation's action and priority. Its kind follows from the action type, for example `monitoring` → `inspection` and `immediate` → `corrective`.

Completing the work order closes the loop:
1. The recommendation becomes `done`.
2. The machine's scenario returns to `normal`.
3. A tool replacement increments `tool_change_seq`.
4. The machine's proposed recommendations expire, unless they are more urgent than the work order.

The simulator sees the change on its next `GET /machines`. It resets the tool wear when `tool_change_seq` grows and removes the fault when the scenario is `normal`. The next readings are healthy and the machine is shown as `ok`. The whole demonstration therefore runs through the API, with no manual change in the database.

The completed recommendations feed the fleet KPI *avoided loss*: the sum of their positive net benefits, i.e. the expected failure cost the action removed minus what the action cost.

As an optional extension, the simulator can also produce failures (`SIM_FAILURES=true`). A failure needs an active fault scenario whose AI4I failure rule has held for a number of consecutive readings (`SIM_FAILURE_AFTER_CYCLES`, by default 2 minutes). The story is "an ignored alert ends in a breakdown". The simulator then reports the failure through `POST /machines/{id}/events`. The API records it, creates a corrective P1 work order and marks the machine `offline`. The machine stops sending readings until that work order is completed.

## 5.7 Deployment

### Docker Compose

The whole system starts with two commands on any computer with Docker:

```bash
cp .env.example .env
docker compose up --build
```

| Service | Image | Port (host) | Role |
|---|---|---|---|
| `db` | `postgres:16-alpine` | 5433 | Database with a named volume; healthcheck `pg_isready` |
| `api` | `backend/Dockerfile`, target `api` | 8000 | REST API; the entrypoint runs `alembic upgrade head` and the seed, then the server |
| `simulator` | the same image, command `python -m app.sim.runner` | none | Virtual fleet; starts when the API is healthy |
| `web` | `frontend/Dockerfile` (Node build → nginx) | 8080 | The user interface, `/api/*` proxied to `api` |
| `trainer` | `backend/Dockerfile`, target `trainer` (profile `train`) | none | Cleaning, training and export into `ml/artifacts/current/` |

*Table 5.2. Docker Compose services.*

The services start in dependency order, guarded by health checks: database → API → simulator and web. All configuration is in environment variables with working defaults, listed in `.env.example` and `docs/SPEC.md` §8: database credentials, ports, the model and reports directories, and the simulator's tick, wear speed and failures. Database port 5433 avoids a clash with a locally installed PostgreSQL. Python libraries are pinned to exact versions, because loading the model depends on them.

### Azure

The hosted deployment reuses the same images ([ADR 0004](../adr/0004-azure-deployment.md), Figure 5.5):
- **Azure Container Apps:** one Consumption environment runs `web` (external HTTPS ingress), `api` (external ingress for Swagger, at least one replica during the demonstration) and `simulator` (no ingress, one replica, a 15-second tick to save resources).
- **Azure Database for PostgreSQL – Flexible Server:** replaces the `db` container. It runs PostgreSQL 16 on the smallest Burstable tier and requires TLS, so `DATABASE_URL` carries `sslmode=require` and is stored as a Container Apps secret.
- **Azure Container Registry:** stores the images.
- **Training** is not deployed. The model travels inside the API image.

```mermaid
flowchart LR
    user([Browser]) -- HTTPS --> web
    subgraph rg[Resource group rg-cnc-servis]
        subgraph env[Container Apps environment]
            web["web<br/>external ingress"]
            api["api<br/>external ingress, min 1 replica"]
            sim["simulator<br/>no ingress, 1 replica"]
        end
        acr[("Container Registry")]
        pg[("PostgreSQL Flexible Server<br/>TLS required")]
    end
    gh["deploy.sh"]
    web -- "/api/* (HTTPS)" --> api
    sim -- "REST (HTTPS)" --> api
    api -- "DATABASE_URL (secret)" --> pg
    gh -- "build + push" --> acr
    acr -- "images" --> env
```

*Figure 5.5. Azure deployment.*

Container Apps was chosen over App Service and AKS:
- It runs the existing containers unchanged, including the background simulator, with managed ingress and revisions. App Service's multi-container (Docker Compose) support is being retired, and Azure Container Instances offers no managed ingress.
- Its free monthly grant fits a student subscription.
- Unlike AKS, it needs no cluster administration, which would be too costly for a team of four in three weeks.

To save credit, the database server and the simulator are stopped when no demonstration is running, and the resource group is deleted after grading.

The resources are created and the application is deployed by one repeatable script, `infra/azure/deploy.sh`. It also builds and pushes the images; a GitHub Actions workflow for this step is planned (task ARCH-13). The student subscription allows only five European regions. The applications run in Germany West Central and the database in Denmark East, because no allowed region could provide both Container Apps and the small database server.

The system was first deployed on 7 December 2026. The end-to-end test described in Section 5.8 passed against the public HTTPS address in 60 seconds, with the real model and the running simulator.

## 5.8 Verification

The integration is verified automatically at three levels, all in the continuous integration pipeline (GitHub Actions), which runs on every pull request:

| Level | What it checks | Scope |
|---|---|---|
| Backend tests (`backend` job) | Services and API against a real PostgreSQL: ingest, deduplication, escalation and expiry, the whole loop from ingest to completion, simulated failures, the simulator against a mock API, the contract snapshot, model loading | 241 tests, ruff lint and format |
| ML tests (`ml` job) | Cleaning, training, threshold selection and export | 55 tests, ruff |
| End-to-end (`e2e` job) | A clean checkout, `docker compose up --build`, then `scripts/smoke_test.py`: the demonstration scenario through the REST API with the real model and the running simulator | 1 scenario, 10 checked steps |

*Table 5.3. Automated verification.*

The end-to-end test does exactly what a grader does after cloning the repository. It waits for the model, checks that every machine sends readings and sends one reading of a clear heat-dissipation failure. It then switches CNC-03 into the overheating scenario, waits for the recommendation, accepts it with a technician, completes the work order and checks that the machine is `ok` again. It uses only the Python standard library, so it also runs against the Azure deployment (`--api https://...`).

We also ran it on a fresh clone of the repository:
- **Linux (CI):** passed. The job took 2 min 13 s, including training a quick model because the artifacts were not yet committed.
- **Windows 11 with Docker Desktop:** passed. Building the images without a cache, starting the stack and running the test took 2 min 47 s.
