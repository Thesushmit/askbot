"""Fallback chain with bounded retry, quota awareness and an overall deadline."""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass

from askbot.core.exceptions import (
    LLMBusyError,
    LLMTimeoutError,
    LLMUnavailableError,
    ProviderAuthError,
    ProviderError,
    ProviderRateLimitError,
    ProviderRequestError,
    ProviderServerError,
    ProviderTimeoutError,
)
from askbot.core.logging import log_event
from askbot.providers.base import LLMProvider, LLMResult
from askbot.providers.quota import QuotaCache
from askbot.schemas.chat import ChatMessage

MIN_TIME_TO_TRY = 3.0  # don't start an entry with less than this left
MIN_TIME_TO_RETRY = 4.0  # don't retry a transient failure with less than this left
DEFAULT_QUOTA_COOLDOWN = 60.0
MAX_QUOTA_COOLDOWN = 3600.0


@dataclass(frozen=True)
class RouterEntry:
    provider: LLMProvider
    model: str

    @property
    def key(self) -> str:
        return f"{self.provider.name}:{self.model}"


class ProviderRouter:
    """Walk an ordered chain of (provider, model) entries until one answers."""

    def __init__(
        self,
        chain: Sequence[RouterEntry],
        *,
        provider_timeout: float,
        deadline_seconds: float,
        quota: QuotaCache | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        retry_delay: float = 0.5,
        min_time_to_try: float = MIN_TIME_TO_TRY,
        min_time_to_retry: float = MIN_TIME_TO_RETRY,
    ) -> None:
        if not chain:
            raise ValueError("ProviderRouter needs at least one chain entry")
        self._chain = tuple(chain)
        self._provider_timeout = provider_timeout
        self._deadline_seconds = deadline_seconds
        self._quota = quota or QuotaCache(clock)
        self._clock = clock
        self._sleep = sleep
        self._retry_delay = retry_delay
        self._min_time_to_try = min_time_to_try
        self._min_time_to_retry = min_time_to_retry

    @property
    def labels(self) -> list[str]:
        return [entry.key for entry in self._chain]

    async def aclose(self) -> None:
        for provider in {id(e.provider): e.provider for e in self._chain}.values():
            await provider.aclose()

    async def generate(self, system: str, messages: list[ChatMessage]) -> LLMResult:
        deadline = self._clock() + self._deadline_seconds
        out_of_time = False
        hard_failure = False

        for entry in self._chain:
            if self._quota.is_exhausted(entry.key):
                log_event(logging.INFO, "chain_skip_exhausted", entry=entry.key)
                continue
            if deadline - self._clock() < self._min_time_to_try:
                out_of_time = True
                break
            try:
                return await self._attempt(entry, system, messages, deadline)
            except ProviderRateLimitError as exc:
                cooldown = min(exc.retry_after or DEFAULT_QUOTA_COOLDOWN, MAX_QUOTA_COOLDOWN)
                self._quota.mark_exhausted(entry.key, cooldown)
                self._log_failure(entry, exc, logging.WARNING)
            except ProviderAuthError as exc:
                hard_failure = True
                self._log_failure(entry, exc, logging.CRITICAL)
            except ProviderRequestError as exc:
                hard_failure = True
                self._log_failure(entry, exc, logging.ERROR)
            except ProviderError as exc:  # timeout, 5xx, bad body
                hard_failure = True
                self._log_failure(entry, exc, logging.WARNING)

        if out_of_time:
            raise LLMTimeoutError
        if hard_failure:
            raise LLMUnavailableError
        raise LLMBusyError

    async def _attempt(
        self, entry: RouterEntry, system: str, messages: list[ChatMessage], deadline: float
    ) -> LLMResult:
        """Call one entry, retrying a transient failure at most once."""
        attempt = 0
        while True:
            attempt += 1
            timeout = min(self._provider_timeout, deadline - self._clock())
            try:
                return await self._call(entry, system, messages, timeout)
            except (ProviderTimeoutError, ProviderServerError) as exc:
                if attempt >= 2 or deadline - self._clock() < self._min_time_to_retry:
                    raise
                self._log_failure(entry, exc, logging.INFO, event="chain_retry")
                await self._sleep(self._retry_delay)

    @staticmethod
    async def _call(
        entry: RouterEntry, system: str, messages: list[ChatMessage], timeout: float
    ) -> LLMResult:
        """One provider call with a hard total ceiling.

        httpx timeouts apply per phase (connect/read/...), so a slow provider could otherwise
        overrun the request deadline; ``asyncio.timeout`` bounds the whole call.
        """
        try:
            async with asyncio.timeout(timeout):
                return await entry.provider.generate(
                    system, messages, model=entry.model, timeout=timeout
                )
        except TimeoutError as exc:
            raise ProviderTimeoutError(
                entry.provider.name, entry.model, f"no answer within {timeout:.1f}s"
            ) from exc

    @staticmethod
    def _log_failure(
        entry: RouterEntry, exc: ProviderError, level: int, *, event: str = "chain_fail"
    ) -> None:
        log_event(level, event, entry=entry.key, error=type(exc).__name__, detail=exc.detail)
