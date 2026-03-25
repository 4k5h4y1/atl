"""OpenRouter provider — aggregator with some free models."""
from __future__ import annotations

import time
from typing import Optional

import httpx
import structlog

from atl.config import get_settings
from atl.llm.base_provider import BaseLLMProvider, LLMModelInfo, LLMProviderInfo, LLMResponse
from atl.llm.errors import LLMError

logger = structlog.get_logger(__name__)

_BASE_URL = "https://openrouter.ai/api/v1"

_MODELS = [
    LLMModelInfo("meta-llama/llama-3.3-70b-instruct:free", "Llama 3.3 70B (Free)",
                 context_window=131_072, is_free=True, notes="Free — no credits needed"),
    LLMModelInfo("google/gemini-2.5-flash-preview", "Gemini 2.5 Flash",
                 context_window=1_000_000, is_free=False, notes="Very cheap"),
    LLMModelInfo("anthropic/claude-sonnet-4-6", "Claude Sonnet 4.6 (via OR)",
                 context_window=200_000, is_free=False, notes="Requires OpenRouter credits"),
]

_SETUP = (
    "1. Go to https://openrouter.ai\n"
    "2. Sign up → API Keys → Create\n"
    "3. Add OPENROUTER_API_KEY=sk-or-... to .env\n"
    "4. Some models are FREE (marked :free)\n"
    "5. Restart backend"
)


class OpenRouterProvider(BaseLLMProvider):
    """OpenRouter — OpenAI-compatible API aggregating many providers."""

    def __init__(self) -> None:
        settings = get_settings()
        self._api_key = settings.openrouter_api_key

    async def complete(
        self,
        system: str,
        user: str,
        model: str,
        max_tokens: int,
    ) -> LLMResponse:
        if not self._api_key:
            raise LLMError("no_key", "No OpenRouter API key. Set OPENROUTER_API_KEY in .env")

        t0 = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                resp = await client.post(
                    f"{_BASE_URL}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "Content-Type": "application/json",
                        "HTTP-Referer": "https://atl.local",
                        "X-Title": "ATL — AI Tech Lead",
                    },
                    json={
                        "model": model,
                        "messages": [
                            {"role": "system", "content": system},
                            {"role": "user", "content": user},
                        ],
                        "max_tokens": max_tokens,
                    },
                )
                resp.raise_for_status()
                data = resp.json()

            latency_ms = (time.monotonic() - t0) * 1000
            text = data["choices"][0]["message"]["content"] or ""
            usage = data.get("usage", {})
            is_free = ":free" in model
            return LLMResponse(
                text=text,
                model=model,
                provider="openrouter",
                input_tokens=usage.get("prompt_tokens"),
                output_tokens=usage.get("completion_tokens"),
                latency_ms=latency_ms,
                cost_estimate_usd=0.0 if is_free else None,
            )
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code
            if code == 401:
                raise LLMError("auth_error", "OpenRouter API key is invalid.", exc) from exc
            if code == 402:
                raise LLMError("no_credits", "OpenRouter account has no credits.", exc) from exc
            if code == 429:
                raise LLMError("rate_limit", "OpenRouter rate limit exceeded.", exc) from exc
            raise LLMError("api_error", f"OpenRouter HTTP {code}", exc) from exc
        except Exception as exc:  # noqa: BLE001
            raise LLMError("api_error", f"OpenRouter error: {str(exc)[:120]}", exc) from exc

    async def health_check(self) -> tuple[str, str]:
        if not self._api_key:
            return "no_key", "No API key. Get one free at openrouter.ai/keys"
        try:
            await self.complete(
                system="You are a test assistant.",
                user="Reply with the single word: ok",
                model="meta-llama/llama-3.3-70b-instruct:free",
                max_tokens=5,
            )
            return "ready", "OpenRouter is available (free models enabled)"
        except LLMError as e:
            return e.error_code, e.user_message
        except Exception as exc:  # noqa: BLE001
            return "unreachable", f"Cannot reach OpenRouter: {exc}"

    def get_info(self) -> LLMProviderInfo:
        return LLMProviderInfo(
            provider_id="openrouter",
            display_name="OpenRouter",
            models=_MODELS,
            requires_api_key=True,
            is_local=False,
            is_free=True,  # has free models
            status="unknown",
            status_message="Run health check to verify",
            setup_instructions=_SETUP,
        )
