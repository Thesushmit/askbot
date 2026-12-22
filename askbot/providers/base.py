"""Provider interface and shared HTTP plumbing."""

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import httpx

from askbot.core.exceptions import (
    ProviderAuthError,
    ProviderRateLimitError,
    ProviderRequestError,
    ProviderResponseError,
    ProviderServerError,
    ProviderTimeoutError,
)
from askbot.core.logging import log_event
from askbot.schemas.chat import ChatMessage

_DETAIL_MAX_CHARS = 300


@dataclass(frozen=True)
class LLMResult:
    """A provider reply, normalised across vendors."""

    text: str
    truncated: bool  # stopped at the token limit
    blocked: bool  # provider safety filter
    provider: str
    model: str


class LLMProvider(ABC):
    """Strategy interface: routes and services never know which vendor answered."""

    name: str

    @abstractmethod
    async def generate(
        self, system: str, messages: list[ChatMessage], *, model: str, timeout: float
    ) -> LLMResult:
        """Return a reply or raise a ``ProviderError`` subclass."""

    async def aclose(self) -> None:  # noqa: B027 - optional hook, intentionally not abstract
        """Release network resources."""


class HttpProvider(LLMProvider):
    """Base for providers that speak HTTP via a lazily created, reused ``httpx`` client."""

    def __init__(self) -> None:
        self._client: httpx.AsyncClient | None = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient()
        return self._client

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _post(
        self, url: str, *, model: str, timeout: float, headers: dict[str, str], json: object
    ) -> httpx.Response:
        """POST and translate transport failures and error statuses into ``ProviderError``s."""
        try:
            response = await self._get_client().post(
                url, headers=headers, json=json, timeout=timeout
            )
        except httpx.HTTPError as exc:
            raise ProviderTimeoutError(self.name, model, type(exc).__name__) from exc
        raise_for_status(response, provider=self.name, model=model)
        return response

    def _json(self, response: httpx.Response, model: str) -> Any:
        try:
            return response.json()
        except ValueError as exc:
            raise ProviderResponseError(self.name, model, "body is not JSON") from exc


def _parse_retry_after(response: httpx.Response) -> float | None:
    try:
        return float(response.headers["retry-after"])
    except (KeyError, ValueError):
        return None


def raise_for_status(response: httpx.Response, *, provider: str, model: str) -> None:
    """Translate an HTTP error status into our provider exception hierarchy."""
    code = response.status_code
    if code < 400:
        return
    detail = f"HTTP {code}: {response.text[:_DETAIL_MAX_CHARS]}"
    if code == 429:
        raise ProviderRateLimitError(
            provider, model, detail, retry_after=_parse_retry_after(response)
        )
    if code >= 500:
        raise ProviderServerError(provider, model, detail)
    if code in (401, 403):
        raise ProviderAuthError(provider, model, detail)
    raise ProviderRequestError(provider, model, detail)


def log_quota_headers(response: httpx.Response, provider: str, model: str) -> None:
    """Log Groq-style remaining-quota headers so a nearly exhausted model is easy to spot."""
    remaining = response.headers.get("x-ratelimit-remaining-requests")
    if remaining is not None:
        log_event(
            logging.INFO,
            "quota_remaining",
            provider=provider,
            model=model,
            remaining_requests=remaining,
        )
