"""Optional chat persistence. A no-op implementation is used when it is disabled."""

from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import UUID

import httpx
from pydantic import SecretStr

from askbot.core.exceptions import PersistenceError

_TIMEOUT_SECONDS = 3.0


class ChatRepository(Protocol):
    async def save_turn(
        self, *, session_id: UUID, user_message: str, reply: str, provider: str, model: str
    ) -> None: ...

    async def delete_session(self, session_id: UUID) -> None: ...

    async def aclose(self) -> None: ...


class NoopChatRepository:
    """Used when ``ENABLE_PERSISTENCE=false``. All operations succeed and do nothing."""

    async def save_turn(
        self, *, session_id: UUID, user_message: str, reply: str, provider: str, model: str
    ) -> None:
        return None

    async def delete_session(self, session_id: UUID) -> None:
        return None

    async def aclose(self) -> None:
        return None


class SupabaseChatRepository:
    """Talks to Supabase's REST API with a server-side secret key."""

    def __init__(self, url: str, secret_key: SecretStr) -> None:
        self._endpoint = f"{url.rstrip('/')}/rest/v1/messages"
        self._headers = {
            "apikey": secret_key.get_secret_value(),
            "Content-Type": "application/json",
            "Prefer": "return=minimal",
        }
        self._client: httpx.AsyncClient | None = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=_TIMEOUT_SECONDS)
        return self._client

    async def _send(self, method: str, **kwargs: object) -> None:
        try:
            response = await self._get_client().request(
                method,
                self._endpoint,
                headers=self._headers,
                **kwargs,  # type: ignore[arg-type]
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise PersistenceError(type(exc).__name__) from exc

    async def save_turn(
        self, *, session_id: UUID, user_message: str, reply: str, provider: str, model: str
    ) -> None:
        # Explicit, ordered timestamps: both rows would otherwise share one now().
        now = datetime.now(UTC)
        rows = [
            {
                "session_id": str(session_id),
                "role": "user",
                "content": user_message,
                "created_at": now.isoformat(),
            },
            {
                "session_id": str(session_id),
                "role": "assistant",
                "content": reply,
                "provider": provider,
                "model": model,
                "created_at": (now + timedelta(milliseconds=1)).isoformat(),
            },
        ]
        await self._send("POST", json=rows)

    async def delete_session(self, session_id: UUID) -> None:
        await self._send("DELETE", params={"session_id": f"eq.{session_id}"})

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None
