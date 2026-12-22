"""Prompt assembly, history trimming and the chat use case."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass

from askbot.config import Settings
from askbot.core.exceptions import PersistenceError
from askbot.core.logging import log_event
from askbot.core.prompts import SYSTEM_PROMPT, SYSTEM_PROMPT_VERSION
from askbot.providers.router import ProviderRouter
from askbot.repositories.chat_repository import ChatRepository
from askbot.schemas.chat import ChatMessage, ChatRequest
from askbot.services.postprocess import finalize_reply


@dataclass(frozen=True)
class ChatOutcome:
    reply: str
    provider: str
    model: str


def trim_history(
    history: Sequence[ChatMessage], *, window: int, max_chars: int
) -> list[ChatMessage]:
    """Return the newest history that fits the limits and is valid for every provider.

    The result starts with a ``user`` turn, strictly alternates roles and ends with an
    ``assistant`` turn, so that appending the new user message keeps alternation intact.
    """
    recent = list(history[-window:]) if window > 0 else []

    alternating: list[ChatMessage] = []
    for message in recent:
        if alternating and alternating[-1].role == message.role:
            alternating[-1] = message  # keep the newest of a same-role run
        else:
            alternating.append(message)

    def total_chars() -> int:
        return sum(len(m.content) for m in alternating)

    while alternating and (alternating[0].role != "user" or total_chars() > max_chars):
        alternating.pop(0)
    if alternating and alternating[-1].role == "user":
        alternating.pop()  # an unanswered question would collide with the new message
    return alternating


class ChatService:
    def __init__(
        self, router: ProviderRouter, repository: ChatRepository, settings: Settings
    ) -> None:
        self._router = router
        self._repository = repository
        self._settings = settings

    async def reply(self, request: ChatRequest) -> ChatOutcome:
        history = trim_history(
            request.history,
            window=self._settings.history_window,
            max_chars=self._settings.history_max_chars,
        )
        messages = [*history, ChatMessage(role="user", content=request.message)]

        result = await self._router.generate(SYSTEM_PROMPT, messages)
        reply = finalize_reply(result, self._settings.reply_max_chars)

        log_event(
            logging.INFO,
            "chat",
            provider=result.provider,
            model=result.model,
            truncated=result.truncated,
            blocked=result.blocked,
            prompt_version=SYSTEM_PROMPT_VERSION,
            history_sent=len(history),
            message_chars=len(request.message),
            reply_chars=len(reply),
        )
        await self._persist(request, reply, result.provider, result.model)
        return ChatOutcome(reply=reply, provider=result.provider, model=result.model)

    async def _persist(self, request: ChatRequest, reply: str, provider: str, model: str) -> None:
        if request.session_id is None:
            return
        try:
            await self._repository.save_turn(
                session_id=request.session_id,
                user_message=request.message,
                reply=reply,
                provider=provider,
                model=model,
            )
        except PersistenceError as exc:
            log_event(logging.WARNING, "persistence_failed", error=str(exc))
