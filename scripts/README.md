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
