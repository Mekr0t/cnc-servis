"""User accounts and their sign-in sessions (SPEC §2). Technicians are not users."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.types import CreatedAt, Timestamp, pg_enum
from app.schemas.auth import AccountRole


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint("username = lower(username)", name="username_lower"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[AccountRole] = mapped_column(pg_enum(AccountRole, "account_role"))
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[CreatedAt]


class AccountSession(Base):
    """A signed-in browser. Signing out or revoking deletes the row."""

    __tablename__ = "account_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    # SHA-256 of the cookie, so that a leaked table lets nobody in.
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[Timestamp]
    created_at: Mapped[CreatedAt]

    account: Mapped[Account] = relationship()
