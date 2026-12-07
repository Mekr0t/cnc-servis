"""POST /assistant/chat: the read-only AI assistant (SPEC §8.2)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

MAX_MESSAGES = 10
MAX_MESSAGE_CHARS = 1000


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=MAX_MESSAGE_CHARS
        ),
    ]


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(
        min_length=1,
        max_length=MAX_MESSAGES,
        description="the conversation so far, oldest first; the last one is the "
        "user's question",
    )
    machine_id: int | None = Field(
        default=None, description="machine the user is looking at (extra context)"
    )

    @field_validator("messages")
    @classmethod
    def _last_is_user(cls, v: list[ChatMessage]) -> list[ChatMessage]:
        if v[-1].role != "user":
            raise ValueError("the last message must be from the user")
        return v


class ChatResponse(BaseModel):
    answer: str
    language: Literal["en", "sk"] = Field(
        description="language of the answer, decided from the last user message"
    )
    sources: list[str] = Field(
        description="human-readable list of the data the answer could use"
    )
    model: str = Field(description="id of the LLM that answered")
    context_at: datetime = Field(description="time of the data snapshot")
