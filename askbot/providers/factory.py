"""Build the provider router from settings."""

import logging

from askbot.config import Settings
from askbot.core.exceptions import ConfigError
from askbot.core.logging import log_event
from askbot.providers.base import LLMProvider
from askbot.providers.fake import FakeProvider
from askbot.providers.gemini import GeminiProvider
from askbot.providers.openai_compatible import OpenAICompatibleProvider
from askbot.providers.router import ProviderRouter, RouterEntry


def _build_provider(name: str, settings: Settings) -> LLMProvider | None:
    """Return a provider, or ``None`` if it is unusable (missing key / not allowed here)."""
    if name == "fake":
        return FakeProvider() if settings.app_env == "development" else None
    key = settings.api_key_for(name)
    if key is None:
        return None
    if name == "groq":
        return OpenAICompatibleProvider(
            name="groq",
            api_key=key,
            base_url=settings.groq_base_url,
            max_tokens=settings.llm_max_tokens,
            temperature=settings.llm_temperature,
            reasoning_effort=settings.groq_reasoning_effort,
        )
    return GeminiProvider(
        api_key=key,
        base_url=settings.gemini_base_url,
        max_tokens=settings.llm_max_tokens,
        temperature=settings.llm_temperature,
        thinking_level=settings.gemini_thinking_level,
        thinking_budget=settings.gemini_thinking_budget,
    )


def build_router(settings: Settings) -> ProviderRouter:
    """Create the router, skipping unusable entries; fail fast if none remain."""
    providers: dict[str, LLMProvider | None] = {}
    entries: list[RouterEntry] = []
    for item in settings.chain:
        if item.provider not in providers:
            providers[item.provider] = _build_provider(item.provider, settings)
        provider = providers[item.provider]
        if provider is None:
            log_event(logging.WARNING, "chain_entry_skipped", entry=item.label)
            continue
        entries.append(RouterEntry(provider, item.model))
    if not entries:
        raise ConfigError(
            "No usable entry in LLM_CHAIN: set GROQ_API_KEY and/or GEMINI_API_KEY "
            "(the 'fake' provider only works with APP_ENV=development)."
        )
    return ProviderRouter(
        entries,
        provider_timeout=settings.provider_timeout_seconds,
        deadline_seconds=settings.request_deadline_seconds,
    )
