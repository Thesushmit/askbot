"""Application factory. Vercel entrypoint: ``askbot.main:app``."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from askbot import __version__
from askbot.api import routes_chat, routes_health
from askbot.config import Settings
from askbot.core.error_handlers import register_error_handlers
from askbot.core.logging import configure_logging
from askbot.core.middleware import REQUEST_ID_HEADER, RequestContextMiddleware
from askbot.core.rate_limit import SlidingWindowRateLimiter
from askbot.providers.factory import build_router
from askbot.providers.router import ProviderRouter
from askbot.repositories.chat_repository import (
    ChatRepository,
    NoopChatRepository,
    SupabaseChatRepository,
)


def build_repository(settings: Settings) -> ChatRepository:
    if settings.enable_persistence and settings.supabase_url and settings.supabase_secret_key:
        return SupabaseChatRepository(settings.supabase_url, settings.supabase_secret_key)
    return NoopChatRepository()


def create_app(
    settings: Settings | None = None,
    *,
    router: ProviderRouter | None = None,
    repository: ChatRepository | None = None,
) -> FastAPI:
    """Build the app. Collaborators can be injected for tests."""
    settings = settings or Settings()
    configure_logging(settings.log_level)
    router = router or build_router(settings)
    repository = repository or build_repository(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await router.aclose()
        await repository.aclose()

    docs = settings.docs_enabled
    app = FastAPI(
        title="AskBot",
        version=__version__,
        lifespan=lifespan,
        docs_url="/api/docs" if docs else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if docs else None,
    )
    app.state.settings = settings
    app.state.router = router
    app.state.repository = repository
    app.state.rate_limiter = SlidingWindowRateLimiter(settings.rate_limit_per_minute)

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["GET", "POST", "DELETE"],
            allow_headers=["Content-Type"],
            expose_headers=[REQUEST_ID_HEADER, "Retry-After"],
        )
    app.add_middleware(RequestContextMiddleware)

    register_error_handlers(app)
    app.include_router(routes_health.router)
    app.include_router(routes_chat.router)
    return app


app = create_app()
