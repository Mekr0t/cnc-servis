# How to contribute — CNC Servis

The rules are deliberately short. Goal: `main` always works, everyone knows who does what, and nobody waits for anyone else.

## Team

| Role | Member | GitHub | Owns | Reviews |
|---|---|---|---|---|
| AI expert | Roman Šafranko | `Mekr0t` | `ml/`, `data/`, `backend/app/ml/`, `backend/app/sim/generator.py` | ML, data |
| Domain expert | Martin Saxa | `martinsaxa` | `backend/app/services/prescriptive/`, `docs/report/` | domain, documentation |
| Software architect | Samuel Šarkan | `Shars4` | `backend/` (except the above), `docker-compose*.yml`, `infra/`, `.github/` | backend, infra |
| Software engineer | Jakub Spišák | `jakub-spisak` | `frontend/` | frontend |

Who reviews which files is defined in `.github/CODEOWNERS`.

## Local setup

You need: Git, Docker Desktop (on Windows with WSL 2), Node.js LTS (only if you work on the frontend), VS Code or another IDE.

```bash
git clone <repo> && cd cnc-servis
cp .env.example .env
docker compose up --build        # http://localhost:8080, API docs http://localhost:8000/docs
```

Windows:

- `git config --global core.autocrlf input`. The repo has `.gitattributes`, but better safe than sorry.
- If it is slow, clone the repo into WSL (`\\wsl$\...`), not onto `C:\`.

More commands are in [`CLAUDE.md`](CLAUDE.md#commands).

## How a change happens

```text
Issue (board: Todo) → branch → commits → PR (In review) → review + CI → squash merge (Done)
```

1. **Issue.** Everything needs an issue with a role, priority and acceptance criteria. If you are doing something that has no issue, create one first (use the *Task* template). Move it on the board to *In progress* and assign it to yourself.
2. **Branch** from the current `main`:
   `<type>/<issue-number>-<short-description>`, e.g. `feat/23-machine-detail`, `ml/12-train-rf-xgb`, `fix/41-crlf-entrypoint`, `docs/30-report-ch4`.
   Types: `feat`, `fix`, `ml`, `docs`, `infra`, `test`, `refactor`.
3. **Commits** follow [Conventional Commits](https://www.conventionalcommits.org/), in English, in the imperative mood:
   `feat(api): add recommendation accept endpoint`, `ml: add cost-based threshold selection`, `fix(web): handle empty readings`.
   Small commits are fine; they get squashed on merge anyway.
4. **Pull request** as early as possible, Draft is fine. Fill in the template and link the issue (`Closes #23`). For UI changes add a screenshot.
   Size: ideally up to ~400 changed lines. If the PR is larger, split it.
5. **Review:** at least 1 approval from the CODEOWNER of the area. The reviewer responds within 24 h (within 48 h over a weekend). Changes to the API contract need approval from both the architect and the frontend engineer.
6. **Merge:** *Squash and merge* once CI passes. Then delete the branch. Whoever opened the PR also merges it.

`main` is protected: no direct pushes and no force pushes.

**CI** (`.github/workflows/ci.yml`) runs on every PR, and all its jobs are required checks for merging into `main`:

| Job | What it checks |
|---|---|
| `backend` | `ruff check`, `ruff format --check`, `alembic upgrade head` and `pytest` in `backend/` against a PostgreSQL 16 service |
| `ml` | `ruff check`, `ruff format --check` and `pytest` in `ml/` with the trainer image's libraries (`backend/requirements*.txt`) |
| `frontend` | `npm ci`, `typecheck`, `lint` and `build` in `frontend/` (skipped until `frontend/package-lock.json` exists) |
| `docker` | `docker compose build`, only on a push to `main` |

Run the same checks locally before pushing: `docker compose exec api ruff check . && docker compose exec api pytest` for the backend, and the commands in `ml/README.md` for `ml/`.

## Definition of Ready / Done

**Ready** (can be started): the issue has a clear goal, acceptance criteria and resolved dependencies.

**Done** (can be closed):

- [ ] acceptance criteria met
- [ ] tests for new logic, CI green
- [ ] works with `docker compose up` from a clean state (`down -v`)
- [ ] SPEC, `.env.example` or documentation updated if the API, DB or configuration changed
- [ ] merged into `main`

## GitHub Project (board)

Columns: **Backlog → Todo → In progress → In review → Done**.

- Fields: *Role*, *Sprint* (milestone), *Priority* (`prio:must/should/could`), *Estimate* (S ≤ 2 h, M ≈ ½–1 day, L ≈ 1–2 days)
- Have at most 2 issues in *In progress* at a time.
- Blocked? Add the `blocked` label, say in a comment what is blocking you, and ping the owner in chat.

Issues, labels and milestones are created by the script `scripts/create_issues.py` (see `scripts/README.md`).

## Standards by area

**Python (backend, ML, simulator):** type hints, Ruff (lint + format), thin routers with logic in `services/`, schema changes only via an Alembic migration, exactly pinned versions in `requirements*.txt`.

**ML:** production code in `ml/src/`, notebooks for exploration only (clear all outputs before committing), features only from `backend/app/ml/features.py`, `random_state=42`. Artifacts go to `ml/artifacts/current/` only through the `trainer` container and only in a PR from the AI expert.

**TypeScript (frontend):** strict mode, no `any`, generated API types (`npm run gen:api`), data via TanStack Query, UI texts in English, every screen handles loading, error and empty states.

**Documentation:** Markdown in English; numbers only from generated reports. Diagrams as a source file (e.g. Mermaid or draw.io) + PNG export.

## Working with Claude Code / AI tools

- `CLAUDE.md` is the shared team context. Changes to it go through a PR like everything else.
- Personal settings go in `CLAUDE.local.md` (it is in `.gitignore`).
- **You are responsible for AI-generated code you commit.** You must understand it and be able to defend it at the presentation. Reviewers may ask "why".
- Run tests and the linter before the PR. "Claude said it works" is not a test.
- Do not put secrets (`.env`, passwords) into prompts.

## Communication

- **Sync:** Mon and Thu, 15 min (what I did, what I am doing, what blocks me)
- **Sprint review:** Sunday evening, 20 min, demo of what is on `main`
- **Decisions** that affect others must be recorded in an issue or ADR (`docs/adr/`), not only in chat
- **Can't make it / falling behind:** say so right away, not the day before the deadline. Each area has a deputy (PLAN §6)
