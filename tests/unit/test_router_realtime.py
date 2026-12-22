"""Real-clock tests: a hung provider must not outlive the router's deadline."""

import asyncio
import time

import pytest

from askbot.core.exceptions import LLMTimeoutError, LLMUnavailableError
from askbot.providers.base import LLMProvider, LLMResult
from askbot.providers.router import ProviderRouter, RouterEntry
from askbot.schemas.chat import ChatMessage

MESSAGES = [ChatMessage(role="user", content="hi")]


class HangingProvider(LLMProvider):
    def __init__(self, name: str) -> None:
        self.name = name
        self.calls = 0

    async def generate(
        self, system: str, messages: list[ChatMessage], *, model: str, timeout: float
    ) -> LLMResult:
        self.calls += 1
        await asyncio.sleep(30)  # ignores `timeout`, like a stalled connection
        raise AssertionError("unreachable")


async def test_hung_provider_is_cut_off_at_the_timeout() -> None:
    hung = HangingProvider("a")
    router = ProviderRouter(
        [RouterEntry(hung, "m")],
        provider_timeout=0.2,
        deadline_seconds=1.0,
        min_time_to_try=0.1,
    )
    started = time.monotonic()
    with pytest.raises(LLMUnavailableError):
        await router.generate("sys", MESSAGES)
    assert time.monotonic() - started < 2
    assert hung.calls == 1


async def test_deadline_yields_504_before_the_next_entry_starts() -> None:
    first, second = HangingProvider("a"), HangingProvider("b")
    router = ProviderRouter(
        [RouterEntry(first, "m"), RouterEntry(second, "m")],
        provider_timeout=0.3,
        deadline_seconds=0.5,
        min_time_to_try=0.3,
    )
    started = time.monotonic()
    with pytest.raises(LLMTimeoutError):
        await router.generate("sys", MESSAGES)
    assert time.monotonic() - started < 2
    assert second.calls == 0
