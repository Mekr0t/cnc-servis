# ADR 0001 — Stack and architecture

- **Status:** accepted
- **Date:** 2026-12-01
- **Decider:** Samuel Šarkan (architect), agreed by the team

## Context

Assignment 2 requires an API, a frontend and storing results in a database. The IS from assignment 1 (a CRM for a beauty salon) does not fit CNC machine maintenance, so we are building a new IS. We have ~3 weeks and 4 people. The ML part is in Python.

## Decision

- **Backend:** Python 3.12 + FastAPI + SQLAlchemy 2.0 + Alembic + Pydantic v2. One language for both the API and ML, so the model is loaded directly in the API process and no extra service is needed.
- **DB:** PostgreSQL 16 (`jsonb` for metrics and recommendation factors).
- **Frontend:** React + Vite + TypeScript, TanStack Query, Recharts, Tailwind + shadcn/ui, react-three-fiber for 3D.
- **Deployment:** Docker Compose locally: `db`, `api`, `simulator`, `web` + `trainer` on demand. The hosted deployment runs the same images on Azure Container Apps (ADR 0004).
- **One backend image** for the API, the simulator and training (different commands or build targets).
- **FE↔BE contract:** OpenAPI from FastAPI → generated TS types.

## Alternatives considered

- *ASP.NET Core + a separate Python ML service*: two languages, two backend containers and a network call for every prediction. More work with no benefit for this assignment.
- *A separate ML microservice in FastAPI*: cleaner separation, but needless overhead for a single model. If more models are added later, `app/ml` can be split out.
- *Simulator as a background task in the API*: simpler, but we would lose the demonstration of integrating an external system through the API.

## Consequences

- The `scikit-learn`/`xgboost`/`numpy` versions must be identical for training and inference. This is handled by a shared image and exact pinning.
- The whole team works in Python or TypeScript, so members can review each other's code.
