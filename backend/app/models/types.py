"""Shared column types of the DB schema (SPEC §2).

The Python enums are the API enums: their values are the DB enum values.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from sqlalchemy import DateTime, Enum, Numeric, func
from sqlalchemy.orm import mapped_column


def pg_enum(enum_cls: type[StrEnum], name: str) -> Enum:
    """A named PostgreSQL enum storing the member *values* (not the names)."""
    return Enum(
        enum_cls,
        name=name,
        values_callable=lambda cls: [member.value for member in cls],
        validate_strings=True,
    )


# Euros and hours: exact in the DB, floats in Python (the engine computes in float).
Money = Numeric(12, 2, asdecimal=False)
Hours = Numeric(6, 2, asdecimal=False)

CreatedAt = Annotated[
    datetime,
    mapped_column(DateTime(timezone=True), server_default=func.now()),
]
Timestamp = Annotated[datetime, mapped_column(DateTime(timezone=True))]
