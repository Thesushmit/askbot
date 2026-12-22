"""Adapter for the Google Gemini ``generateContent`` API."""

from typing import Any

from pydantic import SecretStr

from askbot.core.exceptions import ProviderResponseError
from askbot.providers.base import HttpProvider, LLMResult
from askbot.schemas.chat import ChatMessage

_BLOCKED_FINISH_REASONS = frozenset(
    {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION", "IMAGE_SAFETY"}
)


class GeminiProvider(HttpProvider):
    name = "gemini"

    def __init__(
        self,
        *,
        api_key: SecretStr,
        base_url: str,
        max_tokens: int,
        temperature: float,
        thinking_level: str | None = None,
        thinking_budget: int | None = None,
    ) -> None:
        super().__init__()
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._max_tokens = max_tokens
        self._temperature = temperature
        self._thinking_level = thinking_level
        self._thinking_budget = thinking_budget

    def _generation_config(self) -> dict[str, Any]:
        config: dict[str, Any] = {
            "maxOutputTokens": self._max_tokens,
            "temperature": self._temperature,
        }
        # A budget (2.5 models) takes precedence over a level (3.x models).
        if self._thinking_budget is not None:
            config["thinkingConfig"] = {"thinkingBudget": self._thinking_budget}
        elif self._thinking_level:
            config["thinkingConfig"] = {"thinkingLevel": self._thinking_level}
        return config

    def _payload(self, system: str, messages: list[ChatMessage]) -> dict[str, Any]:
        return {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [
                {
                    "role": "model" if m.role == "assistant" else "user",
                    "parts": [{"text": m.content}],
                }
                for m in messages
            ],
            "generationConfig": self._generation_config(),
        }

    async def generate(
        self, system: str, messages: list[ChatMessage], *, model: str, timeout: float
    ) -> LLMResult:
        response = await self._post(
            f"{self._base_url}/models/{model}:generateContent",
            model=model,
            timeout=timeout,
            # Header, not query string: keeps the key out of URLs and access logs.
            headers={"x-goog-api-key": self._api_key.get_secret_value()},
            json=self._payload(system, messages),
        )
        return self._parse(self._json(response, model), model)

    def _parse(self, data: Any, model: str) -> LLMResult:
        if not isinstance(data, dict):
            raise ProviderResponseError(self.name, model, "body is not an object")
        feedback = data.get("promptFeedback")
        prompt_blocked = isinstance(feedback, dict) and bool(feedback.get("blockReason"))
        candidates = data.get("candidates")
        candidate = candidates[0] if isinstance(candidates, list) and candidates else None
        if not isinstance(candidate, dict):
            if prompt_blocked:
                return LLMResult("", truncated=False, blocked=True, provider=self.name, model=model)
            raise ProviderResponseError(self.name, model, "missing candidates")

        finish = candidate.get("finishReason")
        content = candidate.get("content")
        parts = content.get("parts") if isinstance(content, dict) else None
        text = "".join(
            part["text"]
            for part in (parts if isinstance(parts, list) else [])
            if isinstance(part, dict)
            and isinstance(part.get("text"), str)
            and not part.get("thought")
        )
        return LLMResult(
            text=text,
            truncated=finish == "MAX_TOKENS",
            blocked=prompt_blocked or finish in _BLOCKED_FINISH_REASONS,
            provider=self.name,
            model=model,
        )
