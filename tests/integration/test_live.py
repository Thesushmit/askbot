"""Smoke test against the real provider chain. Run on demand: pytest -m live."""

import httpx
import pytest

from askbot.config import Settings
from askbot.main import create_app

pytestmark = pytest.mark.live


async def test_real_chain_answers_briefly(monkeypatch: pytest.MonkeyPatch) -> None:
    # conftest points the suite at the echo provider; undo that so .env decides the chain.
    monkeypatch.delenv("LLM_CHAIN", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    settings = Settings()
    if not (settings.groq_api_key or settings.gemini_api_key):
        pytest.skip("no GROQ_API_KEY / GEMINI_API_KEY configured")
    app = create_app(settings)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test", timeout=30
    ) as client:
        r = await client.post("/api/chat", json={"message": "What is an API?"})
    assert r.status_code == 200
    assert r.json()["provider"] != "fake"
    reply = r.json()["reply"]
    assert reply.strip()
    assert len(reply) <= settings.reply_max_chars
