"""Sign-in and user accounts (ARCH-14)."""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response, status

from app.api.v1.common import CONFLICT, NOT_FOUND, AppSettings, Db
from app.api.v1.security import (
    AUTH_ERRORS,
    COOKIE,
    Admin,
    User,
    check_origin,
    no_store,
)
from app.schemas.auth import (
    AccountCreate,
    AccountOut,
    Credentials,
    Identity,
    SessionOut,
)
from app.schemas.common import ErrorResponse
from app.services import auth_service
from app.services.auth_service import LoginLimiter

router = APIRouter(
    tags=["auth"], dependencies=[Depends(no_store)], responses=AUTH_ERRORS
)

# The cookie is sent to the API only, never to the static files.
COOKIE_PATH = "/api/v1"


@lru_cache
def get_login_limiter() -> LoginLimiter:
    return LoginLimiter()


@router.post(
    "/auth/login",
    response_model=SessionOut,
    dependencies=[Depends(check_origin)],
    responses={
        status.HTTP_429_TOO_MANY_REQUESTS: {
            "model": ErrorResponse,
            "description": "Too many sign-in attempts",
        }
    },
)
def login(
    body: Credentials,
    response: Response,
    db: Db,
    settings: AppSettings,
    limiter: Annotated[LoginLimiter, Depends(get_login_limiter)],
) -> Any:
    """Start a session: sets the cookie `cnc_session` for 8 hours."""
    token, session = auth_service.sign_in(db, limiter, body)
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(auth_service.SESSION_LIFETIME.total_seconds()),
        path=COOKIE_PATH,
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )
    return SessionOut(
        account=Identity.model_validate(session.account),
        expires_at=session.expires_at,
        csrf_token=auth_service.csrf_token(token),
    )


@router.get("/auth/session", response_model=SessionOut)
def current_session(caller: User) -> Any:
    """The signed-in user and the CSRF token, e.g. after a page reload."""
    return caller.session


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(caller: User, response: Response, db: Db) -> None:
    if caller.token is not None:
        auth_service.sign_out(db, caller.token)
    response.delete_cookie(COOKIE, path=COOKIE_PATH)


@router.get("/accounts", response_model=list[AccountOut])
def list_accounts(caller: Admin, db: Db) -> Any:
    return auth_service.list_accounts(db)


@router.post(
    "/accounts",
    status_code=status.HTTP_201_CREATED,
    response_model=AccountOut,
    responses=CONFLICT,
)
def create_account(body: AccountCreate, caller: Admin, db: Db) -> Any:
    """409 `username_taken`."""
    return auth_service.create_account(db, body)


@router.post(
    "/accounts/{id}/disable",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=NOT_FOUND | CONFLICT,
)
def disable_account(id: int, caller: Admin, db: Db) -> None:
    """Signs the user out everywhere. 409 `cannot_disable_self`, `last_admin`."""
    own_id = caller.session.account.id if caller.session else None
    auth_service.disable_account(db, id, own_id)
