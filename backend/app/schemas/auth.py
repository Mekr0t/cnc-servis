"""Sign-in and user accounts (SPEC §3, "Sign-in and roles")."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, Field

from app.schemas.common import ApiModel


class AccountRole(StrEnum):
    admin = "admin"
    dispatcher = "dispatcher"


def normalize_username(value: object) -> object:
    return value.strip().lower() if isinstance(value, str) else value


Username = Annotated[
    str, BeforeValidator(normalize_username), Field(min_length=1, max_length=64)
]


class Credentials(BaseModel):
    username: Username
    password: str = Field(min_length=1, max_length=128)


class AccountCreate(BaseModel):
    username: Annotated[Username, Field(pattern=r"^[a-z0-9][a-z0-9._-]*$")]
    password: str = Field(min_length=12, max_length=128)
    role: AccountRole


class AccountOut(ApiModel):
    id: int
    username: str
    role: AccountRole
    disabled_at: datetime | None


class Identity(ApiModel):
    id: int
    username: str
    role: AccountRole


class SessionOut(ApiModel):
    """The signed-in user. ``csrf_token`` goes into the X-CSRF-Token header of
    every request that changes something."""

    account: Identity
    expires_at: datetime
    csrf_token: str
