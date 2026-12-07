# Technical Specification — CNC Servis

> Source of truth for **what** we are building. Order and deadlines are in [`PLAN.md`](PLAN.md). Every change to this file goes through a PR approved by the owner of the affected section (named in the heading).
> Numeric parameters marked ⚙️ are default values. The domain expert may adjust them, but the change must be reflected in the seed and in the tests.

## 0. Conventions

- **Language:** everything in English (code, identifiers, JSON keys, commits, UI texts, documentation).
- **JSON:** `snake_case` in the API and in the frontend types (types are generated from OpenAPI, nothing is mapped by hand).
- **Units:** the API and DB use the dataset units (K, rpm, Nm, min, W, €). The frontend displays temperatures in °C (K is shown in the tooltip).
- **Time:** `timestamptz`, ISO 8601 in UTC; the frontend displays it in `Europe/Bratislava`.
- **Failure modes:** `TWF` tool wear, `HDF` heat dissipation, `PWF` power, `OSF` overstrain, `RNF` random failure (not modeled).

---

## 1. Architecture *(owner: Samuel)*

```text
┌───────────── docker compose ─────────────────────────────────────────────┐
│                                                                          │
│  web  (nginx:alpine, :8080→80)                                           │
│   ├─ /            built React (Vite)                                     │
│   └─ /api/*  ──▶  api (FastAPI, :8000)                                   │
│                    ├─ /api/v1/...   REST, OpenAPI at /docs               │
│                    ├─ app/ml        loads the model from /models/current │
│                    ├─ app/services/prescriptive   prescriptive engine    │
│                    └──▶ db (postgres:16-alpine, :5433→5432)              │
│                                                                          │
│  simulator (same image as api, command python -m app.sim.runner)         │
│   └─ every N s: POST /api/v1/machines/{id}/readings                      │
│                                                                          │
│  trainer (profile "train", target "trainer" of the same Dockerfile)      │
│   └─ python ml/src/train.py → ml/artifacts/current/                      │
└──────────────────────────────────────────────────────────────────────────┘
```

Principles:

1. **One Python codebase** (`backend/`) serves the API, the simulator and training. `app/ml/features.py` is the only place where features are computed, so training and inference cannot diverge.
2. **The simulator is an external client.** It communicates only through the public REST API, just as a real IoT gateway would. This also proves that the API works.
3. **The prescriptive engine is a pure function** (input → output, no DB, no HTTP). It can be tested without starting anything.
4. **The model is an artifact, not code.** The API loads `ml/artifacts/current/` at startup and registers it in the `ml_models` table.

Ports (local): web `8080`, api `8000` (Swagger `http://localhost:8000/docs`), db `5433` (to avoid a clash with a local Postgres), Vite dev `5173`.

**Hosted deployment:** the same containers (`web`, `api`, `simulator`) run on Azure Container Apps with Azure Database for PostgreSQL – Flexible Server instead of the `db` container (see §8.1 and [ADR 0004](adr/0004-azure-deployment.md)). Local development stays on Docker Compose.

---

## 2. Data model *(owner: Samuel; domain values: Martin)*

Migrations only through Alembic. Every table has `id` (PK) and `created_at timestamptz default now()` unless stated otherwise.

| Table | Columns | Notes |
|---|---|---|
| `customers` | `name`, `ico` null, `contact_email`, `contact_phone` null, `address` null | Customers of the service company |
| `machines` | `customer_id` FK, `code` unique, upper case, up to 32 characters (e.g. `CNC-03`), `name`, `model`, `criticality` enum `A/B/C`, `hourly_downtime_cost_eur` numeric, `quality_variant` enum `L/M/H`, `status` enum, `sim_scenario` enum, `tool_change_seq` int default 0, `installed_at` date null, `archived_at` timestamptz null | `status`: `ok`, `attention`, `warning`, `critical`, `maintenance`, `offline`. `sim_scenario`: `normal`, `overheat`, `overload`, `power`, `wear`. `archived_at` is set when the machine is archived (§3, "Machine records"); the history stays |
| `sensor_readings` | `machine_id` FK, `ts`, `quality_variant`, `air_temp_k`, `process_temp_k`, `rotational_speed_rpm` int, `torque_nm`, `tool_wear_min` int, `source` enum `simulator/manual/import` | Index `(machine_id, ts)` (scanned backwards for the latest). `id` is `bigint`. `quality_variant` is copied from the machine at ingest |
| `ml_models` | `version`, `task` enum `binary/modes`, `algorithm`, `features` jsonb, `threshold` null, `metrics` jsonb, `artifact_path`, `trained_at`, `is_active` bool | Unique `(version, task)`: one export bundle registers a binary and a modes model with the same `version`. Partial unique index: at most 1 active model per `task` |
| `predictions` | `reading_id` FK unique (on delete cascade), `machine_id` FK, `model_id` FK, `ts`, `failure_probability`, `is_failure_predicted` bool, `mode_probabilities` jsonb, `derived` jsonb, `top_factors` jsonb null | `derived` = ΔT, power, strain, remaining tool life (rule) and, if the RUL model is loaded, `tool_life_remaining_pred_min` (learned, ≥ 0, 0.1 min). `model_id` = the binary model (the modes model has the same `version`). `ts` = the reading's `ts`, index `(machine_id, ts)`. `id` is `bigint` |
| `action_catalog` | `code` PK, `name`, `action_type` enum, `description`, `parts_cost_eur`, `labor_hours`, `downtime_hours`, `productivity_loss_hours`, `effectiveness` jsonb, `applicability` jsonb, `active` bool | Seeded from §5.2. `action_type`: `immediate`, `preventive`, `parameter`, `planning`, `monitoring`. `applicability` keys: `priority`, `tool_wear_min_gte`, `torque_nm_gte`, `fallback` (`{}` = always), documented in `backend/app/seed/data.py` |
| `recommendations` | `prediction_id` FK, `machine_id` FK, `action_code` FK, `priority` enum `P1–P4`, `risk_eur`, `action_cost_eur`, `net_benefit_eur`, `deadline_at`, `rationale` text, `factors` jsonb, `is_primary` bool, `status` enum, `miss_count` int default 0, `decided_at` null, `decision_note` null, `updated_at` | `status`: `proposed`, `accepted`, `rejected`, `expired`, `done`. At most 1 open (`proposed`/`accepted`) per (machine, action) pair |
| `technicians` | `name`, `specialization`, `email`, `active` | |
| `work_orders` | `machine_id` FK, `recommendation_id` FK null unique, `technician_id` FK null, `action_code` FK, `kind` enum, `priority`, `status` enum, `planned_for` null, `started_at` null, `completed_at` null, `actual_cost_eur` null, `notes` null | `kind`: `preventive`, `corrective`, `inspection`, `parameter_change`. `status`: `new`, `planned`, `in_progress`, `done`, `cancelled` |
| `accounts` | `username` unique, lowercase, `password_hash`, `role` enum `admin/dispatcher`, `disabled_at` null | Users who sign in (§3). Technicians are not users |
| `account_sessions` | `account_id` FK (on delete cascade), `token_hash` unique, `expires_at` | One signed-in browser; signing out deletes the row |
| `machine_events` *(could)* | `machine_id`, `type` (`failure`), `mode`, `ts` | Only with `SIM_FAILURES=true` |

**Seed** (Martin prepares the values, Samuel writes them into the seed script): 3 customers, 6 machines (`CNC-01` to `CNC-06`, a mix of criticality A/B/C and variants L/M/H), 3 technicians, the action catalog from §5.2. The values are in `backend/app/seed/data.py`. `python -m app.seed` (run by `entrypoint.sh` after the migrations) inserts each group (catalog, customers + machines, technicians) only when its table is empty, so it never overwrites data changed through the API; changed seed values apply after `docker compose down -v`.

Money and hours are `numeric` (12,2 / 6,2), probabilities `double precision`. Enum types are PostgreSQL enums with the values listed here (the same values as in the API).

**Machine status** is derived from the highest priority of an open recommendation: P1 → `critical`, P2 → `warning`, P3 → `attention`, none/P4 → `ok`. A work order in `in_progress` with an action that requires downtime → `maintenance`. A simulated failure → `offline`.

**Retention:** with 6 machines and a 5 s tick the simulator produces about 100 thousand readings per day. Measured locally, a reading with its prediction takes about 1 kB, so roughly 100 MB a day. That is fine for the demo (not implemented). Optionally add an endpoint or a job that deletes simulated readings older than 24 h (predictions with recommendations are not deleted). On a small managed database (§8.1) this retention job matters more.

---

## 3. REST API *(owner: Samuel; baseline contract frozen on 6 Dec)*

Prefix `/api/v1`. Errors in the format `{"detail": "..."}` (FastAPI standard). Pagination `?limit=&offset=`. The frontend generates its TS types from `/openapi.json` (`npm run gen:api`).

| Method | Path | Description |
|---|---|---|
| GET | `/health` | `{"status":"ok","db":true,"model_version":"..."}` |
| GET | `/machines` | List of active (not archived) machines + latest reading, latest prediction, highest priority (for the dashboard) |
| POST | `/machines` | *(admin)* Register a machine: body `MachineInput` `{customer_id, code, name, model, criticality, quality_variant, installed_at?}` → 201 `MachineRecord`; 409 `machine_code_taken`, 422 (also an unknown `customer_id`) |
| GET | `/machines/archived` | Archived machines `[{id, code, name, archived_at}]`, the latest first |
| GET | `/machines/{id}` | Machine detail |
| PATCH | `/machines/{id}` | Change `sim_scenario` (demo control); 409 `machine_archived` |
| PATCH | `/machines/{id}/record` | *(admin)* Edit the master data: body `MachineEdit` (any of the `MachineInput` fields, at least one; `installed_at: null` clears the date) → `MachineRecord`; 409 `machine_code_taken`, `machine_archived` |
| POST | `/machines/{id}/archive` | *(admin)* Archive the machine → `MachineRecord`; 409 `machine_has_open_work_orders`; repeating it returns the record |
| GET | `/customers` | Customers `[{id, name}]` for the machine form |
| POST | `/machines/{id}/readings` | **Reading ingest** → store reading → prediction → prescription → store everything → return the prediction with recommendations |
| GET | `/machines/{id}/readings?since=&limit=` | Time series for charts: the latest `limit` readings (default 200), after `since` if given, sorted by `ts` ascending |
| GET | `/machines/{id}/predictions?since=&limit=` | Probability history: the latest `limit` predictions (default 200), after `since` if given, sorted by `ts` ascending; item format below |
| POST | `/machines/{id}/events` | *(could)* simulated failure: body `{mode}` → `machine_events` row, corrective P1 `EMERGENCY_STOP` work order, machine `offline` (409 if already offline) |
| POST | `/predict` | **What-if**: stateless prediction + recommendations, **stores nothing** |
| GET | `/recommendations?status=&priority=&machine_id=` | List of recommendations |
| POST | `/recommendations/{id}/accept` | Body: `{technician_id?, planned_for?, note?}` → creates a `work_order`, the recommendation moves to `accepted` |
| POST | `/recommendations/{id}/reject` | Body: `{note}` (rationale required) |
| GET / POST | `/work-orders` | List / manual creation of a work order |
| PATCH | `/work-orders/{id}` | Change status, technician, date |
| POST | `/work-orders/{id}/complete` | Body: `{actual_cost_eur?, notes?}` → `done`; recommendation → `done`; machine: `sim_scenario=normal`; if `action_code=TOOL_REPLACE`, then `tool_change_seq += 1` |
| GET | `/actions` | Action catalog |
| GET | `/technicians` | Technicians |
| GET | `/models` | Registered models + metrics + algorithm comparison (for the Models & data page) |
| GET | `/analytics/fleet` | KPIs: machine counts by status, open recommendations by priority, expected loss = for each machine the `risk_eur` of its most recent open primary (`is_primary`) recommendation, summed over machines (alternatives repeat the same `risk_eur`, so they are not added; an `accepted` one counts until its work order is done, because the machine is still at risk), avoided loss (sum of the positive `net_benefit_eur` of completed ones) |
| POST | `/auth/login` | Body: `{username, password}` → starts a session (cookie), returns `{account, expires_at, csrf_token}` |
| GET | `/auth/session` | The signed-in user, the same response as `/auth/login` |
| POST | `/auth/logout` | Ends the session (204) |
| GET | `/accounts` | *(admin)* User accounts |
| POST | `/accounts` | *(admin)* Body: `{username, password, role}` → new account; 409 `username_taken` |
| POST | `/accounts/{id}/disable` | *(admin)* The user is signed out and cannot sign in (204); 409 `cannot_disable_self`, `last_admin` |
| GET | `/analytics/dataset` | Dataset summary and data for the 2 EDA charts (precomputed in `ml/reports/eda.json`) |
| POST | `/assistant/chat` | Read-only AI assistant: body `{messages, machine_id?}` → `{answer, sources, model, context_at, truncated}` (§8.2). 503 without `GROQ_API_KEY`, 429 / 502 when Groq is rate limited / failing |

### Secured demo (capabilities by role)

The operations and their schemas are in `backend/openapi.json`; sessions, CSRF, accounts and the simulator token are specified in §3 (Sign-in and roles).

| Capability | Admin | Dispatcher | Simulator | Anonymous |
|---|---|---|---|---|
| Health and sign-in entry point | Yes | Yes | Health only | Yes |
| Current session and logout | Own session | Own session | — | — |
| Active fleet, detail and operational reads | Yes | Yes | Active fleet only | — |
| Scenario, what-if, recommendations and work-order operations | Yes | Yes | — | — |
| Account list, create and disable | Yes | — | — | — |
| Customer lookup, machine registration, edit and archive | Yes | — | — | — |
| Archived machine index, detail and history | Yes | Yes | — | — |
| Reading ingest and enabled simulation events | — | — | Active machines only | — |


**Machine fields.** Admins manage the name, code, model, customer, criticality, quality variant and installation date. Codes are canonical uppercase and remain unique across active and archived machines. Unknown customer IDs are invalid (422). Calculate hourly downtime cost from criticality (§5.3) and preserve it on edits unrelated to criticality. New records and the existing seed fleet start active. New records start in the `normal` simulation scenario with zero tool changes and no readings, predictions or recommendations. The system owns operational status, scenario, tool changes and history. The existing `PATCH /machines/{id}` accepts only `sim_scenario` in the secured release. Machine record edits use `PATCH /machines/{id}/record`.

**Archive.** Add nullable `archived_at` to machine detail. Reject archiving while any work order is `new`, `planned` or `in_progress` (`machine_has_open_work_orders`). Serialize archival with work-order creation and telemetry ingest for the same machine. Repeating an archive of an archived machine returns its current record. Archived machines leave the active fleet and simulator polling. Reject ingest, scenario changes, new work orders and recommendation acceptance for an archived machine with 409 (`machine_archived`). Expire remaining proposed recommendations on archive. Keep historical readings, predictions, recommendations and orders accessible from the archived-machine index and existing machine detail.

**Errors.** Return 401 for missing, expired or revoked sessions and invalid credentials. Return 403 for authenticated callers lacking a required role or for a rejected CSRF token or origin. Return 404 for an unknown resource ID. Return 409 with a stable conflict string in `detail` (such as `username_taken` or `machine_code_taken`). Return 422 for invalid field values using FastAPI's validation detail. Clients should use the status and conflict string to show the appropriate action.

### Example: `POST /api/v1/predict`

Request:

```json
{
  "machine_id": 3,
  "quality_variant": "M",
  "air_temp_k": 302.1,
  "process_temp_k": 310.4,
  "rotational_speed_rpm": 1310,
  "torque_nm": 52.3,
  "tool_wear_min": 140
}
```

`machine_id` is optional. Without it, the context "criticality B, €150/h" is used.

Response (probability values are illustrative):

```json
{
  "model_version": "2026-12-09T1400-rf",
  "failure_probability": 0.72,
  "threshold": 0.30,
  "is_failure_predicted": true,
  "mode_probabilities": {"TWF": 0.02, "HDF": 0.68, "PWF": 0.03, "OSF": 0.05},
  "derived": {"delta_t_k": 8.3, "power_w": 7175, "strain_min_nm": 7322, "tool_life_remaining_min": 60, "tool_life_remaining_pred_min": 57.4},
  "top_factors": [
    {"feature": "delta_t_k", "value": 8.3, "contribution": 0.31},
    {"feature": "rotational_speed_rpm", "value": 1310, "contribution": 0.22},
    {"feature": "torque_nm", "value": 52.3, "contribution": 0.07}
  ],
  "priority": "P2",
  "recommendations": [
    {
      "action_code": "SPEED_ADJUST", "is_primary": true, "priority": "P2",
      "risk_eur": 972.5, "action_cost_eur": 34.5, "net_benefit_eur": 495.6,
      "deadline_at": "2026-12-10T18:00:00Z",
      "rationale": "Failure probability 72 % (threshold 30 %), most likely a heat dissipation failure (HDF 68 %): the temperature difference of 8.3 K and the speed of 1,310 rpm are below the cooling limit. Expected loss without intervention: €973. Recommended: adjust the spindle speed (cost €35, no downtime, net benefit €496). Priority P2: carry out by the end of the shift."
    },
    {
      "action_code": "COOLING_SERVICE", "is_primary": false, "priority": "P2",
      "risk_eur": 972.5, "action_cost_eur": 382.5, "net_benefit_eur": 351.9,
      "deadline_at": "2026-12-10T18:00:00Z",
      "rationale": "Alternative: cooling service (€382, 1.5 h downtime, net benefit €352) fixes the cause permanently."
    }
  ]
}
```

`derived.tool_life_remaining_pred_min` (float >= 0, 0.1 min, or `null`) is the learned remaining tool life (§4.3, AI-11). It is `null` when `model_rul.joblib` is not loaded and for predictions stored before the model existed. The rule-based `tool_life_remaining_min` stays and is the only one the prescriptive engine uses.

### Example: `GET /api/v1/machines/{id}/predictions` item

One item per stored prediction. `ts` is the timestamp of the reading, `model_version` and `threshold` come from the model that made the prediction (`ml_models`), so old points keep the threshold they were judged by after a retrain.

```json
{
  "id": 1842,
  "reading_id": 1842,
  "ts": "2026-12-10T10:42:05Z",
  "model_version": "2026-12-09-rf-v1",
  "failure_probability": 0.72,
  "threshold": 0.30,
  "is_failure_predicted": true,
  "mode_probabilities": {"TWF": 0.02, "HDF": 0.68, "PWF": 0.03, "OSF": 0.05},
  "derived": {"delta_t_k": 8.3, "power_w": 7175, "strain_min_nm": 7322, "tool_life_remaining_min": 60, "tool_life_remaining_pred_min": 57.4},
  "top_factors": [
    {"feature": "delta_t_k", "value": 8.3, "contribution": 0.31},
    {"feature": "rotational_speed_rpm", "value": 1310, "contribution": 0.22},
    {"feature": "torque_nm", "value": 52.3, "contribution": 0.07}
  ]
}
```

`top_factors` is filled only for predictions with `failure_probability >= threshold` (§4.6); below the threshold it is `null`, and the UI shows an empty state.

### Example: `POST /api/v1/assistant/chat`

```json
// request: 1-10 messages, the last one from the user; a user message has 1-1000 characters,
// an assistant message (history the client sends back) 1-4000
{ "messages": [{"role": "user", "content": "Which machine is most at risk?"}], "machine_id": null }
// response 200
{
  "answer": "CNC-03 (criticality A) has a 72.0 % failure probability, mostly heat dissipation. ...",
  "sources": ["fleet KPIs", "machines overview", "recommendation 12", "work orders", "model rf-2026-12-06"],
  "model": "openai/gpt-oss-120b",
  "context_at": "2026-12-07T10:00:00Z",
  "truncated": false
}
```

### Contract v1 (ARCH-05)

The full contract (every request and response schema) is the OpenAPI document of the API. Its snapshot `backend/openapi.json` is committed: `python -m app.openapi` regenerates it, and a test fails when it is out of date, so every contract change shows up as a diff in the PR. The frontend generates its types from it (`npm run gen:api`). Decisions on top of the table above:

- Path parameters are named `{id}`. List endpoints take `?limit=&offset=` (default 100, at most 1000). Time series (`/readings`, `/predictions`) return the latest `limit` items (default 200, at most 1000) sorted by `ts` ascending, and `since` is exclusive (`ts > since`).
- `POST /machines/{id}/readings` takes only the measured values (+ optional `source`, default `simulator`). `quality_variant` comes from the machine and `ts` is set by the server. Response: `{reading_id, prediction, recommendations}`.
- Inputs of the ingest and of `/predict` are validated against physical bounds (the same as `clean.py`: air 270–330 K, process 280–340 K, 500–5,000 rpm, 0–200 Nm, 0–500 min) → 422 outside them. The what-if sliders use the narrower training ranges `input_ranges` from `GET /models`.
- `mode_probabilities` always has exactly the keys `TWF`, `HDF`, `PWF`, `OSF`.
- Recommendations carry `is_primary`; alternatives of the same prediction are separate items with `is_primary = false` and the same `risk_eur`.
- `factors` of a recommendation: `p_failure`, `most_likely_mode`, `risk_eur`, `action_cost_eur`, `net_benefit_eur`, `downtime_hours`, `criticality`, `hourly_downtime_cost_eur`, `deadline_hours` (filled by the prescriptive engine).
- `GET /analytics/fleet` returns `expected_loss_eur` (the expected loss of the fleet) and `avoided_loss_eur` (the positive `net_benefit_eur` of completed recommendations; a completed action that cost more than the risk it removed counts as 0).
- `accept` returns the created work order, `reject` the updated recommendation. `PATCH /work-orders/{id}` cannot set `done`; that only happens via `.../complete`. Empty PATCH bodies and `status: null` → 422.
- Responses denormalize the names the UI shows: `customer_name`, `machine_code`, `action_name`, `technician_name`.
- `GET /models` is a subset of `ml/reports/metrics.json` plus `active_model` (null without a model); `GET /analytics/dataset` is `ml/reports/eda.json`.
- Errors: `{"detail": "..."}`; for 422 `detail` is FastAPI's list of validation errors. 404 unknown id, 409 not allowed in the current status, 503 no active model (or, for `GET /models` and `GET /analytics/dataset`, no training reports in `REPORTS_DIR`).

### Dispatcher workflow (ARCH-07)

- `accept` creates the work order with the recommendation's action and priority. The kind follows the action type: `immediate` → `corrective`, `preventive` → `preventive`, `parameter` and `planning` → `parameter_change`, `monitoring` → `inspection`. A new work order is `planned` when it has a technician or a date, otherwise `new`.
- `PATCH /work-orders/{id}` to `in_progress` sets `started_at`. Assigning or clearing the technician or the date without a `status` moves a `new`/`planned` work order between those two by the same rule as on creation. Cancelling the work order of a recommendation moves its `accepted` recommendation to `rejected` ("work order cancelled"), so the engine may propose the action again. A `done` or `cancelled` work order cannot change any more (409).
- `complete`: work order `done` (`completed_at`, `started_at` if missing), its recommendation `done`, machine `sim_scenario = normal`, `TOOL_REPLACE` → `tool_change_seq += 1`, a simulated failure (`offline`) is cleared once no corrective work order of the machine is open, and the machine's `proposed` recommendations expire unless their priority is higher than that of the work order (the machine has just been serviced; new readings propose again if still needed). Any completed work order resets the scenario, not only one that matches it.
- After every change the machine status is recomputed (§2).
- `PATCH /machines/{id}/record` with a new `criticality` also sets `hourly_downtime_cost_eur` (§5.3); an edit that does not change the criticality keeps it.

### Machine records (ARCH-15)

- **Who:** only an admin registers, edits and archives. Dispatchers read `GET /customers` and `GET /machines/archived`; the simulator does neither.
- **Fields:** `code` is trimmed and stored upper case (`^[A-Z0-9][A-Z0-9-]*$`, up to 32), unique among active and archived machines (409 `machine_code_taken`). `name` and `model` up to 120 characters. An unknown `customer_id` is 422 (`detail` as FastAPI's validation errors, `loc: ["body", "customer_id"]`). A new machine is `ok`, scenario `normal`, no tool changes, no history; its `hourly_downtime_cost_eur` comes from the criticality (§5.3). The system owns status, scenario, tool changes and history.
- **Archive:** refused with 409 `machine_has_open_work_orders` while a work order is `new`, `planned` or `in_progress`. It sets `archived_at`, expires the machine's `proposed` recommendations and takes the machine out of `GET /machines` (so also out of the simulator's polling) and out of `GET /analytics/fleet` (counts, expected and avoided loss). Readings, predictions, recommendations and work orders stay readable (`GET /machines/{id}` and its series, the lists). Archiving locks the machine row, as ingest, new work orders and accepting a recommendation do, so they cannot interleave.
- **Archived machine:** a reading, a scenario change, a record edit, a simulated failure, a new work order and accepting a recommendation answer 409 `machine_archived`.

### Sign-in and roles (ARCH-14)

| Who | How they sign in | What they may do |
|---|---|---|
| `admin` | username + password | Everything except sending telemetry |
| `dispatcher` | username + password | The same without `/accounts` and without registering, editing or archiving machines (`POST /machines`, `PATCH /machines/{id}/record`, `POST /machines/{id}/archive`) |
| simulator | `Authorization: Bearer <SIMULATOR_TOKEN>` | `GET /machines`, `POST /machines/{id}/readings` and `/events` (active machines only) |
| anonymous | | `GET /health`, `POST /auth/login` |

- **Assistant:** `POST /assistant/chat` needs a signed-in admin or dispatcher like every business endpoint.
- **Where it is on:** by default everywhere; `docker-compose.yml` and `.env.example` switch it off (`AUTH_ENABLED=false`), so that the demo starts from a clean clone with two commands and no password in Git. When off, every caller is a local admin and `GET /auth/session` says so.
- **Errors:** 401 not signed in (or an expired session, a wrong token, invalid credentials), 403 not allowed for the role, or a wrong CSRF token or origin, 429 too many sign-ins.
- **Session:** the cookie `cnc_session` (HttpOnly, SameSite=Lax, path `/api/v1`, Secure unless `SESSION_COOKIE_SECURE=false`) lasts 8 hours. The DB stores only its hash. Disabling an account, a new password and a new role end all its sessions.
- **CSRF:** a request with the cookie that changes something must carry the `csrf_token` of the session in `X-CSRF-Token`. A request with an `Origin` header must come from `TRUSTED_ORIGINS`; this applies to the sign-in, too.
- **Passwords:** at least 12 characters, stored as Argon2id hashes. After 10 failed sign-ins a username is blocked for up to 5 minutes. The counter is in memory, because the API runs in one process.
- **Accounts:** there are no default ones. The operator creates the first admin and resets passwords in the api container; the command asks for the password:

```bash
docker compose exec api python -m app.accounts create NAME            # an admin; --role dispatcher
docker compose exec api python -m app.accounts reset-password NAME
docker compose exec api python -m app.accounts set-role NAME dispatcher
```

On Azure: `az containerapp exec -g rg-cnc-servis -n api --command "python -m app.accounts create NAME"`.

---

## 4. Machine learning *(owner: Roman)*

### 4.1 Data and cleaning

Source: `data/raw/ai4i2020.csv` (UCI, CC BY 4.0, 10,000 × 14). Script `ml/src/clean.py` → `data/processed/ai4i_clean.parquet` + `ml/reports/cleaning.json` (what changed and how many rows).

Column renaming: `Type` → `quality_variant`, `Air temperature [K]` → `air_temp_k`, `Process temperature [K]` → `process_temp_k`, `Rotational speed [rpm]` → `rotational_speed_rpm`, `Torque [Nm]` → `torque_nm`, `Tool wear [min]` → `tool_wear_min`, `Machine failure` → `failure`, modes in lowercase.

Verified properties and decisions (verified on a copy of the dataset with 10,000 rows; to be repeated on the file from UCI):

| Finding | Count | Decision |
|---|---|---|
| Missing values, duplicate rows | 0 / 0 | Verify with a test, change nothing |
| The first column may have a BOM in the header (`﻿UDI`); the documentation calls it UID, the CSV has UDI | — | Read with `encoding="utf-8-sig"`; drop `UDI` and `Product ID` (identifiers, not features) |
| Positive class `failure = 1` | 339 (3.39 %) | Strong imbalance → class weights, PR-AUC, cost-based threshold |
| `failure = 1` but no mode | 9 | Binary model: keep (failure of unknown cause). Mode model: exclude |
| `RNF = 1` but `failure = 0` | 18 | Contradicts the labeling. RNF is not modeled; zero out `rnf` in the clean data and document it |
| Multiple modes at once | 24 | The multi-label model handles it without changes |
| Counts do not match the text on UCI: TWF 46 (text: 120), RNF 19 (text: 5), L/M/H = 60/30/10 % (text: 50/30/20 %) | — | We work with the data; the difference is stated in the documentation |
| HDF, PWF, OSF can be derived exactly from the rules in the dataset documentation | 115 / 95 / 98 | We **do not use the rules as features or labels**. They serve only as a check (SHAP should "discover" them) and in the simulator |

### 4.2 Features (`backend/app/ml/features.py`)

```python
FEATURES_RAW = ["variant_code", "air_temp_k", "process_temp_k",
                "rotational_speed_rpm", "torque_nm", "tool_wear_min"]
FEATURES_DERIVED = ["delta_t_k",       # process_temp_k - air_temp_k
                    "power_w",         # torque_nm * rotational_speed_rpm * 2π / 60
                    "strain_min_nm"]   # tool_wear_min * torque_nm
# variant_code: L=0, M=1, H=2
def build_features(df: pd.DataFrame) -> pd.DataFrame: ...
def derive(reading) -> dict: ...  # + tool_life_remaining_min = TOOL_LIFE_LIMIT_MIN - tool_wear_min
```

The function is used by both training and the API. A unit test checks the values on 3 hand-calculated rows.

**Leakage:** the columns `twf…rnf` never enter the binary model as features.

### 4.3 Models

| Task | Target | Algorithms | Note |
|---|---|---|---|
| **Binary** (main, compared) | `failure` | **Random Forest** vs. **XGBoost**; logistic regression as the reference baseline; `DummyClassifier` to illustrate accuracy | `class_weight="balanced_subsample"` / `scale_pos_weight` |
| **Modes** (for prescription) | `twf, hdf, pwf, osf` (multi-label) | Random Forest (native multi-output) or whichever of the pair wins | Output: `p_m` for each mode |
| **Tool RUL** (could, AI-11) | `rul_min` = tool wear at the end of the tool's segment minus the current wear (minutes of tool use; segments = a drop of `tool_wear_min` in UDI order, the censored last segment is excluded) | Random Forest vs. XGBoost regressors against baselines (median, rule `max(0, 200 - wear)`, typical replacement wear); metric **MAE** (+ RMSE), split by tool segment (GroupShuffleSplit 80/20 + GroupKFold(5)) | `ml/src/train_rul.py` -> `model_rul.joblib` + the `rul` section of `metadata.json`; the numbers are in `metrics.json` key `rul`. Optional at runtime; shown as `derived.tool_life_remaining_pred_min`. The prescriptive engine keeps the rule (ADR 0003) |

Each algorithm is tried on two feature sets: `raw` and `raw + derived`. This shows the contribution of domain knowledge.

### 4.4 Evaluation methodology

1. Stratified 80/20 split (`random_state=42`). The test set is used for nothing except the final report.
2. On the training set, 5-fold stratified CV: model selection, hyperparameter tuning (a small grid, not hours of tuning) and **out-of-fold probabilities for choosing the threshold**.
3. Metrics: Precision, Recall, **F1** (positive class), **PR-AUC**, ROC-AUC, Accuracy (always together with the dummy baseline), balanced accuracy, confusion matrix; recall per mode; Brier score (calibration).
4. **Cost-based threshold:** minimize `FN · C_FN + FP · C_FP`, where `C_FN` ⚙️ = €1,500 (average unplanned failure) and `C_FP` ⚙️ = €100 (unnecessary inspection). For perfectly calibrated probabilities the optimum is `C_FP / (C_FP + C_FN) ≈ 0.06`; in practice we determine it empirically from the OOF probabilities. If needed, calibrate (`CalibratedClassifierCV`, isotonic).
5. SMOTE only as an optional comparison and strictly inside the CV folds (`imblearn.pipeline`), otherwise it causes leakage.

**Indicative results** (quick check: 5-fold stratified CV, threshold 0.5, no tuning; XGBoost replaced by `HistGradientBoosting`). They serve to set expectations; the final numbers come from `train.py`.

| Model | Features | Accuracy | Precision | Recall | F1 | PR-AUC |
|---|---|---|---|---|---|---|
| Dummy ("never failure") | — | 0.966 | — | 0 | 0 | — |
| Logistic regression (balanced) | raw | 0.819 | 0.135 | 0.802 | 0.231 | 0.431 |
| Random Forest | raw | 0.982 | 0.918 | 0.505 | 0.647 | 0.783 |
| Gradient boosting | raw | 0.985 | 0.882 | 0.658 | 0.749 | 0.819 |
| Random Forest | raw + derived | 0.992 | 0.975 | 0.794 | **0.874** | 0.891 |
| Gradient boosting | raw + derived | 0.991 | 0.944 | 0.776 | 0.851 | 0.888 |

What this implies for the documentation:

- Accuracy is misleading: a model that never predicts a failure has 96.6 %.
- **Derived features (ΔT, power, strain) raise the Random Forest F1 from 0.65 to 0.87.** This is the contribution of the domain expert.
- The errors are almost entirely TWF: RF missed 43 of 46 tool wear failures, but only 8/115 HDF, 3/95 PWF, 7/98 OSF and all 9 failures without a mode. TWF is random in the data (tool replacement/failure somewhere between 200 and 240 min), which is why the tool-life rule in §5.4 handles it.
- Threshold: at 0.3 the recall stays at 0.84 and precision at 0.88; at 0.1 the recall is 0.87, but precision drops to 0.57.

### 4.5 Artifacts and deployment

```text
ml/artifacts/current/
├── model_binary.joblib
├── model_modes.joblib
├── model_rul.joblib    # optional (AI-11): tool life regressor; without it the API returns null
└── metadata.json       # + section "rul" and files["model_rul.joblib"] added by train_rul.py
ml/reports/
├── metrics.json        # algorithm comparison, confusion matrices, PR curve points (for the frontend)
├── eda.json            # data for the 2 required visualizations (for the frontend)
└── figures/*.png       # images for the documentation
```

`metadata.json` (written by `ml/src/export.py`; every number is copied from `reports/metrics.json`, the metrics are test-set values at the chosen threshold):

```json
{
  "version": "2026-12-09T1400-rf",
  "trained_at": "2026-12-09T14:00:00Z",
  "sklearn_version": "x.y.z",
  "versions": {"xgboost": "x.y.z", "numpy": "x.y.z", "pandas": "x.y.z", "python": "x.y.z"},
  "binary": {"algorithm": "RandomForestClassifier", "calibration": "isotonic", "features": ["..."], "threshold": 0.19, "metrics": {"f1": 0.0, "pr_auc": 0.0, "precision": 0.0, "recall": 0.0, "brier": 0.0, "cv_pr_auc": 0.0}},
  "modes":  {"algorithm": "RandomForestClassifier", "labels": ["TWF", "HDF", "PWF", "OSF"], "features": ["..."], "metrics": {"recall_per_mode": {}, "pr_auc_per_mode": {}, "top_mode_accuracy": 0.0}},
  "dataset": {"name": "AI4I 2020", "rows": 10000, "positives": 339},
  "input_ranges": {"split": "train", "columns": {"air_temp_k": {"min": 295.3, "max": 304.5}, "process_temp_k": {"min": 305.7, "max": 313.8}, "rotational_speed_rpm": {"min": 1168, "max": 2886}, "torque_nm": {"min": 3.8, "max": 76.6}, "tool_wear_min": {"min": 0, "max": 253}}},
  "files": {"model_binary.joblib": 0, "model_modes.joblib": 0}
}
```

`input_ranges` holds the min and max of the five raw numeric inputs (K, rpm, Nm, min) over the training split, computed by `train.py` and copied unchanged into `metadata.json` (the values above are illustrative). The what-if screen (§7) bounds its sliders to `input_ranges`, served by `GET /models`. Older metadata without the key still loads (`input_ranges` is `None`).

- The artifacts in `current/` are **committed** (target < 20 MB; for RF limit `max_depth` / `n_estimators`) so that `docker compose up` works from a clean clone without training.
- At startup the API loads `MODEL_DIR`, compares `sklearn_version` with the installed version (logs a warning on mismatch), registers the model in `ml_models` and activates it (the binary and the modes row of the bundle; the previous version is deactivated). Without artifacts the API still starts and the prediction endpoints answer 503. For inference the forests run single-threaded (`n_jobs=1`): for one reading the thread pool of `n_jobs=-1` costs more than the prediction (≈240 ms → ≈45 ms), the probabilities do not change.
- Training: `docker compose --profile train run --rm trainer` (runs `python ml/src/train.py --artifacts-dir ml/artifacts/current`; without `--artifacts-dir` the script exports nothing). It uses the same image as the API, hence the same library versions. The exported models are fitted on the training split (the one the test metrics describe); `binary` is the calibrated variant iff `calibration` is `isotonic`. Export fails if the artifacts exceed 20 MB.
- For the hosted deployment the artifacts are baked into the api image (§8), so no volume is needed on Azure.

### 4.6 Explainability *(should)*

SHAP `TreeExplainer` over the binary model → `top_factors` (the 3 features with the largest positive contribution). Computed only when `p ≥ threshold`, in `prediction_service.run_models`, so both `POST /predict` (what-if) and reading ingest get it; ingest stores it in `predictions.top_factors` (returned by the predictions list, which the machine detail screen uses). Below the threshold it stays `null`. The explainer lives on `ModelBundle.explainer`, built once in `load_model_bundle`; if it cannot be built the field stays `null` and loading still succeeds. Fallback: global feature importance from the model.

Implementation: `backend/app/ml/explain.py` (`build_explainer(model, features)`, `top_factors(explainer, x, k=3)`).

- **Built once:** the explainer is created when the model is loaded (building it copies the trees, so it is not done per request). Explaining one row with a built explainer must stay far below a 500 ms budget (`backend/tests/ml/test_explain.py` asserts this on forests of the training size); `ml/src/explain_check.py` prints the measured per-row time on the machine it runs on, but it is not stored in `shap.json` because it varies by machine.
- **Calibrated model:** the exported binary model is a `CalibratedClassifierCV`, which `TreeExplainer` cannot take directly. Each inner fitted forest (`calibrated_classifiers_[i].estimator`) is explained and the class-1 SHAP values are averaged. `contribution` is therefore in the **uncalibrated forest probability** space: expected value plus the sum of all contributions equals the mean inner-forest probability, not the calibrated `failure_probability`. Isotonic calibration is monotonic, so the ranking of the factors is meaningful, but the numbers do not add up to the displayed probability (the UI should present them as relative influence, not as percentage points of `failure_probability`).
- **Other models:** a plain random forest is explained directly (probability units); XGBoost uses the explainer's default output (log-odds units).
- **Only positive contributions** are returned, sorted descending, so there can be fewer than 3 items. `value` is the feature value of the explained row (K, rpm, Nm, min, W as in the API).
- **Fallback:** if `TreeExplainer` does not support the model or SHAP raises (at build time or per call), the explainer switches to `method == "importance"`: contributions are the global `feature_importances_`, identical for every row (importance-weighted, not row specific); `value` is still the row's value. Models without importances give an empty list. Explaining never makes `/predict` fail.
- **Does SHAP surface the derived features?** `ml/src/explain_check.py` writes `ml/reports/shap.json` and `figures/09_shap_importance.png` (test split, labels only group the report): see `ml/README.md`.

---

## 5. Prescriptive maintenance *(owner: Martin)*

Code: `backend/app/services/prescriptive/` (`engine.py`, `config.py`, `rationale.py`). Tests: `backend/tests/prescriptive/`.

### 5.1 Factors

The assignment requires at least 2 factors; we use all 4:

| Factor | How it enters the decision |
|---|---|
| **Risk** | Expected loss `risk_m = p_m × C_fail(m)` for each mode, `p_m` comes from the mode model |
| **Cost** | Action cost: parts + labor + downtime + productivity loss; compared with the avoided loss |
| **Time** | Deadline by priority, downtime length in the action cost, remaining tool life |
| **Priority** | Machine criticality A/B/C: determines the downtime cost per hour and escalation to P1 |

### 5.2 Action catalog (seed) ⚙️

Five action types (the assignment requires at least 3):

| Code | Name | Type | Parts € | Labor h | Downtime h | Productivity loss h | Effectiveness (mode risk reduction) | Applicable if |
|---|---|---|---|---|---|---|---|---|
| `EMERGENCY_STOP` | Immediate stop and service intervention | immediate | 0 | 3 | 3 | 0 | all modes 0.99 | priority P1 only |
| `TOOL_REPLACE` | Tool (milling cutter) replacement | preventive | 120 | 0.5 | 0.5 | 0 | TWF 0.95, OSF 0.80 | `tool_wear_min ≥ 60` |
| `COOLING_SERVICE` | Cooling service (cleaning, fan, coolant) | preventive | 90 | 1.5 | 1.5 | 0 | HDF 0.90 | always |
| `DRIVE_INSPECTION` | Spindle drive and wiring diagnostics | preventive | 150 | 2 | 2 | 0 | PWF 0.85 | always |
| `SPEED_ADJUST` | Adjust spindle speed to the safe range | parameter | 0 | 0.1 | 0 | 0.2 | HDF 0.60, PWF 0.50 | always |
| `LOAD_REDUCE` | Reduce load (feed, depth of cut) | parameter | 0 | 0.1 | 0 | 0.5 | OSF 0.70, PWF 0.50 | `torque_nm ≥ 45` |
| `JOB_RESCHEDULE` | Move a demanding job to another machine | planning | 50 | 0 | 0 | 0.3 | OSF 0.60, PWF 0.40 | `tool_wear_min ≥ 100` |
| `MONITOR` | Increased monitoring and a check at the next downtime | monitoring | 10 | 0.2 | 0 | 0 | — (fallback action) | if nothing else qualifies |

### 5.3 Parameters ⚙️

| Parameter | Value |
|---|---|
| `LABOR_RATE_EUR_H` | 45 |
| Downtime cost per hour by criticality (in the DB on the machine) | A 250, B 150, C 80 |
| Unplanned failure `C_fail(m) = repair_eur + downtime_h × downtime_hour_cost` | TWF €250 + 1 h; HDF €600 + 4 h; PWF €1,500 + 8 h; OSF €900 + 3 h |
| `MIN_NET_BENEFIT_EUR` | 50 (a smaller benefit is not recommended) |
| `TOOL_LIFE_LIMIT_MIN` | 200 (lower bound of the TWF window) |
| `MAX_RECOMMENDATIONS` | 3 |
| `EXPIRE_AFTER_MISSES` | 36 (after how many predictions without a need a proposed recommendation is withdrawn; at the simulator's 5 s tick that is about 3 minutes, so a proposal survives short dips of the probability; with the Azure tick of 15 s it is about 9 minutes) |
| `CONFIRM_PREDICTIONS` | 3 (the failure signal must hold in this many consecutive predictions of a machine before it drives a recommendation; at the simulator's 5 s tick that is 15 s; applied at ingest only) |

### 5.4 Algorithm

```python
def recommend(pred, reading, machine, catalog, cfg) -> list[Recommendation]:
    p = pred.failure_probability
    h = machine.hourly_downtime_cost_eur
    life = cfg.TOOL_LIFE_LIMIT_MIN - reading.tool_wear_min

    # 1) Risk per mode (€)
    risk = {m: pred.mode_probabilities[m] * (REPAIR[m] + DOWNTIME_H[m] * h) for m in MODES}

    # 2) Priority (risk + criticality + time)
    if p >= 0.8 or (p >= 0.5 and machine.criticality == "A"): prio = "P1"   # within 1 h
    elif p >= 0.5 or life <= 10:                                 prio = "P2"   # within 8 h (end of shift)
    elif p >= pred.threshold or life <= 30:                      prio = "P3"   # within 72 h / next downtime
    else:                                                        prio = "P4"   # monitor only

    # 3) Evaluate actions (cost vs. avoided risk)
    candidates = []
    for a in catalog:
        if a.code == "MONITOR" or not applicable(a, reading, prio):  # EMERGENCY_STOP only for P1
            continue
        cost = a.parts + a.labor_h * cfg.LABOR_RATE + (a.downtime_h + a.productivity_loss_h) * h
        avoided = sum(a.effectiveness.get(m, 0) * risk[m] for m in MODES)
        if avoided - cost >= cfg.MIN_NET_BENEFIT_EUR:
            candidates.append((a, avoided - cost, cost))

    # 4) Domain tool-life rule (hybrid; ML barely sees TWF)
    if life <= 30 and not any(a.code == "TOOL_REPLACE" for a, *_ in candidates):
        candidates.append(tool_replace_by_rule(...))

    # 5) Fallback: there is risk but nothing pays off → monitor / inspection
    if not candidates and prio != "P4":
        candidates.append(monitor(...))

    # 6) Sort by net benefit, first = primary, deadline by priority, rationale
    return rank_and_explain(candidates, prio, ...)[: cfg.MAX_RECOMMENDATIONS]
```

At ingest the engine gets the **confirmed** failure signal: `failure_probability` and each mode probability are the minimum over the machine's last `CONFIRM_PREDICTIONS` predictions (the current one included; a machine with fewer predictions uses what it has), so one isolated spike does not create or escalate a recommendation. The stored prediction keeps the raw model output, `threshold` and `derived` stay the current ones, and the tool-life rule uses the current reading; `POST /predict` (what-if) has no history and uses the raw values.

The rationale (`rationale.py`) builds a sentence from a template: probability and threshold → most likely mode and the values that cause it (from `derived`) → expected loss → action, cost, downtime, net benefit → priority and deadline. For the tool-life rule: "The tool has run for 185 min, 15 min remain until the 200 min limit…".

**Persistence (in the service layer, not in the engine):** for each (machine, action) pair there is at most 1 open recommendation. If the action is recommended again, `miss_count = 0` and the record is updated: when the new priority is the same or higher (a higher one escalates), priority, deadline and all evidence (`prediction_id`, `risk_eur`, `action_cost_eur`, `net_benefit_eur`, `rationale`, `factors`) are replaced; when the new priority is strictly lower, the stored priority, deadline and evidence are all kept (so the text never contradicts the priority) and only `miss_count` is reset. If it is not recommended, `miss_count += 1`; after `EXPIRE_AFTER_MISSES` a `proposed` recommendation moves to `expired`. An accepted (`accepted`) one is never changed automatically. **Primary invariant:** after a round with a non-empty engine output, at most one `proposed` recommendation of the machine has `is_primary = true`: the highest-ranked engine recommendation (engine order) that is stored as `proposed` in this round (actions whose open row is `accepted` are skipped, so if every recommended action is already accepted, no proposed row is primary); all other proposed rows of the machine get `is_primary = false`. With an empty engine output (P4) the flags stay as they are and the rows only count misses.

**Interface (ARCH-06):** `engine.recommend(pred, reading, machine, catalog, now, cfg) -> EngineResult(priority, recommendations)` with the input and output types in `engine.py`; `recommendation_service.persist` stores the result as described above, then the machine status is recomputed (§2). The engine implements all six steps (DOM-04); the tool-life rule recommends the catalog action `tool_life_action` (`TOOL_REPLACE`) when ≤ 30 min of tool life remain and it did not qualify by net benefit, even with a net benefit below `MIN_NET_BENEFIT_EUR` (ADR 0003).

### 5.5 Worked example (for the documentation)

A machine with criticality B (€150/h), the reading from §3: `p = 0.72`, `p_HDF = 0.68`, `p_OSF = 0.05`, `p_PWF = 0.03`, `p_TWF = 0.02`.

- `C_fail`: HDF 600 + 4·150 = €1,200; OSF €1,350; PWF €2,700; TWF €400
- Risk: HDF €816, PWF €81, OSF €67.5, TWF €8 → total **€972.5**
- Priority: `p ≥ 0.5`, criticality B → **P2** (within 8 h)
- `SPEED_ADJUST`: cost 0.1·45 + 0.2·150 = €34.5; avoided 0.6·816 + 0.5·81 = €530.1 → **benefit €495.6** (primary)
- `COOLING_SERVICE`: cost 90 + 1.5·45 + 1.5·150 = €382.5; avoided 0.9·816 = €734.4 → benefit €351.9 (alternative)
- `LOAD_REDUCE`: benefit €8.25 < €50 → not recommended; `EMERGENCY_STOP` is not allowed (not P1)

### 5.6 Validation scenarios (they become the pytest fixtures)

The engine input is **given** probabilities, not model output, so the tests are deterministic. The values were verified with a calculation prototype.

| # | Situation | Input | Expected priority | Expected primary → alternatives |
|---|---|---|---|---|
| S1 | Normal operation | B; p 0.02; modes ≤ 0.005; wear 50 | P4 | no recommendation |
| S2 | Overheating | B; p 0.72; HDF 0.68; wear 140; torque 52.3 | P2 | `SPEED_ADJUST` → `COOLING_SERVICE` |
| S3 | Overload | A; p 0.90; OSF 0.88, PWF 0.04; wear 175; torque 65 | P1 | `LOAD_REDUCE` (€957) → `TOOL_REPLACE` (€908) → `JOB_RESCHEDULE` (€802) |
| S4 | Low power | C; p 0.85; PWF 0.84; wear 30; torque 10 | P1 | `EMERGENCY_STOP` (€1,414) → `DRIVE_INSPECTION` (€1,128) → `SPEED_ADJUST` (€884) |
| S5 | Worn tool | B; p 0.06; TWF 0.04; wear 185; torque 35 | P3 | `TOOL_REPLACE` (by the tool-life rule) |
| S6 | Failure of unknown cause | B; p 0.60; all modes ≤ 0.02; wear 90 | P2 | `MONITOR` (rationale: unknown mode → inspection) |

Before the final version the domain expert checks whether the results make sense from a practical point of view. If not, they adjust the parameters and scenarios together.

---

## 6. Fleet simulator *(generator: Roman, runner: Samuel)*

Module `backend/app/sim/`: `generator.py` (pure logic, testable), `runner.py` (loop, `httpx` HTTP client).

**Cycle (every `SIM_TICK_SECONDS`):**

1. Every `SIM_REFRESH_CYCLES` cycles (default: every cycle) `GET /machines` → `sim_scenario`, `quality_variant`, `tool_change_seq`, `status` for each machine. An `offline` machine (simulated failure) sends nothing. A scenario fades in gradually; switching back to `normal` (a completed work order does that) recovers the machine at once.
2. If `tool_change_seq` has increased → tool wear of that machine = 0.
3. For each machine generate a reading and `POST /machines/{id}/readings`.

**Generator (normal mode)**, parameters correspond to AI4I (Roman verifies them on the data):

- air: AR(1) around 300 K, `air = 300 + 0.995·(air − 300) + N(0; 0.2)` → standard deviation ≈ 2 K
- process: `air + 10 + offset`, the offset is AR(1) with a standard deviation ≈ 1 K (in the data ΔT: mean 10.0, std 1.0)
  The offset is `-0.35·(air − 300) + AR(1) (phi 0.95)`, so that ΔT keeps std 1 K and the process std matches the data (1.5 K); see `ml/reports/sim_check.json`.
- torque: `N(40; 10)`, clipped to ≥ 3 Nm
- speed: `1540 − 16·(torque − 40) + N(0; 80)` (in the data the speed–torque correlation is −0.875)
- wear: `+ {L: 2, M: 3, H: 5} × SIM_WEAR_SCALE` per cycle
- start: random wear 0–150 min so the machines are not synchronized

**Scenarios** (switched via `PATCH /machines/{id}` or from the UI):

| Scenario | Modification | Expected mode |
|---|---|---|
| `overheat` | air rises towards 303–304 K, ΔT ≈ 8.0–8.5 K, speed ≈ 1,250–1,350 | HDF |
| `overload` | torque `N(60; 5)` | OSF (strain grows), possibly PWF |
| `power` | torque ≈ 70 Nm and speed ≈ 1,450 (power > 9,000 W), or torque ≈ 10 Nm (power < 3,500 W) | PWF |
| `wear` | `SIM_WEAR_SCALE × 10` | TWF (tool-life rule), later OSF |

**Scenario dynamics** (`generator.py`): each of `overheat`, `overload`, `power` has an intensity that closes 30 % of the remaining gap per cycle (so charts show a trend) and relaxes the same way after switching back. `overheat` targets air +3.5 K, ΔT 8.0 K with the ΔT fluctuation shrunk to 25 %, speed `N(1300; 50)` independent of torque; `overload` targets torque `N(60; 5)`; `power` picks a branch at its start (torque `N(70; 3)` at speed `N(1450; 40)`, or torque `N(10; 2)` at speed `N(1500; 40)`). `wear` multiplies the wear step by 10 immediately.

**Simulated failures** *(could, `SIM_FAILURES=true`):* the AI4I rules are applied to the generated reading (HDF: ΔT < 8.6 K and speed < 1,380; PWF: power < 3,500 W or > 9,000 W; OSF: strain > 11,000/12,000/13,000 for L/M/H; TWF: wear reaches a random limit of 200–240) → `POST /machines/{id}/events` → machine `offline` + corrective P1 work order (`EMERGENCY_STOP`). In normal operation the rules hit about 3 % of the readings, so a failure needs an active scenario whose rule held for `SIM_FAILURE_AFTER_CYCLES` consecutive cycles (an ignored alert ends in a breakdown). An offline machine sends no readings; completing its last open corrective work order brings it back.

---

## 7. Frontend *(owner: Jakub)*

Stack: Vite + React + TypeScript (strict), React Router, TanStack Query (polling `refetchInterval: 5000` on the dashboard and in the detail), Recharts (charts), Tailwind CSS + shadcn/ui, `@react-three/fiber` + `@react-three/drei` (3D twin), `openapi-typescript` (types from the API).

| Path | Screen | Content |
|---|---|---|
| `/` | Fleet overview | KPI tiles (machines by status, open P1/P2, risk €, avoided loss €); machine cards: status color, probability, primary recommendation |
| `/machines/:id` | Machine detail | Tabs: **Telemetry** (4 charts + probability over time with a threshold line), **Recommendations** (accept/reject), **Digital twin**, **Work order history**; simulator scenario switch |
| `/recommendations` | Recommendations | Table with priority and status filters; detail with the rationale and a factor breakdown (risk, cost, benefit, deadline) |
| `/work-orders` | Work orders | Table or kanban by status; technician assignment, completion |
| `/what-if` | What-if simulator | Sliders for the 6 inputs + machine selection → `POST /predict` (debounce 300 ms) → probability gauge, modes, recommendations, 2D/3D twin; marked limits (ΔT 8.6 K, speed 1,380, power 3,500 / 9,000 W) |
| `/models` | Models & data | 2 required visualizations (from `/analytics/dataset`), algorithm comparison table, confusion matrix, PR curve, active model and threshold |
| `/actions` | Action catalog | Read-only |
| `/login` | Sign in | Username and password. A protected link is restored after sign-in when opened without a session or when the session expires. After explicit sign-out, the next sign-in opens Fleet overview. Sample mode skips sign-in. |
| `/accounts` | Accounts | *(admin)* List, create and disable accounts; other roles see an access-denied screen |

The session boundary (`/auth/session` and `X-CSRF-Token` on changes) covers the operational screens, including the assistant. Sample mode (`npm run dev`) skips sign-in and the admin-only screens.

**Machine management** *(live mode)*: administrators can add machines from Fleet overview and edit or archive them from Machine detail. The UI explains the `machine_code_taken`, `machine_has_open_work_orders` and `machine_archived` conflicts. The *Archived machines* list on Fleet overview links both human roles to read-only history.

**3D digital twin** (timebox 2 days, fallback 2D SVG): a procedural model made of primitives (bed, table, column, spindle head, tool). No external 3D models.

- tool color: green → red according to `tool_wear_min / 200`
- spindle emissive glow: according to ΔT and process temperature
- tool rotation speed: proportional to the rotational speed (scaled)
- for P1/P2 a pulsing red ring + labels via `<Html>` from drei

**AI assistant panel** (§8.2): an *Assistant* button in the side menu opens a side panel on every page. The conversation lives only in component state (the last 10 messages are sent; the input is limited to 1000 characters, answers sent back as history may be longer); on `/machines/:id` the panel sends that `machine_id` and shows a "Context" hint. It offers example questions (English and Slovak), a typing indicator, an inline error with *Retry* (503, 429, 502, 404 and an unreachable server have their own messages), focus returns to the *Assistant* button when the panel closes, and Escape closes the panel only while focus is inside it, *Clear conversation*, and a "Based on: …" line from `sources`. Answers are rendered as plain text with simple `- ` bullets, no HTML; when `truncated` is true a muted "The answer was cut short." line follows the answer.

States of every screen: loading, error (with a *Retry* button), empty data.

---

## 8. Docker and configuration *(owner: Samuel)*

- `backend/Dockerfile`, multi-stage: `base` (python:3.12-slim + `requirements.txt` + `requirements-dev.txt` with pytest, ruff) → `api` (code, model artifacts, `entrypoint.sh`: `alembic upgrade head` → seed if the DB is empty → `exec "$@"`, skipped with `RUN_MIGRATIONS=false`) → `trainer` (+ `requirements-ml.txt`: pyarrow, matplotlib). `httpx` (simulator runner) and `xgboost` (loading an XGB model) belong in `requirements.txt` because the api image needs them; `xgboost` is installed as `xgboost-cpu` (same `xgboost` module, no CUDA libraries). `shap` is added to `requirements.txt` with `top_factors` (§4.6).
- **Model artifacts are baked into the api image** (`COPY ml/artifacts/current /models/current`), so the image runs unchanged both locally and on Azure. As a consequence the backend image build context is the **repo root** (`context: .`, `dockerfile: backend/Dockerfile`). `docker-compose.dev.yml` may keep a bind mount of `ml/artifacts/current` over `/models/current` so a freshly trained model is picked up without a rebuild.
- `frontend/Dockerfile`: `node:lts-alpine` build → `nginx:alpine`. The nginx config is an envsubst template (`templates/default.conf.template` of the official nginx image): SPA fallback + proxy `/api/` → `${API_UPSTREAM}/api/`. The proxy target comes from `API_UPSTREAM` (default `http://api:8000`).
- `docker-compose.yml` (demo) + `docker-compose.dev.yml` (API hot reload; the frontend runs natively via `npm run dev`).

| Variable | Default | Description |
|---|---|---|
| `POSTGRES_DB` / `POSTGRES_USER` / `POSTGRES_PASSWORD` | `cnc` / `cnc` / *(from .env)* | DB |
| `DATABASE_URL` | *(composed from `POSTGRES_*`)* | Optional direct override of the DB connection string; takes precedence over `POSTGRES_*`. Required on Azure, with `?sslmode=require` |
| `DB_PORT` / `API_PORT` / `WEB_PORT` | 5433 / 8000 / 8080 | Ports on the host |
| `API_UPSTREAM` | `http://api:8000` | web only: nginx proxy target for `/api/`. On Azure the internal FQDN of the `api` app |
| `MODEL_DIR` | `/models/current` | Path to the artifacts in the container |
| `REPORTS_DIR` | `/reports` | `metrics.json` and `eda.json` of the training (`GET /models`, `GET /analytics/dataset`), copied into the image |
| `CORS_ORIGINS` | `http://localhost:5173` | Vite dev server (not needed in production, `/api` is proxied from the same origin) |
| `AUTH_ENABLED` | `true` (Compose: `false`) | Sign-in (§3) |
| `SIMULATOR_TOKEN` | *(empty)* | api + simulator: the shared secret of the simulator, at least 32 characters. Required with `AUTH_ENABLED=true`, otherwise no readings arrive |
| `SESSION_COOKIE_SECURE` | `true` (Compose: `false`) | Send the session cookie only over HTTPS |
| `TRUSTED_ORIGINS` | `http://localhost:8080,http://localhost:5173` | The web addresses that may send changes. On Azure the address of the `web` app |
| `API_URL` | `http://api:8000/api/v1` | simulator only: base URL of the API (on Azure the internal FQDN of the `api` app) |
| `SIM_ENABLED` | `true` | Enable the simulator |
| `SIM_TICK_SECONDS` | `5` | Reading period (on Azure `15`) |
| `SIM_WEAR_SCALE` | `0.2` | Wear speed (1 = as in the dataset) |
| `SIM_FAILURES` | `false` | Simulated failures (could) |
| `SIM_FAILURE_AFTER_CYCLES` | `24` | A simulated failure needs a non-normal scenario whose AI4I rule held for this many consecutive cycles (2 min at 5 s) |
| `SIM_REFRESH_CYCLES` | `1` | `GET /machines` every N cycles: a scenario change applies within N ticks (on Azure with `SIM_TICK_SECONDS=15` keep 1). Back to `normal` (a completed work order) recovers the machine at once |
| `GROQ_API_KEY` | *(empty)* | AI assistant (§8.2). Empty = not configured, `POST /assistant/chat` answers 503. A secret: only in `.env` / Container Apps secrets |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Groq model id |
| `GROQ_BASE_URL` | `https://api.groq.com/openai/v1` | OpenAI-compatible API root (API only, not in compose) |
| `ASSISTANT_TIMEOUT_S` | `20` | Timeout of the Groq call in seconds |
| `ASSISTANT_REASONING_EFFORT` | `low` | `reasoning_effort` sent to the reasoning model; unset = `low`, set but empty (`ASSISTANT_REASONING_EFFORT=`) = not sent |
| `LOG_LEVEL` | `info` | |
| `RUN_MIGRATIONS` | `true` | api image only: run `alembic upgrade head` + seed in `entrypoint.sh` before the command. The simulator sets `false` |

Python libraries are pinned to exact versions (`==`) in `backend/requirements*.txt`, especially `scikit-learn`, `xgboost` and `numpy`, because loading the model depends on them.

### 8.1 Azure deployment *(owner: Samuel)*

Local development stays on Docker Compose; the hosted deployment runs on Azure. Rationale and rejected alternatives are in [ADR 0004](adr/0004-azure-deployment.md).

**Services:**

| Azure service | Purpose |
|---|---|
| Azure Container Apps (one Consumption environment) | Runs the application containers |
| Azure Database for PostgreSQL – Flexible Server | Managed database: PostgreSQL 16, Burstable B1ms, 32 GB. TLS is required, so `DATABASE_URL` carries `?sslmode=require`; the firewall allows Azure services. The server is stopped when not in use |
| Azure Container Registry (Basic) | Stores the images |

**Which container runs where:**

| Container App | Image | Ingress | Notes |
|---|---|---|---|
| `web` | `frontend/Dockerfile` (nginx + built SPA) | external, HTTPS, port 80 | `API_UPSTREAM` = `https://` + FQDN of the `api` app |
| `api` | `backend/Dockerfile`, target `api` | external, port 8000 (Swagger for the demo) | Min replicas 1 during the demo period. The entrypoint still runs `alembic upgrade head` + seed |
| `simulator` | same backend image, command `python app/sim/runner.py` | none | Exactly 1 replica; `API_URL` points to the `api` app. On Azure use `SIM_TICK_SECONDS=15` and stop it (scale to 0 or `SIM_ENABLED=false`) when not demoing |

`trainer` is **not deployed**. Training stays local (`docker compose --profile train run --rm trainer`) and the artifacts are committed in `ml/artifacts/current/`.

**Model:** the artifacts are baked into the api image (§8), so no volume is needed. Fallback if the artifacts grow too big: an Azure Files volume mounted at `/models/current`.

**Secrets:** the DB password / `DATABASE_URL` and `GROQ_API_KEY` (AI assistant, §8.2) live only as Container Apps secrets (the latter exposed to the `api` app as the env var `GROQ_API_KEY` via `secretref:`), never in the repository. Without it the app works, only the assistant answers 503.

**CD:** the GitHub Actions workflow `.github/workflows/deploy.yml` (after a push to `main` that passed CI, or manual `workflow_dispatch`) runs `deploy.sh release`: build → push to ACR → `az containerapp update` → health check; a manual run also runs the demo scenario. It never starts a stopped deployment. Authentication uses an OIDC federated credential, so there is no long-lived secret in GitHub.

**Provisioning:** the idempotent az CLI script `infra/azure/deploy.sh` + `infra/azure/README.md` (resource group `rg-cnc-servis`, apps in Germany West Central, database in Denmark East: the regions the student subscription allows that offer them).

**Cost and cleanup:** the subscription is Azure for Students credit. Rough monthly cost: PostgreSQL B1ms ≈ $13–15, ACR Basic ≈ $5, Container Apps mostly within the monthly free grant. Stop the PostgreSQL server and the simulator when not demoing, and delete the resource group after grading.

**Consequences:** CORS is unnecessary in production because `web` proxies `/api` (same origin); DB retention (§2) matters more because of the simulator volume on a small server; the clean-clone test (§9) also includes an Azure deploy; the demo can run from the public URL, with local Docker Compose as a backup.

### 8.2 AI assistant *(read-only)*

`POST /api/v1/assistant/chat` answers questions about the live system ("which machine is most at risk?", "why P1 on CNC-03?"). Decision and alternatives: [ADR 0005](adr/0005-llm-assistant-groq.md).

- **Data flow:** for every question the API builds a compact JSON snapshot from the existing services (`fleet_kpis`, `list_summaries`, open recommendations, work orders, the model report, and `detail` of `machine_id` when given), puts it into the system prompt (`app/services/assistant/`) and makes **one** call to Groq's OpenAI-compatible `chat/completions`. No tool calling, no RAG, no DB writes, no stored conversations: the client sends the history in `messages`.
- **Snapshot:** `build_context` is a pure function (`now` is a parameter). All numbers are copied from the services; the code does the only conversions, so the LLM never converts: temperatures are given in °C only (`air_c`, `process_c`; `delta_t_k` stays in K), probabilities in percent only (`p_fail_pct`, `threshold_pct`); no Kelvin temperatures and no raw probability fractions are sent. Recommendations are ordered P1 first (at most 30), work orders: open ones (at most 20) plus the 5 latest closed. Of the model report only the headline metrics are kept, with the dummy baseline accuracy next to the accuracy; when the reports are missing the model block is left out.
- **Language:** decided by the system prompt only, there is no language detection in code and no `language` field in the response. The prompt says: reply in Slovak if the user's last message is in Slovak, otherwise in English, never in any other language, and keep the names of the app's pages in English as they appear in the UI ("Fleet overview", "Recommendations", "Work orders", "What-if simulator", "Models & data"). After the call the answer is normalized: Unicode hyphens (U+2010 to U+2013) between letters or digits become `-`, so machine codes such as `CNC-02` stay searchable.
- **Model and reasoning:** the default model `openai/gpt-oss-120b` is a reasoning model, so the request carries `reasoning_effort` from `ASSISTANT_REASONING_EFFORT` (default `low`; set but empty = not sent, Compose uses `${ASSISTANT_REASONING_EFFORT-low}` so an empty value is passed through). An empty `content` in the Groq response is treated as an upstream error (502).
- **Snapshot encoding:** kept small because the free Groq tier allows 8,000 tokens per minute and the system prompt is sent with every question. Repeated records are tables of `columns` + `rows` (one array of values per record, the keys given once; the rules say so in one line); a column that is empty in every row is left out, whole floats are written as integers, times are UTC to the minute (`2026-12-07 17:33`). Top-level keys: `snapshot_at`, `units` (a one-line legend: `*_c` °C, `delta_t_k` K, `*_eur` €, `*_pct` %, `*_h` hours, model metrics 0–1, UTC), `fleet` (`open_recos_by_priority`, `expected_loss_eur`, `avoided_loss_eur`; the counts by status are left out because the machine rows carry the status), `machines`, `recommendations` (`total` + table), `work_orders` (`open_total` + table), `model`, and `focus_machine` (one plain object with `customer`, `model`, `downtime_cost_eur_per_h`, `installed`) when `machine_id` is given.
  - `machines`: columns `code, criticality, variant, status, air_c, process_c, delta_t_k, rpm, torque_nm, wear_min, p_fail_pct, primary_reco_id`, rows grouped by customer (`rows_by_customer`: customer name → rows), so each customer name appears once. `primary_reco_id` points to the open primary recommendation instead of repeating its action, priority and deadline; it is given only when that recommendation is in the table, and a machine's primary recommendation is always kept, even past the cap of 30. Not included: the machine name and `id`, the simulator scenario (a demo control the assistant must not know about), the reading time, and `is_failure_predicted` (the rules say a failure is predicted when `p_fail_pct >= threshold_pct`).
  - `recommendations`: columns `id, machine, action, priority, mode, p_fail_pct, downtime_h, accepted, risk_eur, action_cost_eur, net_benefit_eur, due_in_h, rationale, note` (`accepted` is a flag because only open recommendations are sent: `true` = accepted, `false` = proposed; `due_in_h` = hours from the snapshot to the deadline, negative = overdue). `mode`, `p_fail_pct` and `downtime_h` come from the recommendation's `factors`: rationales do not always state them (the alternative and tool-life rationales of §5.4 give neither the mode nor the probability, and no rationale gives the downtime). Whether a recommendation is primary follows from `primary_reco_id`.
  - `work_orders`: columns `id, machine, action, priority, status, technician, planned, completed, cost_eur, notes`; the `kind` follows from the action and is left out.
  - `model`: `winner`, `threshold_pct`, `test` (`f1`, `pr_auc`, `recall`, `precision`, `accuracy`, `dummy_baseline_accuracy`), `recall_per_mode`.
  - **Glossary in the rules:** TWF tool wear failure, HDF heat dissipation failure, PWF power failure, OSF overstrain failure, RNF random failure; P1–P4 priority (P1 most urgent); criticality A/B/C (A most critical); variant L/M/H (product quality low/medium/high). The model is told to use these meanings and not to expand other abbreviations (it once expanded HDF as "high-damage failure").
  - **Measured size** (`len()` in characters, 2026-12-07): the system prompt of the running demo (6 machines, 1 open recommendation, no work orders, model block) went from 5,614 characters (rules 1,536 + snapshot 4,053) with one JSON object per record to 3,519 (rules 1,841 + snapshot 1,653). A busier fixture in `tests/assistant/test_assistant_context.py` (6 machines each with a reading, a prediction and a primary recommendation; 6 recommendations, four with rationales from the engine's template (174–192 characters) plus an alternative and a tool-life rationale in the §5.4 format; 3 open work orders; the model block) is 3,364 characters of snapshot and 5,230 of system prompt; the tests fail above 3,700 and 5,600.
- **Reading and the DB connection:** all open work orders (new, planned, in_progress) and open recommendations (proposed, accepted) are read by status (up to 1,000 each) and counted before `build_context` caps them (priority order for recommendations, newest first for work orders; the 5 newest closed work orders are read separately). The session is closed right after the snapshot is built, so no DB connection is held while waiting for Groq.
- **Plain text:** rule 10 of the prompt asks for plain text, `- ` bullets, no bold, headings or tables, because the panel does not render Markdown (it adds about 100 characters to the rules; the size limits of the tests still hold).
- **Sign-in:** the assistant endpoint requires a signed-in user (§3), like every business endpoint.
- **Read-only:** the assistant cannot accept or reject recommendations or change machines or work orders; it points to the Recommendations and Work orders pages. The snapshot is declared as data, not instructions (notes are written by users).
- **Limits:** 10 messages, a user message of at most 1000 characters and an assistant message (history) of at most 4000, so every answer the API can return (`max_tokens` 500) fits back in; `temperature` 0.2, `max_tokens` 500 (reasoning counts too: when Groq reports `finish_reason` `length` the response has `truncated: true`), timeout `ASSISTANT_TIMEOUT_S`. The Groq free tier allows 8,000 tokens per minute; when it is exceeded the API answers 429 and the panel shows "Too many questions right now. Try again in a minute."
- **Errors:** 404 unknown `machine_id`; 422 invalid body (the last message must be from the user); 429 Groq rate limit; 502 Groq error, timeout or malformed answer; 503 `GROQ_API_KEY` not set (checked before any DB work). The key is never logged or returned.
- **Privacy:** the snapshot (synthetic fleet data) is sent to Groq, a third party. The key lives only on the backend.

---

## 9. Testing

| Level | What | Where | Who |
|---|---|---|---|
| Unit | `features.py` (hand-calculated rows), prescriptive engine (S1–S6), simulator generator (ranges, scenarios move the values in the right direction) | `backend/tests/` | Roman, Martin |
| API | Ingest → prediction → recommendation → accept → work order → complete → `tool_change_seq` (fake models) | `backend/tests/db/` (TestClient + Postgres in CI, own `<name>_test` DB) | Samuel |
| ML | The artifact loads, the prediction has the correct shape, `metadata.json` is valid | `backend/tests/ml/` | Roman |
| Frontend | `tsc --noEmit`, ESLint, build; optionally Vitest for utilities | CI | Jakub |
| E2E | `scripts/smoke_test.py`: the demo through the REST API with the real model and the simulator (model loaded, readings, a failure reading, a scenario → recommendation → accept → complete → `ok`). CI job `e2e` runs it after a clean checkout + `docker compose up --build` | CI, any deployment (`--api`) | Samuel |
| E2E (manual) | Demo scenario from PLAN §8 in the UI on a clean clone, locally and on Azure | Thu 17 Dec | everyone |
