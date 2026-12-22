"""Echo provider for local UI work. Only available when ``APP_ENV=development``."""

from askbot.providers.base import LLMProvider, LLMResult
from askbot.schemas.chat import ChatMessage


class FakeProvider(LLMProvider):
    name = "fake"

    async def generate(
        self, system: str, messages: list[ChatMessage], *, model: str, timeout: float
    ) -> LLMResult:
        last = messages[-1].content if messages else ""
        return LLMResult(
            text=f"(echo) You said: {last}",
            truncated=False,
            blocked=False,
            provider=self.name,
            model=model,
        )
