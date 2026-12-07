"""Who is calling and what they may do (SPEC §3, "Sign-in and roles").

People sign in and send the session cookie, plus X-CSRF-Token when they change
something. The simulator sends a bearer token and can only do its job.
"""

from __future__ import annotations

import hmac
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Any

from fastapi import Depends, Request, Response, Security, status
from fastapi.security import APIKeyCookie, HTTPAuthorizationCredentials, HTTPBearer

from app.api.v1.common import AppSettings, Db
from app.core.config import Settings
from app.schemas.auth import AccountRole, Identity, SessionOut
from app.schemas.common import ErrorResponse
from app.services import auth_service
from app.services.errors import ForbiddenError, UnauthorizedError

COOKIE = "cnc_session"
CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = ("GET", "HEAD", "OPTIONS")

AUTH_ERRORS: dict[int | str, dict[str, Any]] = {
    status.HTTP_401_UNAUTHORIZED: {
        "model": ErrorResponse,
        "description": "Not signed in",
    },
    status.HTTP_403_FORBIDDEN: {
        "model": ErrorResponse,
        "description": "Not allowed for this role, or a wrong CSRF token or origin",
    },
}


class Role(StrEnum):
    admin = "admin"
    dispatcher = "dispatcher"
    simulator = "simulator"


@dataclass(frozen=True)
class Caller:
    roles: frozenset[Role]
    session: SessionOut | None = None  # of a person
    token: str | None = None  # the cookie


def _local_caller() -> Caller:
    """AUTH_ENABLED=false (local development): everyone may do everything."""
    return Caller(
        frozenset(Role),
        SessionOut(
            account=Identity(id=0, username="local", role=AccountRole.admin),
            expires_at=datetime.now(UTC) + auth_service.SESSION_LIFETIME,
            csrf_token="local",
        ),
    )


def check_origin(request: Request, settings: AppSettings) -> None:
    """A browser names the page that sends a POST; other sites are refused."""
    origin = request.headers.get("origin")
    if origin is not None and origin not in settings.trusted_origin_list:
        raise ForbiddenError("untrusted origin")


def _is_simulator(
    credentials: HTTPAuthorizationCredentials | None, settings: Settings
) -> bool:
    return (
        credentials is not None
        and bool(settings.simulator_token)
        and hmac.compare_digest(
            credentials.credentials.encode(), settings.simulator_token.encode()
        )
    )


def get_caller(
    request: Request,
    db: Db,
    settings: AppSettings,
    cookie: Annotated[
        str | None, Security(APIKeyCookie(name=COOKIE, auto_error=False))
    ],
    bearer: Annotated[
        HTTPAuthorizationCredentials | None, Security(HTTPBearer(auto_error=False))
    ],
) -> Caller:
    if not settings.auth_enabled:
        return _local_caller()
    if "authorization" in request.headers:
        if _is_simulator(bearer, settings):
            return Caller(frozenset({Role.simulator}))
        raise UnauthorizedError("invalid token")

    session = auth_service.find_session(db, cookie) if cookie else None
    if cookie is None or session is None:
        raise UnauthorizedError("not signed in")
    csrf = auth_service.csrf_token(cookie)
    if request.method not in SAFE_METHODS:
        check_origin(request, settings)
        sent = request.headers.get(CSRF_HEADER, "")
        if not hmac.compare_digest(sent.encode(), csrf.encode()):
            raise ForbiddenError("invalid CSRF token")
    return Caller(
        frozenset({Role(session.account.role.value)}),
        SessionOut(
            account=Identity.model_validate(session.account),
            expires_at=session.expires_at,
            csrf_token=csrf,
        ),
        cookie,
    )


CurrentCaller = Annotated[Caller, Depends(get_caller)]


def _allow(*roles: Role) -> Callable[[Caller], Caller]:
    def check(caller: CurrentCaller) -> Caller:
        if caller.roles.isdisjoint(roles):
            raise ForbiddenError("not allowed for this role")
        return caller

    return check


# Every route needs one of these; tests/db/test_auth.py checks that none is missing.
Admin = Annotated[Caller, Depends(_allow(Role.admin))]
User = Annotated[Caller, Depends(_allow(Role.admin, Role.dispatcher))]

ADMIN = [Depends(_allow(Role.admin))]
USER = [Depends(_allow(Role.admin, Role.dispatcher))]
SIMULATOR = [Depends(_allow(Role.simulator))]
USER_OR_SIMULATOR = [Depends(_allow(Role.admin, Role.dispatcher, Role.simulator))]


def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
