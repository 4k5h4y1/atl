"""
Provider management API.

GET  /api/v1/providers                     — list all providers with status
POST /api/v1/providers/active              — switch active provider + model
GET  /api/v1/providers/health              — run health check on all providers
GET  /api/v1/providers/{provider_id}/health — health check for one provider
POST /api/v1/providers/{provider_id}/config — update API key / base URL
"""
from __future__ import annotations

from typing import Any, Optional

import structlog
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from atl.auth import require_api_key
from atl.llm.provider_registry import get_registry

logger = structlog.get_logger(__name__)

router = APIRouter(
    prefix="/api/v1/providers",
    tags=["providers"],
    dependencies=[Depends(require_api_key)],
)


# ---------------------------------------------------------------------------
# Response schemas
# ---------------------------------------------------------------------------

class ModelInfo(BaseModel):
    id: str
    name: str
    context_window: int
    is_free: bool
    notes: str


class ProviderStatusResponse(BaseModel):
    provider_id: str
    display_name: str
    models: list[ModelInfo]
    requires_api_key: bool
    is_local: bool
    is_free: bool
    status: str
    status_message: str
    setup_instructions: str
    is_active: bool = False
    active_model: Optional[str] = None


class SetActiveRequest(BaseModel):
    provider_id: str
    model: str


class ConfigUpdateRequest(BaseModel):
    api_key: Optional[str] = None
    base_url: Optional[str] = None


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("", response_model=list[ProviderStatusResponse])
async def list_providers() -> Any:
    """List all registered providers with their status and available models."""
    registry = get_registry()
    providers = registry.list_providers()
    active_id = registry._active_provider_id
    active_model = registry.get_active_model()

    result = []
    for info in providers:
        result.append(ProviderStatusResponse(
            provider_id=info.provider_id,
            display_name=info.display_name,
            models=[
                ModelInfo(
                    id=m.id, name=m.name,
                    context_window=m.context_window,
                    is_free=m.is_free, notes=m.notes,
                )
                for m in info.models
            ],
            requires_api_key=info.requires_api_key,
            is_local=info.is_local,
            is_free=info.is_free,
            status=info.status,
            status_message=info.status_message,
            setup_instructions=info.setup_instructions,
            is_active=(info.provider_id == active_id),
            active_model=active_model if info.provider_id == active_id else None,
        ))
    return result


@router.post("/active")
async def set_active_provider(payload: SetActiveRequest) -> Any:
    """Switch the active LLM provider and model."""
    registry = get_registry()
    try:
        registry.set_active(payload.provider_id, payload.model)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    logger.info(
        "providers.switched",
        provider=payload.provider_id,
        model=payload.model,
    )
    return {
        "active_provider": payload.provider_id,
        "active_model": payload.model,
        "message": f"Switched to {payload.provider_id} / {payload.model}",
    }


@router.get("/health")
async def health_check_all() -> Any:
    """Run health checks on all registered providers."""
    registry = get_registry()
    results = await registry.health_check_all()
    return {
        pid: {"status": status, "message": msg}
        for pid, (status, msg) in results.items()
    }


@router.get("/{provider_id}/health")
async def health_check_one(provider_id: str) -> Any:
    """Run health check on a single provider."""
    registry = get_registry()
    provider = registry.get_provider(provider_id)
    if provider is None:
        raise HTTPException(status_code=404, detail=f"Provider '{provider_id}' not found")
    status, msg = await provider.health_check()
    return {"provider_id": provider_id, "status": status, "message": msg}


@router.post("/{provider_id}/config")
async def update_provider_config(provider_id: str, payload: ConfigUpdateRequest) -> Any:
    """
    Update a provider's API key or base URL.

    Writes to the .env file so the key persists across restarts.
    Returns masked key (last 4 chars visible).
    """
    if provider_id not in {"anthropic", "google", "groq", "openrouter", "ollama"}:
        raise HTTPException(status_code=404, detail=f"Provider '{provider_id}' not found")

    # Map provider → env var name
    key_map = {
        "anthropic": "ANTHROPIC_API_KEY",
        "google": "GOOGLE_API_KEY",
        "groq": "GROQ_API_KEY",
        "openrouter": "OPENROUTER_API_KEY",
    }
    url_map = {"ollama": "OLLAMA_BASE_URL"}

    updates: dict[str, str] = {}
    if payload.api_key and provider_id in key_map:
        updates[key_map[provider_id]] = payload.api_key
    if payload.base_url and provider_id in url_map:
        updates[url_map[provider_id]] = payload.base_url

    if not updates:
        raise HTTPException(status_code=400, detail="No valid config fields for this provider")

    # Write to .env file
    try:
        _update_env_file(updates)
        # Reset settings singleton so new key is picked up on next request
        from atl.config import get_settings
        import atl.config as _cfg
        _cfg._settings = None
        # Reset provider registry so provider re-reads the new key
        from atl.llm import provider_registry as _pr
        _pr._registry = None
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Failed to update .env: {exc}") from exc

    masked = {
        k: ("●" * (len(v) - 4) + v[-4:]) if len(v) > 4 else "●●●●"
        for k, v in updates.items()
    }
    return {"updated": masked, "message": "Config saved. Restart backend to reload keys."}


def _update_env_file(updates: dict[str, str]) -> None:
    """Write or update key=value pairs in the .env file."""
    import pathlib
    env_path = pathlib.Path(".env")
    if env_path.exists():
        lines = env_path.read_text().splitlines()
    else:
        lines = []

    for key, value in updates.items():
        found = False
        for i, line in enumerate(lines):
            if line.startswith(f"{key}=") or line.startswith(f"{key} ="):
                lines[i] = f"{key}={value}"
                found = True
                break
        if not found:
            lines.append(f"{key}={value}")

    env_path.write_text("\n".join(lines) + "\n")
