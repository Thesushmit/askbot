"""Shared fixtures. No test ever calls a real LLM."""

import os
from collections.abc import AsyncIterator, Callable

# Must be set before `askbot.main` is imported (it builds a module-level app).
os.environ.setdefault("APP_ENV", "development")
os.environ.setdefault("LLM_CHAIN", "fake:echo")

import httpx  # noqa: E402
import pytest  # noqa: E402

from askbot.config import Settings  # noqa: E402
from askbot.core.exceptions import ProviderError  # noqa: E402
from askbot.main import create_app  # noqa: E402
from askbot.providers.base import LLMProvider, LLMResult  # noqa: E402
from askbot.providers.router import ProviderRouter, RouterEntry  # noqa: E402
from askbot.schemas.chat import ChatMessage  # noqa: E402


def make_settings(**overrides: object) -> Settings:
    """Settings that ignore any developer ``.env`` file."""
    base: dict[str, object] = {"app_env": "development", "llm_chain": "fake:echo"}
    return Settings(_env_file=None, **{**base, **overrides})  # type: ignore[arg-type]


def ok(text: str = "Hello!", *, provider: str = "p", model: str = "m", **kw: bool) -> LLMResult:
    return LLMResult(
        text=text,
        truncated=kw.get("truncated", False),
        blocked=kw.get("blocked", False),
        provider=provider,
        model=model,
    )


class ScriptedProvider(LLMProvider):
    """Plays back a list of results/exceptions, one per call, and records the calls."""

    def __init__(
        self,
        name: str,
        script: list[LLMResult | ProviderError],
        on_call: Callable[[], None] | None = None,
    ) -> None:
        self.name = name
        self._script = list(script)
        self._on_call = on_call
        self.calls: list[tuple[str, list[ChatMessage], str, float]] = []

    async def generate(
        self, system: str, messages: list[ChatMessage], *, model: str, timeout: float
    ) -> LLMResult:
        self.calls.append((system, messages, model, timeout))
        if self._on_call:
            self._on_call()
        item = self._script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds


def make_router(
    *providers: ScriptedProvider,
    clock: FakeClock | None = None,
    deadline: float = 20.0,
    timeout: float = 8.0,
) -> ProviderRouter:
    clock = clock or FakeClock()
    return ProviderRouter(
        [RouterEntry(p, f"model-{p.name}") for p in providers],
        provider_timeout=timeout,
        deadline_seconds=deadline,
        clock=clock,
        sleep=clock.sleep,
    )


@pytest.fixture
async def client_factory() -> AsyncIterator[Callable[..., httpx.AsyncClient]]:
    clients: list[httpx.AsyncClient] = []

    def build(
        router: ProviderRouter, *, raise_app_exceptions: bool = True, **settings: object
    ) -> httpx.AsyncClient:
        app = create_app(make_settings(**settings), router=router)
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=raise_app_exceptions)
        client = httpx.AsyncClient(transport=transport, base_url="http://test")
        clients.append(client)
        return client

    yield build
    for c in clients:
        await c.aclose()
