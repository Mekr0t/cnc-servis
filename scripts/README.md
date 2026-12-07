# Scripts

## `create_issues.py`: backlog → GitHub Issues

From `backlog.json` it creates labels (role, priority, area, estimate), 3 milestones (sprints) and 41 issues with acceptance criteria in the repo. Dependencies are added as `#number` links. The script is idempotent: when run again, it skips existing issues (matched by `[KEY]` in the title).

You need the [GitHub CLI](https://cli.github.com/) and Python 3.9+.

```bash
gh auth login
gh auth refresh -s project          # only if you want to add the issues straight to a GitHub Project

# 1) dry run first
python scripts/create_issues.py --dry-run --assignees ai=Mekr0t,domain=martinsaxa,architect=Shars4,engineer=jakub-spisak

# 2) for real (the Project must exist, with the exact name as on GitHub)
python scripts/create_issues.py --assignees ai=Mekr0t,domain=martinsaxa,architect=Shars4,engineer=jakub-spisak --project "CNC Servis"
```

Roles without a given username are not assigned. This can be filled in later on the board.

**Changing the backlog:** edit `backlog.json`, then:

```bash
python scripts/create_issues.py --markdown docs/BACKLOG.md   # overview in the repo
python scripts/create_issues.py                              # creates only new issues
```

The script does not modify existing issues. Make changes to them directly on GitHub.

**Board tip:** in the GitHub Project set *Group by: Milestone* (sprints) and a filter such as `label:role:ai-expert` to see each role's view.

## `smoke_test.py`: end-to-end check of a running stack

Walks the demo through the REST API only:
1. The model is loaded and the seed is present.
2. The simulator sends readings.
3. A gateway reading of a clear failure gets an explained recommendation, which the test then rejects.
4. `POST /predict` answers.
5. The `overheat` scenario on CNC-03 produces a recommendation; the test accepts it with a technician and completes the work order.
6. CNC-03 is `ok` again.

It uses the standard library only, so it runs in the api container; the host needs nothing but Docker. Exit code 0 means every check passed.

```bash
docker compose up -d --build --wait
docker compose cp scripts/smoke_test.py api:/tmp/smoke_test.py
docker compose exec api python /tmp/smoke_test.py            # --no-simulator, --timeout 180
python scripts/smoke_test.py --api https://<host>/api/v1      # any deployment, e.g. Azure
```

Where sign-in is on (SPEC §3), as on Azure, add `--user NAME` and set the environment variables `SMOKE_PASSWORD` (of that user) and `SIMULATOR_TOKEN`. The API accepts readings only from the simulator.

It changes the demo data (one scenario, one recommendation, one work order).

The CI job `e2e` runs it after a clean checkout, `cp .env.example .env` and `docker compose up --build`. That is the hand-in check. Then it repeats the test with sign-in on.
