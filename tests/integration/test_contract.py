"""Every response, success or error, must match its documented schema."""

from collections.abc import Callable

import httpx

from askbot.core.exceptions import ProviderRateLimitError
from askbot.schemas.chat import ChatResponse, ErrorResponse
from tests.conftest import ScriptedProvider, make_router, ok

Factory = Callable[..., httpx.AsyncClient]


async def test_success_matches_chat_response(client_factory: Factory) -> None:
    client = client_factory(make_router(ScriptedProvider("g", [ok()])))
    r = await client.post("/api/chat", json={"message": "hi"})
    ChatResponse.model_validate(r.json())


async def test_every_error_matches_error_response(client_factory: Factory) -> None:
    client = client_factory(
        make_router(ScriptedProvider("g", [ProviderRateLimitError("g", "m")])),
        rate_limit_per_minute=3,
    )
    responses = [
        await client.post("/api/chat", json={"message": ""}),  # 422
        await client.post("/api/chat", json={"message": "hi"}),  # 503 busy
        await client.post("/api/chat", json={"message": "hi"}),  # 503 busy (cached)
        await client.post("/api/chat", json={"message": "hi"}),  # 429
        await client.get("/api/missing"),  # 404
    ]
    assert [r.status_code for r in responses] == [422, 503, 503, 429, 404]
    for r in responses:
        ErrorResponse.model_validate(r.json())
        assert r.json()["error"]["request_id"] == r.headers["X-Request-ID"]
