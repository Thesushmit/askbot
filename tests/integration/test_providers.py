import json
from collections.abc import AsyncIterator

import httpx
import pytest
import respx
from pydantic import SecretStr

from askbot.core.exceptions import (
    ProviderAuthError,
    ProviderError,
    ProviderRateLimitError,
    ProviderRequestError,
    ProviderResponseError,
    ProviderServerError,
    ProviderTimeoutError,
)
from askbot.providers.gemini import GeminiProvider
from askbot.providers.openai_compatible import OpenAICompatibleProvider
from askbot.schemas.chat import ChatMessage

MSGS = [
    ChatMessage(role="user", content="hi"),
    ChatMessage(role="assistant", content="hello"),
    ChatMessage(role="user", content="what's up"),
]
GROQ_URL = "https://groq.test/v1/chat/completions"
GEMINI_URL = "https://gemini.test/v1beta/models/g-flash:generateContent"


@pytest.fixture
async def groq() -> AsyncIterator[OpenAICompatibleProvider]:
    provider = OpenAICompatibleProvider(
        name="groq",
        api_key=SecretStr("gsk_x"),
        base_url="https://groq.test/v1/",
        max_tokens=1024,
        temperature=0.5,
        reasoning_effort="low",
    )
    yield provider
    await provider.aclose()


@pytest.fixture
async def gemini() -> AsyncIterator[GeminiProvider]:
    provider = GeminiProvider(
        api_key=SecretStr("gk_x"),
        base_url="https://gemini.test/v1beta",
        max_tokens=1024,
        temperature=0.5,
        thinking_level="minimal",
    )
    yield provider
    await provider.aclose()


@respx.mock
async def test_groq_request_format(groq: OpenAICompatibleProvider) -> None:
    choice = {"message": {"content": "yo", "reasoning": "hidden"}, "finish_reason": "stop"}
    route = respx.post(GROQ_URL).respond(
        json={"choices": [choice]}, headers={"x-ratelimit-remaining-requests": "42"}
    )
    result = await groq.generate("SYS", MSGS, model="openai/gpt-oss-20b", timeout=5)
    assert (result.text, result.truncated, result.blocked) == ("yo", False, False)
    request = route.calls[0].request
    body = json.loads(request.content)
    assert request.headers["authorization"] == "Bearer gsk_x"
    assert body["messages"][0] == {"role": "system", "content": "SYS"}
    assert [m["role"] for m in body["messages"]] == ["system", "user", "assistant", "user"]
    assert body["reasoning_effort"] == "low"
    assert body["include_reasoning"] is False
    assert body["max_completion_tokens"] == 1024


@respx.mock
async def test_groq_reasoning_params_only_for_reasoning_models(
    groq: OpenAICompatibleProvider,
) -> None:
    route = respx.post(GROQ_URL).respond(json={"choices": [{"message": {"content": "x"}}]})
    await groq.generate("S", MSGS, model="some/other-model", timeout=5)
    body = json.loads(route.calls[0].request.content)
    assert "reasoning_effort" not in body
    assert "include_reasoning" not in body


@respx.mock
async def test_groq_length_finish_is_truncated(groq: OpenAICompatibleProvider) -> None:
    choice = {"message": {"content": "cut"}, "finish_reason": "length"}
    respx.post(GROQ_URL).respond(json={"choices": [choice]})
    assert (await groq.generate("S", MSGS, model="m", timeout=5)).truncated


@respx.mock
@pytest.mark.parametrize(
    ("status", "exc"),
    [
        (429, ProviderRateLimitError),
        (500, ProviderServerError),
        (503, ProviderServerError),
        (401, ProviderAuthError),
        (403, ProviderAuthError),
        (400, ProviderRequestError),
        (404, ProviderRequestError),
    ],
)
async def test_http_status_mapping(
    groq: OpenAICompatibleProvider, status: int, exc: type[ProviderError]
) -> None:
    respx.post(GROQ_URL).respond(status, text="provider error body")
    with pytest.raises(exc):
        await groq.generate("S", MSGS, model="m", timeout=5)


@respx.mock
async def test_429_retry_after_is_parsed(groq: OpenAICompatibleProvider) -> None:
    respx.post(GROQ_URL).respond(429, headers={"retry-after": "17"})
    with pytest.raises(ProviderRateLimitError) as info:
        await groq.generate("S", MSGS, model="m", timeout=5)
    assert info.value.retry_after == 17


@respx.mock
async def test_network_failure_is_timeout_error(groq: OpenAICompatibleProvider) -> None:
    respx.post(GROQ_URL).mock(side_effect=httpx.ConnectError("boom"))
    with pytest.raises(ProviderTimeoutError):
        await groq.generate("S", MSGS, model="m", timeout=5)


@respx.mock
@pytest.mark.parametrize("payload", [{}, {"choices": []}, {"choices": ["x"]}, []])
async def test_unexpected_body_is_response_error(
    groq: OpenAICompatibleProvider, payload: object
) -> None:
    respx.post(GROQ_URL).respond(json=payload)
    with pytest.raises(ProviderResponseError):
        await groq.generate("S", MSGS, model="m", timeout=5)


@respx.mock
async def test_non_json_body_is_response_error(groq: OpenAICompatibleProvider) -> None:
    respx.post(GROQ_URL).respond(text="<html>oops</html>")
    with pytest.raises(ProviderResponseError):
        await groq.generate("S", MSGS, model="m", timeout=5)


@respx.mock
async def test_gemini_request_format(gemini: GeminiProvider) -> None:
    candidate = {"content": {"parts": [{"text": "hey "}, {"text": "you"}]}, "finishReason": "STOP"}
    route = respx.post(GEMINI_URL).respond(json={"candidates": [candidate]})
    result = await gemini.generate("SYS", MSGS, model="g-flash", timeout=5)
    assert result.text == "hey you"
    assert not result.truncated
    assert not result.blocked
    request = route.calls[0].request
    body = json.loads(request.content)
    assert request.headers["x-goog-api-key"] == "gk_x"
    assert "gk_x" not in str(request.url)
    assert body["systemInstruction"]["parts"][0]["text"] == "SYS"
    assert [c["role"] for c in body["contents"]] == ["user", "model", "user"]
    assert body["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "minimal"}


@respx.mock
async def test_gemini_thinking_budget_takes_precedence() -> None:
    provider = GeminiProvider(
        api_key=SecretStr("k"),
        base_url="https://gemini.test/v1beta",
        max_tokens=10,
        temperature=0.1,
        thinking_level="minimal",
        thinking_budget=0,
    )
    candidate = {"content": {"parts": [{"text": "x"}]}}
    route = respx.post(GEMINI_URL).respond(json={"candidates": [candidate]})
    await provider.generate("S", MSGS, model="g-flash", timeout=5)
    config = json.loads(route.calls[0].request.content)["generationConfig"]
    assert config["thinkingConfig"] == {"thinkingBudget": 0}
    await provider.aclose()


@respx.mock
async def test_gemini_max_tokens_without_content_does_not_crash(gemini: GeminiProvider) -> None:
    respx.post(GEMINI_URL).respond(json={"candidates": [{"finishReason": "MAX_TOKENS"}]})
    result = await gemini.generate("S", MSGS, model="g-flash", timeout=5)
    assert result.text == ""
    assert result.truncated


@respx.mock
@pytest.mark.parametrize(
    "payload",
    [
        {"candidates": [{"finishReason": "SAFETY"}]},
        {"promptFeedback": {"blockReason": "SAFETY"}},
    ],
)
async def test_gemini_safety_block(gemini: GeminiProvider, payload: dict[str, object]) -> None:
    respx.post(GEMINI_URL).respond(json=payload)
    assert (await gemini.generate("S", MSGS, model="g-flash", timeout=5)).blocked


@respx.mock
async def test_gemini_empty_body_is_response_error(gemini: GeminiProvider) -> None:
    respx.post(GEMINI_URL).respond(json={})
    with pytest.raises(ProviderResponseError):
        await gemini.generate("S", MSGS, model="g-flash", timeout=5)
