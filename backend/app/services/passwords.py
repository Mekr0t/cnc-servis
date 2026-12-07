"""Password hashing: Argon2id with the OWASP parameters (19 MiB, 2 passes)."""

from __future__ import annotations

import secrets
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.services.errors import TooManyRequestsError

_hasher = PasswordHasher(time_cost=2, memory_cost=19 * 1024, parallelism=1)
# Hashing is expensive on purpose: a flood of sign-ins must not take all the
# memory and worker threads of the API.
_slots = threading.BoundedSemaphore(2)
_WAIT_SECONDS = 2.0


@contextmanager
def _slot() -> Iterator[None]:
    if not _slots.acquire(timeout=_WAIT_SECONDS):
        raise TooManyRequestsError("too many sign-in attempts")
    try:
        yield
    finally:
        _slots.release()


@lru_cache
def _unknown_user_hash() -> str:
    return _hasher.hash(secrets.token_urlsafe())


def hash_password(password: str) -> str:
    with _slot():
        return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    """None (unknown user) takes as long as a wrong password, so the response
    time does not tell which usernames exist."""
    with _slot():
        try:
            _hasher.verify(password_hash or _unknown_user_hash(), password)
        except VerifyMismatchError:
            return False
    return password_hash is not None
