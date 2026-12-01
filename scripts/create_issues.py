#!/usr/bin/env python3
"""Create labels, milestones and issues from scripts/backlog.json in a GitHub repo (via the gh CLI).

Usage (from the repo root, after `gh auth login`):
    python scripts/create_issues.py --dry-run
    python scripts/create_issues.py --assignees ai=Mekr0t,domain=martinsaxa,architect=Shars4,engineer=jakub-spisak
    python scripts/create_issues.py --project "CNC Servis"      # requires: gh auth refresh -s project
    python scripts/create_issues.py --markdown docs/BACKLOG.md  # only generates BACKLOG.md

The script is idempotent: existing issues (matched by [KEY] in the title) are skipped.
Python standard library only (3.9+).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

BACKLOG = Path(__file__).resolve().parent / "backlog.json"

PRIORITY_COLORS = {"must": "b60205", "should": "fbca04", "could": "c5def5"}
AREA_COLOR = "ededed"
SIZE_COLOR = "bfdadc"
EXTRA_LABELS = {
    "type:bug": ("d73a4a", "Bug"),
    "blocked": ("000000", "Waiting on something else - say what in a comment"),
}
ESTIMATE_TEXT = {"S": "S (≤ 2 h)", "M": "M (½–1 day)", "L": "L (1–2 days)"}
KEY_RE = re.compile(r"^\[([A-Z]+-\d+)\]")


TRANSIENT_ERRORS = ("HTTP 5", "Something went wrong", "submitted too quickly", "secondary rate limit")
RETRY_DELAYS = (5, 15, 30, 60)


def gh(*args: str, check: bool = True, retry: bool = True) -> str:
    """Run gh; retry transient GitHub errors (HTTP 5xx, GraphQL 'Something went wrong', abuse limits)."""
    delays = RETRY_DELAYS if retry else ()
    for attempt in range(len(delays) + 1):
        proc = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8")
        if proc.returncode == 0 or not check:
            return proc.stdout.strip()
        err = proc.stderr.strip()
        if attempt < len(delays) and any(t in err for t in TRANSIENT_ERRORS):
            print(f"    transient GitHub error, retrying in {delays[attempt]} s ...", file=sys.stderr)
            time.sleep(delays[attempt])
            continue
        sys.exit(f"gh {' '.join(args[:3])} ... failed:\n{err}")
    raise AssertionError("unreachable")


def load() -> dict:
    data = json.loads(BACKLOG.read_text(encoding="utf-8"))
    keys = [i["key"] for i in data["items"]]
    if len(keys) != len(set(keys)):
        sys.exit("backlog.json: duplicate keys")
    for item in data["items"]:
        for dep in item["depends"]:
            if dep not in keys:
                sys.exit(f"{item['key']}: unknown dependency {dep}")
        if item["role"] not in data["roles"] or str(item["sprint"]) not in data["sprints"]:
            sys.exit(f"{item['key']}: unknown role or sprint")
    return data


def labels_for(item: dict, data: dict) -> list[str]:
    return [
        data["roles"][item["role"]]["label"],
        f"prio:{item['priority']}",
        f"area:{item['area']}",
        f"size:{item['estimate']}",
    ]


def issue_title(item: dict) -> str:
    return f"[{item['key']}] {item['title']}"


def issue_body(item: dict, data: dict, refs: dict[str, int] | None = None) -> str:
    role = data["roles"][item["role"]]
    deps = ", ".join(
        f"#{refs[d]} ({d})" if refs and d in refs else d for d in item["depends"]
    ) or "—"
    lines = [
        f"**Role:** {role['name']} ({role['member']}) · **Priority:** {item['priority']} · "
        f"**Estimate:** {ESTIMATE_TEXT[item['estimate']]} · "
        f"**Sprint:** {data['sprints'][str(item['sprint'])]['title']}",
        "",
        "## Context",
        item["context"],
        "",
        "## Tasks",
        *[f"- [ ] {t}" for t in item["tasks"]],
        "",
        "## Acceptance criteria",
        *[f"- [ ] {a}" for a in item["acceptance"]],
        "",
        f"**Depends on:** {deps}",
    ]
    return "\n".join(lines) + "\n"


def to_markdown(data: dict) -> str:
    items = data["items"]
    out = [
        "# Backlog",
        "",
        "> Generated from `scripts/backlog.json` (`python scripts/create_issues.py --markdown docs/BACKLOG.md`).",
        "> Do not edit by hand: change the JSON and regenerate. The live task status is on the GitHub Project board.",
        "",
        "## Overview by role",
        "",
        "| Role | Member | Sprint 1 | Sprint 2 | Sprint 3 | Total | must |",
        "|---|---|---|---|---|---|---|",
    ]
    for rk, role in data["roles"].items():
        mine = [i for i in items if i["role"] == rk]
        per = [sum(1 for i in mine if i["sprint"] == s) for s in (1, 2, 3)]
        must = sum(1 for i in mine if i["priority"] == "must")
        out.append(f"| {role['name']} | {role['member']} | {per[0]} | {per[1]} | {per[2]} | {len(mine)} | {must} |")
    for sk, sprint in data["sprints"].items():
        out += ["", f"## {sprint['title']}", "", f"*{sprint['description']}*", ""]
        out += ["| Key | Task | Role | Priority | Estimate | Depends on |", "|---|---|---|---|---|---|"]
        for i in (i for i in items if str(i["sprint"]) == sk):
            deps = ", ".join(i["depends"]) or "—"
            out.append(
                f"| {i['key']} | {i['title']} | {data['roles'][i['role']]['name']} | "
                f"{i['priority']} | {i['estimate']} | {deps} |"
            )
    out += ["", "## Task details", ""]
    for i in items:
        out += [f"<details><summary><b>{i['key']}</b> – {i['title']}</summary>", ""]
        out += [issue_body(i, data), "</details>", ""]
    return "\n".join(out)


def ensure_labels(data: dict, dry: bool) -> None:
    wanted: dict[str, tuple[str, str]] = {}
    for role in data["roles"].values():
        wanted[role["label"]] = (role["color"], f"{role['name']} – {role['member']}")
    for p, c in PRIORITY_COLORS.items():
        wanted[f"prio:{p}"] = (c, f"Priority {p}")
    for area in sorted({i["area"] for i in data["items"]}):
        wanted[f"area:{area}"] = (AREA_COLOR, f"Area {area}")
    for s in ("S", "M", "L"):
        wanted[f"size:{s}"] = (SIZE_COLOR, f"Estimate {ESTIMATE_TEXT[s]}")
    wanted.update(EXTRA_LABELS)
    for name, (color, desc) in wanted.items():
        print(f"  label {name}")
        if not dry:
            gh("label", "create", name, "--color", color, "--description", desc, "--force")


def ensure_milestones(repo: str, data: dict, dry: bool) -> None:
    existing = set()
    if not dry:
        raw = gh("api", f"repos/{repo}/milestones?state=all&per_page=100")
        existing = {m["title"] for m in json.loads(raw or "[]")}
    for sprint in data["sprints"].values():
        if sprint["title"] in existing:
            print(f"  milestone {sprint['title']} (exists)")
            continue
        print(f"  milestone {sprint['title']}")
        if not dry:
            gh(
                "api", "-X", "POST", f"repos/{repo}/milestones",
                "-f", f"title={sprint['title']}",
                "-f", f"due_on={sprint['due_on']}",
                "-f", f"description={sprint['description']}",
            )


def existing_issues(dry: bool) -> tuple[dict[str, int], dict[str, str]]:
    """Return {key: issue number} and {key: current body} for issues already in the repo."""
    if dry:
        return {}, {}
    raw = gh("issue", "list", "--state", "all", "--limit", "1000", "--json", "number,title,body")
    numbers: dict[str, int] = {}
    bodies: dict[str, str] = {}
    for issue in json.loads(raw or "[]"):
        m = KEY_RE.match(issue["title"])
        if m:
            numbers[m.group(1)] = issue["number"]
            bodies[m.group(1)] = issue["body"]
    return numbers, bodies


def create_issue(cmd: list[str], key: str) -> int:
    """Create an issue. A failed create may still have gone through on GitHub's side,
    so before each retry check whether an issue with this key exists (avoids duplicates)."""
    for attempt in range(len(RETRY_DELAYS) + 1):
        proc = subprocess.run(["gh", *cmd], capture_output=True, text=True, encoding="utf-8")
        if proc.returncode == 0:
            return int(proc.stdout.strip().rstrip("/").rsplit("/", 1)[-1])
        err = proc.stderr.strip()
        if attempt == len(RETRY_DELAYS) or not any(t in err for t in TRANSIENT_ERRORS):
            sys.exit(f"gh issue create [{key}] failed:\n{err}")
        print(f"    transient GitHub error, retrying in {RETRY_DELAYS[attempt]} s ...", file=sys.stderr)
        time.sleep(RETRY_DELAYS[attempt])
        numbers, _ = existing_issues(dry=False)
        if key in numbers:
            return numbers[key]
    raise AssertionError("unreachable")


def parse_assignees(spec: str | None, data: dict) -> dict[str, str]:
    if not spec:
        return {}
    result = {}
    for part in spec.split(","):
        role, _, user = part.partition("=")
        role, user = role.strip(), user.strip().lstrip("@")
        if role not in data["roles"]:
            sys.exit(f"--assignees: unknown role '{role}' (options: {', '.join(data['roles'])})")
        if user and not user.startswith("<"):
            result[role] = user
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="create nothing, only print the plan")
    ap.add_argument("--assignees", help="role=gh_username,… (roles: ai, domain, architect, engineer)")
    ap.add_argument("--project", help="name of the GitHub Project to add the issues to")
    ap.add_argument("--markdown", metavar="FILE", help="only generate the markdown backlog into a file")
    args = ap.parse_args()

    data = load()

    if args.markdown:
        Path(args.markdown).write_text(to_markdown(data), encoding="utf-8")
        print(f"Written: {args.markdown}")
        return

    dry = args.dry_run
    assignees = parse_assignees(args.assignees, data)
    repo = "<repo>" if dry else gh("repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner")
    print(f"Repo: {repo}{'  (DRY RUN)' if dry else ''}")

    print("Labels:")
    ensure_labels(data, dry)
    print("Milestones:")
    ensure_milestones(repo, data, dry)

    refs, bodies = existing_issues(dry)
    created: list[dict] = []
    print("Issues:")
    for item in sorted(data["items"], key=lambda i: i["sprint"]):
        title = issue_title(item)
        if item["key"] in refs:
            print(f"  = #{refs[item['key']]} {title} (exists)")
            continue
        cmd = [
            "issue", "create", "--title", title, "--body", issue_body(item, data, refs),
            "--milestone", data["sprints"][str(item["sprint"])]["title"],
        ]
        for label in labels_for(item, data):
            cmd += ["--label", label]
        if item["role"] in assignees:
            cmd += ["--assignee", assignees[item["role"]]]
        if args.project:
            cmd += ["--project", args.project]
        if dry:
            who = assignees.get(item["role"], "-")
            print(f"  + {title}  [{', '.join(labels_for(item, data))}] assignee={who}")
            continue
        number = create_issue(cmd, item["key"])
        refs[item["key"]] = number
        created.append(item)
        print(f"  + #{number} {title}")

    # Second pass: dependencies as #numbers (they may not have existed at creation time).
    # Checks every issue, so a run interrupted before this point is repaired by the next run.
    if not dry:
        updated = 0
        for item in data["items"]:
            body = issue_body(item, data, refs)
            current = bodies.get(item["key"], "").replace("\r\n", "\n").strip()
            if item["depends"] and current != body.strip():
                gh("issue", "edit", str(refs[item["key"]]), "--body", body)
                updated += 1
        print(f"Done: created {len(created)} issues, updated dependency links in {updated}.")


if __name__ == "__main__":
    main()
