"""FastAPI dependency providers. Tests swap these via ``app.dependency_overrides``."""

from typing import cast

from fastapi import Request

from askbot.config import Settings
from askbot.core.exceptions import RateLimitedError
from askbot.core.rate_limit import SlidingWindowRateLimiter
from askbot.providers.router import ProviderRouter
from askbot.repositories.chat_repository import ChatRepository
from askbot.services.chat_service import ChatService


def get_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_repository(request: Request) -> ChatRepository:
    return cast(ChatRepository, request.app.state.repository)


def get_router(request: Request) -> ProviderRouter:
    return cast(ProviderRouter, request.app.state.router)


def get_chat_service(request: Request) -> ChatService:
    return ChatService(get_router(request), get_repository(request), get_settings(request))


def client_ip(request: Request) -> str:
    """Client IP for rate limiting.

    Uses the first ``x-forwarded-for`` value, which Vercel sets itself. Behind any other proxy
    this header can be spoofed, so only trust it where the platform overwrites it.
    """
    forwarded = request.headers.get("x-forwarded-for", "")
    first = forwarded.split(",")[0].strip()
    if first:
        return first
    return request.client.host if request.client else "unknown"


async def enforce_rate_limit(request: Request) -> None:
    limiter = cast(SlidingWindowRateLimiter, request.app.state.rate_limiter)
    retry_after = limiter.check(client_ip(request))
    if retry_after is not None:
        raise RateLimitedError(retry_after)
