import pytest

from askbot.core.exceptions import (
    LLMBusyError,
    LLMTimeoutError,
    LLMUnavailableError,
    ProviderAuthError,
    ProviderError,
    ProviderRateLimitError,
    ProviderRequestError,
    ProviderResponseError,
    ProviderServerError,
    ProviderTimeoutError,
)
from askbot.schemas.chat import ChatMessage
from tests.conftest import FakeClock, ScriptedProvider, make_router, ok

MESSAGES = [ChatMessage(role="user", content="hi")]


async def test_first_entry_answers() -> None:
    a = ScriptedProvider("a", [ok("A", provider="a")])
    b = ScriptedProvider("b", [])
    result = await make_router(a, b).generate("sys", MESSAGES)
    assert result.text == "A"
    assert not b.calls


async def test_5xx_is_retried_once_then_succeeds() -> None:
    a = ScriptedProvider("a", [ProviderServerError("a", "m"), ok("after retry")])
    result = await make_router(a).generate("sys", MESSAGES)
    assert result.text == "after retry"
    assert len(a.calls) == 2


async def test_second_failure_falls_through_to_next_entry() -> None:
    a = ScriptedProvider("a", [ProviderTimeoutError("a", "m"), ProviderTimeoutError("a", "m")])
    b = ScriptedProvider("b", [ok("B")])
    assert (await make_router(a, b).generate("sys", MESSAGES)).text == "B"
    assert len(a.calls) == 2


async def test_429_is_not_retried_and_entry_is_skipped_next_time() -> None:
    a = ScriptedProvider("a", [ProviderRateLimitError("a", "m", retry_after=30)])
    b = ScriptedProvider("b", [ok("B1"), ok("B2")])
    router = make_router(a, b)
    assert (await router.generate("sys", MESSAGES)).text == "B1"
    assert (await router.generate("sys", MESSAGES)).text == "B2"
    assert len(a.calls) == 1


async def test_quota_cooldown_expires() -> None:
    clock = FakeClock()
    a = ScriptedProvider("a", [ProviderRateLimitError("a", "m", retry_after=30), ok("A again")])
    b = ScriptedProvider("b", [ok("B")])
    router = make_router(a, b, clock=clock)
    await router.generate("sys", MESSAGES)
    clock.now += 31
    assert (await router.generate("sys", MESSAGES)).text == "A again"


@pytest.mark.parametrize(
    "error",
    [
        ProviderRequestError("a", "m"),
        ProviderAuthError("a", "m"),
        ProviderResponseError("a", "m"),
    ],
)
async def test_non_transient_errors_fall_through_without_retry(error: ProviderError) -> None:
    a = ScriptedProvider("a", [error])
    b = ScriptedProvider("b", [ok("B")])
    assert (await make_router(a, b).generate("sys", MESSAGES)).text == "B"
    assert len(a.calls) == 1


async def test_all_rate_limited_is_busy() -> None:
    a = ScriptedProvider("a", [ProviderRateLimitError("a", "m")])
    b = ScriptedProvider("b", [ProviderRateLimitError("b", "m")])
    with pytest.raises(LLMBusyError):
        await make_router(a, b).generate("sys", MESSAGES)


async def test_everything_exhausted_by_cache_is_busy() -> None:
    a = ScriptedProvider("a", [ProviderRateLimitError("a", "m")])
    router = make_router(a)
    with pytest.raises(LLMBusyError):
        await router.generate("sys", MESSAGES)
    with pytest.raises(LLMBusyError):
        await router.generate("sys", MESSAGES)  # served from the quota cache
    assert len(a.calls) == 1


async def test_mixed_failures_are_unavailable() -> None:
    a = ScriptedProvider("a", [ProviderRateLimitError("a", "m")])
    b = ScriptedProvider("b", [ProviderAuthError("b", "m")])
    with pytest.raises(LLMUnavailableError):
        await make_router(a, b).generate("sys", MESSAGES)


async def test_deadline_mid_chain_is_timeout() -> None:
    clock = FakeClock()

    def slow() -> None:
        clock.now += 8

    a = ScriptedProvider("a", [ProviderTimeoutError("a", "m")] * 2, on_call=slow)
    b = ScriptedProvider("b", [ok("never")])
    with pytest.raises(LLMTimeoutError):
        await make_router(a, b, clock=clock, deadline=10).generate("sys", MESSAGES)
    assert not b.calls


async def test_per_call_timeout_is_capped_by_time_left() -> None:
    a = ScriptedProvider("a", [ok("A")])
    await make_router(a, deadline=5, timeout=8).generate("sys", MESSAGES)
    assert a.calls[0][3] == 5


def test_empty_chain_is_rejected() -> None:
    with pytest.raises(ValueError):
        make_router()
