"""Sign-in sessions and user accounts (SPEC §3, "Sign-in and roles")."""

from __future__ import annotations

import hashlib
import secrets
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models import Account, AccountSession
from app.schemas.auth import AccountCreate, AccountRole, Credentials
from app.services.errors import (
    ConflictError,
    NotFoundError,
    TooManyRequestsError,
    UnauthorizedError,
)
from app.services.passwords import hash_password, verify_password

SESSION_LIFETIME = timedelta(hours=8)


def _now() -> datetime:
    return datetime.now(UTC)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def csrf_token(token: str) -> str:
    """Bound to the session; another site cannot read the cookie to compute it."""
    return _sha256(f"csrf:{token}")


# --- sign-in ---


@dataclass
class LoginLimiter:
    """At most ``limit`` failed sign-ins per username in ``window`` seconds.

    In memory, because the API runs in one process. Not per IP address: behind
    the proxies a client could forge it.
    """

    limit: int = 10
    window: float = 300.0
    clock: Callable[[], float] = time.monotonic
    _attempts: dict[str, list[float]] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def attempt(self, username: str) -> None:
        """Counts before the password is checked, so that parallel guesses
        cannot slip through; ``success`` forgets them."""
        since = self.clock() - self.window
        with self._lock:
            if len(self._attempts) > 1000:
                self._attempts = {
                    u: ts for u, ts in self._attempts.items() if ts[-1] > since
                }
            recent = [t for t in self._attempts.get(username, []) if t > since]
            if len(recent) >= self.limit:
                raise TooManyRequestsError("too many sign-in attempts")
            self._attempts[username] = [*recent, self.clock()]

    def success(self, username: str) -> None:
        with self._lock:
            self._attempts.pop(username, None)


def sign_in(
    db: Session, limiter: LoginLimiter, body: Credentials
) -> tuple[str, AccountSession]:
    """The cookie value and the new session."""
    limiter.attempt(body.username)
    account = db.scalar(select(Account).where(Account.username == body.username))
    checked_hash = account.password_hash if account else None
    valid = verify_password(checked_hash, body.password)
    if account is not None:
        # The account may have been disabled or got a new password meanwhile.
        db.refresh(account, with_for_update=True)
    if (
        not valid
        or account is None
        or account.disabled_at is not None
        or account.password_hash != checked_hash
    ):
        raise UnauthorizedError("invalid username or password")
    limiter.success(body.username)

    now = _now()
    db.execute(delete(AccountSession).where(AccountSession.expires_at <= now))
    token = secrets.token_urlsafe(32)
    session = AccountSession(
        account=account, token_hash=_sha256(token), expires_at=now + SESSION_LIFETIME
    )
    db.add(session)
    db.commit()
    return token, session


def find_session(db: Session, token: str) -> AccountSession | None:
    """The valid session of a cookie: not expired, the account not disabled."""
    return db.scalar(
        select(AccountSession)
        .join(AccountSession.account)
        .where(
            AccountSession.token_hash == _sha256(token),
            AccountSession.expires_at > _now(),
            Account.disabled_at.is_(None),
        )
        .options(joinedload(AccountSession.account))
    )


def sign_out(db: Session, token: str) -> None:
    db.execute(
        delete(AccountSession).where(AccountSession.token_hash == _sha256(token))
    )
    db.commit()


# --- accounts ---


def list_accounts(db: Session) -> Sequence[Account]:
    return db.scalars(select(Account).order_by(Account.username)).all()


def create_account(db: Session, body: AccountCreate) -> Account:
    account = Account(
        username=body.username,
        password_hash=hash_password(body.password),
        role=body.role,
    )
    db.add(account)
    try:
        db.commit()
    except IntegrityError as exc:  # the unique username is the only constraint
        db.rollback()
        raise ConflictError("username_taken") from exc
    return account


def disable_account(db: Session, account_id: int, by_account_id: int | None) -> None:
    if account_id == by_account_id:
        raise ConflictError("cannot_disable_self")
    # Locks the admins: two of them disabling each other at once must leave one.
    admins = db.scalars(
        select(Account)
        .where(Account.role == AccountRole.admin, Account.disabled_at.is_(None))
        .order_by(Account.id)
        .with_for_update()
    ).all()
    if [a.id for a in admins] == [account_id]:
        raise ConflictError("last_admin")
    account = db.get(Account, account_id)
    if account is None:
        raise NotFoundError(f"Account {account_id} not found")
    account.disabled_at = account.disabled_at or _now()
    _revoke_sessions(db, account)
    db.commit()


def _revoke_sessions(db: Session, account: Account) -> None:
    db.execute(delete(AccountSession).where(AccountSession.account_id == account.id))


# --- operator commands (app.accounts) ---


def _by_username(db: Session, username: str) -> Account:
    account = db.scalar(
        select(Account).where(Account.username == username).with_for_update()
    )
    if account is None:
        raise NotFoundError(f"Account {username} not found")
    return account


def reset_password(db: Session, username: str, password: str) -> None:
    account = _by_username(db, username)
    account.password_hash = hash_password(password)
    _revoke_sessions(db, account)
    db.commit()


def set_role(db: Session, username: str, role: AccountRole) -> None:
    account = _by_username(db, username)
    account.role = role
    _revoke_sessions(db, account)
    db.commit()
