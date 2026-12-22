"""Request and response schemas for the chat API."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

MESSAGE_MAX_CHARS = 2000
HISTORY_ITEM_MAX_CHARS = 4000
HISTORY_MAX_ITEMS = 20

Role = Literal["user", "assistant"]


class ChatMessage(BaseModel):
    """A single conversation turn. ``system`` is deliberately not an accepted role."""

    model_config = ConfigDict(frozen=True)

    role: Role
    content: Annotated[str, Field(min_length=1, max_length=HISTORY_ITEM_MAX_CHARS)]


class ChatRequest(BaseModel):
    message: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MESSAGE_MAX_CHARS)
    ]
    history: list[ChatMessage] = Field(default_factory=list, max_length=HISTORY_MAX_ITEMS)
    session_id: UUID | None = None


class ChatResponse(BaseModel):
    reply: str
    provider: str
    model: str
    request_id: str


class ErrorBody(BaseModel):
    code: str
    message: str
    retryable: bool
    request_id: str


class ErrorResponse(BaseModel):
    error: ErrorBody
