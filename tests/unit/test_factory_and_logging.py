import json
import logging

import pytest

from askbot.core.exceptions import ConfigError
from askbot.core.logging import JsonFormatter, request_id_var
from askbot.providers.factory import build_router
from askbot.providers.fake import FakeProvider
from askbot.schemas.chat import ChatMessage
from tests.conftest import make_settings


def test_entries_without_keys_are_skipped() -> None:
    s = make_settings(llm_chain="groq:a,gemini:b", gemini_api_key="k")
    assert build_router(s).labels == ["gemini:b"]


def test_no_usable_entry_fails_fast() -> None:
    with pytest.raises(ConfigError):
        build_router(make_settings(llm_chain="groq:a"))


def test_fake_provider_is_development_only() -> None:
    assert build_router(make_settings(llm_chain="fake:echo")).labels == ["fake:echo"]
    with pytest.raises(ConfigError):
        build_router(make_settings(llm_chain="fake:echo", app_env="production"))


def test_one_provider_instance_is_shared_across_models() -> None:
    router = build_router(make_settings(llm_chain="groq:a,groq:b", groq_api_key="k"))
    assert router._chain[0].provider is router._chain[1].provider


async def test_fake_provider_echoes() -> None:
    msgs = [ChatMessage(role="user", content="yo")]
    result = await FakeProvider().generate("s", msgs, model="echo", timeout=1)
    assert "yo" in result.text
    assert result.provider == "fake"


def test_json_formatter_includes_request_id_and_fields() -> None:
    token = request_id_var.set("req_abc")
    try:
        record = logging.LogRecord("askbot", logging.INFO, "f", 1, "evt", None, None)
        record.fields = {"status": 200}  # type: ignore[attr-defined]
        payload = json.loads(JsonFormatter().format(record))
    finally:
        request_id_var.reset(token)
    assert payload["event"] == "evt"
    assert payload["request_id"] == "req_abc"
    assert payload["status"] == 200
