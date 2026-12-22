"""Typed, validated application settings loaded from the environment."""

from typing import Any, Literal, NamedTuple

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from askbot.schemas.chat import HISTORY_ITEM_MAX_CHARS

SUPPORTED_PROVIDERS = frozenset({"groq", "gemini", "fake"})


class ChainEntry(NamedTuple):
    """One (provider, model) pair in the fallback chain."""

    provider: str
    model: str

    @property
    def label(self) -> str:
        return f"{self.provider}:{self.model}"


def parse_chain(raw: str) -> tuple[ChainEntry, ...]:
    """Parse ``provider:model,provider:model`` into entries, or raise ``ValueError``."""
    entries: list[ChainEntry] = []
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        provider, sep, model = item.partition(":")
        provider, model = provider.strip().lower(), model.strip()
        if not sep or not model:
            raise ValueError(f"LLM_CHAIN entry {item!r} must look like 'provider:model'")
        if provider not in SUPPORTED_PROVIDERS:
            raise ValueError(
                f"LLM_CHAIN provider {provider!r} is not one of {sorted(SUPPORTED_PROVIDERS)}"
            )
        entries.append(ChainEntry(provider, model))
    if not entries:
        raise ValueError("LLM_CHAIN must contain at least one 'provider:model' entry")
    return tuple(entries)


class Settings(BaseSettings):
    """Application configuration. Every limit lives here; nothing is hard-coded elsewhere."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        populate_by_name=True,
    )

    # App
    # Fails safe: if nothing is set, behave as production (no docs, no fake provider).
    # Vercel sets VERCEL_ENV itself; APP_ENV wins when both are present.
    app_env: Literal["development", "preview", "production"] = Field(
        default="production", validation_alias=AliasChoices("APP_ENV", "VERCEL_ENV")
    )
    log_level: str = "INFO"
    allowed_origins: str = ""

    # Providers
    groq_api_key: SecretStr | None = None
    groq_base_url: str = "https://api.groq.com/openai/v1"
    gemini_api_key: SecretStr | None = None
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    llm_chain: str = "groq:openai/gpt-oss-20b,groq:openai/gpt-oss-120b,gemini:gemini-flash-latest"

    # Generation
    llm_max_tokens: int = Field(default=1024, ge=64, le=8192)
    llm_temperature: float = Field(default=0.5, ge=0.0, le=2.0)
    groq_reasoning_effort: Literal["low", "medium", "high"] = "low"
    gemini_thinking_level: str | None = "low"
    gemini_thinking_budget: int | None = Field(default=None, ge=0)
    # A reply is sent back as history, so it must fit the history item limit.
    reply_max_chars: int = Field(default=1500, ge=100, le=HISTORY_ITEM_MAX_CHARS)
    history_window: int = Field(default=10, ge=0, le=20)
    history_max_chars: int = Field(default=6000, ge=0)
    provider_timeout_seconds: float = Field(default=8.0, gt=0)
    # Below ~3s the router would refuse to start any attempt, so every request would 504.
    request_deadline_seconds: float = Field(default=20.0, ge=3.0)

    # Rate limiting (0 disables)
    rate_limit_per_minute: int = Field(default=6, ge=0)

    # Persistence (optional)
    enable_persistence: bool = False
    supabase_url: str | None = None
    supabase_secret_key: SecretStr | None = None

    @field_validator(
        "groq_api_key",
        "gemini_api_key",
        "gemini_thinking_level",
        "gemini_thinking_budget",
        "supabase_url",
        "supabase_secret_key",
        mode="before",
    )
    @classmethod
    def _blank_to_none(cls, value: Any) -> Any:
        """Treat ``KEY=`` (an empty value) the same as an unset variable."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def _validate_cross_field_rules(self) -> "Settings":
        parse_chain(self.llm_chain)
        if self.request_deadline_seconds < self.provider_timeout_seconds:
            raise ValueError("REQUEST_DEADLINE_SECONDS must be >= PROVIDER_TIMEOUT_SECONDS")
        if self.enable_persistence and not (self.supabase_url and self.supabase_secret_key):
            raise ValueError(
                "ENABLE_PERSISTENCE=true requires SUPABASE_URL and SUPABASE_SECRET_KEY"
            )
        return self

    @property
    def chain(self) -> tuple[ChainEntry, ...]:
        return parse_chain(self.llm_chain)

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def docs_enabled(self) -> bool:
        return self.app_env != "production"

    def api_key_for(self, provider: str) -> SecretStr | None:
        return {"groq": self.groq_api_key, "gemini": self.gemini_api_key}.get(provider)
