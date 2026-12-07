"""Machine records: archived_at, optional installation date, wider code and model.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-07 22:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "machines", sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.alter_column("machines", "installed_at", existing_type=sa.Date(), nullable=True)
    op.alter_column(
        "machines",
        "code",
        existing_type=sa.String(length=20),
        type_=sa.String(length=32),
        existing_nullable=False,
    )
    op.alter_column(
        "machines",
        "model",
        existing_type=sa.String(length=100),
        type_=sa.String(length=120),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "machines",
        "model",
        existing_type=sa.String(length=120),
        type_=sa.String(length=100),
        existing_nullable=False,
    )
    op.alter_column(
        "machines",
        "code",
        existing_type=sa.String(length=32),
        type_=sa.String(length=20),
        existing_nullable=False,
    )
    op.execute(
        "UPDATE machines SET installed_at = created_at::date WHERE installed_at IS NULL"
    )
    op.alter_column("machines", "installed_at", existing_type=sa.Date(), nullable=False)
    op.drop_column("machines", "archived_at")
