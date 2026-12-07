# CNC Servis — predictive and prescriptive maintenance

An information system for a service company that maintains a fleet of CNC milling machines. From machine telemetry it **predicts** the probability and type of a failure (ML) and **recommends** a specific maintenance action with a priority, deadline, cost and rationale. The dispatcher turns a recommendation into a work order, and once it is completed the machine state is restored.

It also includes a fleet simulator (6 virtual machines with demo scenarios), a what-if simulator and a 3D digital twin of the machine.

> University project, assignment 2: Predictive and prescriptive maintenance. FEI TUKE, 2026.

## Quick start

```bash
cp .env.example .env
docker compose up --build
```

- Application: <http://localhost:8080>
- API documentation (Swagger): <http://localhost:8000/docs>

Only Docker (with Compose v2) is needed. The first build takes a few minutes. To check that the whole demo works, run the end-to-end smoke test once the stack is up (≈ 1 min; it accepts and completes one recommendation, so it changes the demo data):

```bash
docker compose cp scripts/smoke_test.py api:/tmp/smoke_test.py
docker compose exec api python /tmp/smoke_test.py
```

Development mode and other commands are in [`CLAUDE.md`](CLAUDE.md#commands).

## Deployment

The hosted demo on Azure:

- Application: <https://web.proudplant-ebd56e90.germanywestcentral.azurecontainerapps.io>
- API documentation (Swagger): <https://api.proudplant-ebd56e90.germanywestcentral.azurecontainerapps.io/docs>

It is stopped between demos to save credit, so the links may not respond. How to start it: [`infra/azure/README.md`](infra/azure/README.md).

Locally the system runs with Docker Compose (see above). The hosted deployment runs the same images on Azure Container Apps with Azure Database for PostgreSQL, as described in [ADR 0004](docs/adr/0004-azure-deployment.md) and [`docs/SPEC.md`](docs/SPEC.md) §8.1.

## How it works

```text
telemetry → ML model (Random Forest / XGBoost) → failure probability and type
          → prescriptive engine (risk × cost × time × priority) → recommendation
          → dispatcher → work order → technician → machine healthy again
```

## Documentation

| Document | Contents |
|---|---|
| [`docs/PLAN.md`](docs/PLAN.md) | Goals, mapping to the assignment, schedule, roles, demo scenario |
| [`docs/SPEC.md`](docs/SPEC.md) | Architecture, data model, API, ML, prescriptive logic, UI |
| [`docs/BACKLOG.md`](docs/BACKLOG.md) | All tasks by role and sprint |
| [`docs/adr/`](docs/adr/) | Architecture decisions |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | How we work (branches, PRs, review, board) |
| [`data/README.md`](data/README.md) | Dataset, license, known issues |

## Team

| Role | Member |
|---|---|
| AI expert | Roman Šafranko |
| Domain expert | Martin Saxa |
| Software architect | Samuel Šarkan |
| Software engineer | Jakub Spišák |

## Dataset

AI4I 2020 Predictive Maintenance Dataset, UCI Machine Learning Repository, [doi:10.24432/C5HS5C](https://doi.org/10.24432/C5HS5C), license CC BY 4.0.
S. Matzka, "Explainable Artificial Intelligence for Predictive Maintenance Applications", AI4I 2020.
