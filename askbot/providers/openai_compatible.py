"""Adapter for OpenAI-compatible chat-completions APIs (Groq today)."""

from typing import Any

from pydantic import SecretStr

from askbot.core.exceptions import ProviderResponseError
from askbot.providers.base import HttpProvider, LLMResult, log_quota_headers
from askbot.schemas.chat import ChatMessage

_REASONING_MODEL_PREFIX = "openai/gpt-oss"


class OpenAICompatibleProvider(HttpProvider):
    """``POST {base_url}/chat/completions``. Works for any OpenAI-compatible free API."""

    def __init__(
        self,
        *,
        name: str,
        api_key: SecretStr,
        base_url: str,
        max_tokens: int,
        temperature: float,
        reasoning_effort: str | None = None,
    ) -> None:
        super().__init__()
        self.name = name
        self._api_key = api_key
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._max_tokens = max_tokens
        self._temperature = temperature
        self._reasoning_effort = reasoning_effort

    def _payload(self, system: str, messages: list[ChatMessage], model: str) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                *({"role": m.role, "content": m.content} for m in messages),
            ],
            "max_completion_tokens": self._max_tokens,
            "temperature": self._temperature,
        }
        if self._reasoning_effort and model.startswith(_REASONING_MODEL_PREFIX):
            payload["reasoning_effort"] = self._reasoning_effort
            payload["include_reasoning"] = False
        return payload

    async def generate(
        self, system: str, messages: list[ChatMessage], *, model: str, timeout: float
    ) -> LLMResult:
        response = await self._post(
            self._url,
            model=model,
            timeout=timeout,
            headers={"Authorization": f"Bearer {self._api_key.get_secret_value()}"},
            json=self._payload(system, messages, model),
        )
        log_quota_headers(response, self.name, model)
        return self._parse(self._json(response, model), model)

    def _parse(self, data: Any, model: str) -> LLMResult:
        choices = data.get("choices") if isinstance(data, dict) else None
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise ProviderResponseError(self.name, model, "missing choices")
        choice = choices[0]
        message = choice.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        finish = choice.get("finish_reason")
        return LLMResult(
            text=content if isinstance(content, str) else "",
            truncated=finish == "length",
            blocked=finish == "content_filter",
            provider=self.name,
            model=model,
        )
