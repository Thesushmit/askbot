import json
from uuid import uuid4

import httpx
import respx
from pydantic import SecretStr

from askbot.main import create_app
from askbot.repositories.chat_repository import SupabaseChatRepository
from tests.conftest import ScriptedProvider, make_router, make_settings, ok

URL = "https://proj.supabase.test"
ENDPOINT = f"{URL}/rest/v1/messages"


def make_repo() -> SupabaseChatRepository:
    return SupabaseChatRepository(URL, SecretStr("sb_secret_x"))


def persistent_client(*providers: ScriptedProvider) -> httpx.AsyncClient:
    settings = make_settings(
        enable_persistence=True, supabase_url=URL, supabase_secret_key="sb_secret_x"
    )
    app = create_app(settings, router=make_router(*providers))
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")


@respx.mock
async def test_save_turn_posts_two_ordered_rows() -> None:
    route = respx.post(ENDPOINT).respond(201)
    repo = make_repo()
    sid = uuid4()
    await repo.save_turn(session_id=sid, user_message="q", reply="a", provider="groq", model="m")
    request = route.calls[0].request
    rows = json.loads(request.content)
    assert request.headers["apikey"] == "sb_secret_x"
    assert "authorization" not in request.headers
    assert [r["role"] for r in rows] == ["user", "assistant"]
    assert rows[0]["created_at"] < rows[1]["created_at"]
    assert {r["session_id"] for r in rows} == {str(sid)}
    await repo.aclose()


@respx.mock
async def test_delete_session_filters_by_id() -> None:
    sid = uuid4()
    route = respx.delete(ENDPOINT).respond(204)
    repo = make_repo()
    await repo.delete_session(sid)
    assert route.calls[0].request.url.params["session_id"] == f"eq.{sid}"
    await repo.aclose()


@respx.mock
async def test_chat_is_saved_when_enabled() -> None:
    route = respx.post(ENDPOINT).respond(201)
    async with persistent_client(ScriptedProvider("g", [ok("fine")])) as client:
        r = await client.post("/api/chat", json={"message": "hi", "session_id": str(uuid4())})
    assert r.status_code == 200
    assert route.call_count == 1


@respx.mock
async def test_supabase_down_does_not_fail_chat() -> None:
    respx.post(ENDPOINT).mock(side_effect=httpx.ConnectError("down"))
    async with persistent_client(ScriptedProvider("g", [ok("fine")])) as client:
        r = await client.post("/api/chat", json={"message": "hi", "session_id": str(uuid4())})
    assert r.status_code == 200
    assert r.json()["reply"] == "fine"


@respx.mock
async def test_delete_endpoint_swallows_storage_errors() -> None:
    respx.delete(ENDPOINT).respond(500)
    async with persistent_client(ScriptedProvider("g", [])) as client:
        assert (await client.delete(f"/api/chat/{uuid4()}")).status_code == 204
