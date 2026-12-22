"""Health check. Never calls an LLM, so it uses no quota."""

from typing import Annotated

from fastapi import APIRouter, Depends

from askbot import __version__
from askbot.config import Settings
from askbot.dependencies import get_router, get_settings
from askbot.providers.router import ProviderRouter

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
async def health(
    settings: Annotated[Settings, Depends(get_settings)],
    llm_router: Annotated[ProviderRouter, Depends(get_router)],
) -> dict[str, object]:
    return {
        "status": "ok",
        "version": __version__,
        "persistence": settings.enable_persistence,
        "chain": llm_router.labels,
    }
