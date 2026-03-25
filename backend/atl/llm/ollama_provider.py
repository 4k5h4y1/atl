"""Ollama provider — fully local, no API key, no internet."""
from __future__ import annotations

import time
from typing import Optional

import httpx
import structlog

from atl.config import get_settings
from atl.llm.base_provider import BaseLLMProvider, LLMModelInfo, LLMProviderInfo, LLMResponse
from atl.llm.errors import LLMError

logger = structlog.get_logger(__name__)

_SETUP = (
    "1. Go to https://ollama.com → Download and install\n"
    "2. Open terminal: ollama pull llama3.1:8b\n"
    "3. No API key needed — runs on localhost:11434\n"
    "4. Optionally set OLLAMA_BASE_URL in .env (default: http://localhost:11434)"
)


class OllamaProvider(BaseLLMProvider):
    """Ollama provider — local LLM inference, completely free and private."""

    def __init__(self) -> None:
        settings = get_settings()
        self._base_url = settings.ollama_base_url.rstrip("/")

    async def _list_models(self) -> list[LLMModelInfo]:
        """Discover installed models via Ollama /api/tags endpoint."""
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(f"{self._base_url}/api/tags")
                resp.raise_for_status()
                data = resp.json()
                return [
                    LLMModelInfo(
                        id=m["name"],
                        name=m["name"],
                        context_window=4096,
                        is_free=True,
                        notes="Local model",
                    )
                    for m in data.get("models", [])
                ]
        except Exception:  # noqa: BLE001
            return []

    async def complete(
        self,
        system: str,
        user: str,
        model: str,
        max_tokens: int,
    ) -> LLMResponse:
        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                resp = await client.post(
                    f"{self._base_url}/api/chat",
                    json={
                        "model": model,
                        "messages": [
                            {"role": "system", "content": system},
                            {"role": "user", "content": user},
                        ],
                        "stream": False,
                        "options": {"num_predict": max_tokens},
                    },
                )
                resp.raise_for_status()
                data = resp.json()

            latency_ms = (time.monotonic() - t0) * 1000
            text = data.get("message", {}).get("content", "")
            return LLMResponse(
                text=text,
                model=model,
                provider="ollama",
                latency_ms=latency_ms,
                cost_estimate_usd=0.0,
            )
        except httpx.ConnectError:
            raise LLMError(
                "unreachable",
                "Ollama is not running. Start it with: ollama serve",
            ) from None
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                raise LLMError(
                    "model_not_found",
                    f"Model '{model}' not installed. Run: ollama pull {model}",
                    exc,
                ) from exc
            raise LLMError("api_error", f"Ollama returned HTTP {exc.response.status_code}", exc) from exc
        except Exception as exc:  # noqa: BLE001
            raise LLMError("api_error", f"Ollama error: {str(exc)[:120]}", exc) from exc

    async def health_check(self) -> tuple[str, str]:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(f"{self._base_url}/api/tags")
                resp.raise_for_status()
                models = resp.json().get("models", [])
                if not models:
                    return (
                        "no_models",
                        "Ollama running but no models installed. Run: ollama pull llama3.1:8b",
                    )
                model_names = ", ".join(m["name"] for m in models[:3])
                return "ready", f"Ollama running — {len(models)} model(s): {model_names}"
        except httpx.ConnectError:
            return "not_installed", "Ollama is not running. Install from ollama.com, then: ollama serve"
        except Exception as exc:  # noqa: BLE001
            return "unreachable", f"Cannot reach Ollama at {self._base_url}: {exc}"

    def get_info(self) -> LLMProviderInfo:
        return LLMProviderInfo(
            provider_id="ollama",
            display_name="Ollama (Local)",
            models=[
                LLMModelInfo("llama3.1:8b", "Llama 3.1 8B (if installed)", is_free=True,
                             notes="Models vary by what you've pulled"),
            ],
            requires_api_key=False,
            is_local=True,
            is_free=True,
            status="unknown",
            status_message="Run health check to verify Ollama is running",
            setup_instructions=_SETUP,
        )
