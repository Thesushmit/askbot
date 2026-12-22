"""Chat endpoints."""

import logging
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response

from askbot.core.exceptions import PersistenceError
from askbot.core.logging import log_event
from askbot.dependencies import enforce_rate_limit, get_chat_service, get_repository
from askbot.repositories.chat_repository import ChatRepository
from askbot.schemas.chat import ChatRequest, ChatResponse, ErrorResponse
from askbot.services.chat_service import ChatService

router = APIRouter(prefix="/api", tags=["chat"])

_ERRORS: dict[int | str, dict[str, Any]] = {
    422: {"model": ErrorResponse},
    429: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
    504: {"model": ErrorResponse},
}


@router.post(
    "/chat",
    response_model=ChatResponse,
    dependencies=[Depends(enforce_rate_limit)],
    responses=_ERRORS,
)
async def chat(
    body: ChatRequest,
    request: Request,
    service: Annotated[ChatService, Depends(get_chat_service)],
) -> ChatResponse:
    outcome = await service.reply(body)
    return ChatResponse(
        reply=outcome.reply,
        provider=outcome.provider,
        model=outcome.model,
        request_id=str(request.state.request_id),
    )


@router.delete("/chat/{session_id}", status_code=204)
async def delete_session(
    session_id: UUID, repository: Annotated[ChatRepository, Depends(get_repository)]
) -> Response:
    """Delete a session's stored messages. Idempotent; a no-op when persistence is off."""
    try:
        await repository.delete_session(session_id)
    except PersistenceError as exc:
        log_event(logging.WARNING, "persistence_delete_failed", error=str(exc))
    return Response(status_code=204)
