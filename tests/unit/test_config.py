import pytest
from pydantic import ValidationError

from askbot.config import Settings, parse_chain
from tests.conftest import make_settings


def test_parse_chain() -> None:
    chain = parse_chain("groq:openai/gpt-oss-20b, gemini:gemini-flash-latest")
    assert [e.label for e in chain] == ["groq:openai/gpt-oss-20b", "gemini:gemini-flash-latest"]


@pytest.mark.parametrize("raw", ["", "groq", "groq:", "openai:gpt-4", ","])
def test_parse_chain_rejects_malformed(raw: str) -> None:
    with pytest.raises(ValueError):
        parse_chain(raw)


def test_blank_env_values_mean_unset() -> None:
    s = make_settings(groq_api_key="", gemini_thinking_budget="", supabase_url="")
    assert s.groq_api_key is None
    assert s.gemini_thinking_budget is None
    assert s.supabase_url is None


def test_secrets_never_leak_in_repr() -> None:
    assert "gsk_supersecret" not in repr(make_settings(groq_api_key="gsk_supersecret"))


def test_persistence_requires_supabase_settings() -> None:
    with pytest.raises(ValidationError):
        make_settings(enable_persistence=True)


def test_deadline_must_cover_provider_timeout() -> None:
    with pytest.raises(ValidationError):
        make_settings(provider_timeout_seconds=30, request_deadline_seconds=10)


def test_invalid_chain_fails_at_startup() -> None:
    with pytest.raises(ValidationError):
        make_settings(llm_chain="nonsense")


def test_cors_and_docs_flags() -> None:
    s = make_settings(allowed_origins="http://a, http://b", app_env="production")
    assert s.cors_origins == ["http://a", "http://b"]
    assert not s.docs_enabled
    assert make_settings().docs_enabled


def test_environment_fails_safe_to_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("VERCEL_ENV", raising=False)
    s = Settings(_env_file=None, llm_chain="groq:a")
    assert s.app_env == "production"
    assert not s.docs_enabled


def test_vercel_env_is_used_but_app_env_wins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setenv("VERCEL_ENV", "preview")
    assert Settings(_env_file=None, llm_chain="groq:a").app_env == "preview"
    monkeypatch.setenv("APP_ENV", "development")
    assert Settings(_env_file=None, llm_chain="groq:a").app_env == "development"


def test_reply_cap_cannot_exceed_history_item_limit() -> None:
    with pytest.raises(ValidationError):
        make_settings(reply_max_chars=5000)
