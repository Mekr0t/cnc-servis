"""Operator commands for user accounts (SPEC §3, "Sign-in and roles").

    python -m app.accounts create NAME [--role dispatcher]   (the first admin)
    python -m app.accounts reset-password NAME
    python -m app.accounts set-role NAME ROLE

The password is asked for, or read from the standard input of a script; it is
never an argument, because those end up in the shell history.
"""

from __future__ import annotations

import argparse
import getpass
import sys
from collections.abc import Sequence

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.db import get_sessionmaker
from app.schemas.auth import AccountCreate, AccountRole
from app.services import auth_service
from app.services.errors import ServiceError


def _read_password() -> str:
    if not sys.stdin.isatty():
        return sys.stdin.readline().rstrip("\r\n")
    password = getpass.getpass("Password (at least 12 characters): ")
    if getpass.getpass("Again: ") != password:
        raise SystemExit("the passwords differ")
    return password


def run(db: Session, args: argparse.Namespace) -> str:
    role = AccountRole(getattr(args, "role", AccountRole.dispatcher))
    name = args.username.strip().lower()
    if args.command == "set-role":
        auth_service.set_role(db, name, role)
        return f"{name} is now {role}"
    # Also checks the new password of reset-password.
    body = AccountCreate(username=name, password=_read_password(), role=role)
    if args.command == "create":
        auth_service.create_account(db, body)
        return f"created {role} {name}"
    auth_service.reset_password(db, name, body.password)
    return f"new password set for {name}"


def parse(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m app.accounts", description="Manage user accounts."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    roles = [r.value for r in AccountRole]
    create = commands.add_parser("create")
    create.add_argument("username")
    create.add_argument("--role", choices=roles, default=AccountRole.admin.value)
    commands.add_parser("reset-password").add_argument("username")
    set_role = commands.add_parser("set-role")
    set_role.add_argument("username")
    set_role.add_argument("role", choices=roles)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse(argv)
    try:
        with get_sessionmaker()() as db:
            print(run(db, args))
    except ValidationError as exc:
        # Not str(exc): it contains the rejected password.
        for error in exc.errors():
            print(f"{error['loc'][0]}: {error['msg']}", file=sys.stderr)
        return 1
    except ServiceError as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
