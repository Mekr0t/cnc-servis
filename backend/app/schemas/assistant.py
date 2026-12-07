"""POST /assistant/chat: the read-only AI assistant (SPEC §8.2)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

MAX_MESSAGES = 10
MAX_MESSAGE_CHARS = 1000
# An answer the API returned must fit back in as history (max_tokens 500).
MAX_ASSISTANT_MESSAGE_CHARS = 4000


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=MAX_ASSISTANT_MESSAGE_CHARS
        ),
    ]

    @model_validator(mode="after")
    def _user_limit(self) -> ChatMessage:
        if self.role == "user" and len(self.content) > MAX_MESSAGE_CHARS:
            raise ValueError(
                f"a user message must have at most {MAX_MESSAGE_CHARS} characters"
            )
        return self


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
    sources: list[str] = Field(
        description="human-readable list of the data the answer could use"
    )
    model: str = Field(description="id of the LLM that answered")
    context_at: datetime = Field(description="time of the data snapshot")
    truncated: bool = Field(
        default=False, description="the model hit its token limit: the answer is cut"
    )
