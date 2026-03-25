"""Groq provider — free tier, very fast inference."""
from __future__ import annotations

import time
from typing import Optional

import structlog

from atl.config import get_settings
from atl.llm.base_provider import BaseLLMProvider, LLMModelInfo, LLMProviderInfo, LLMResponse
from atl.llm.errors import LLMError

logger = structlog.get_logger(__name__)

_MODELS = [
    LLMModelInfo("llama-3.3-70b-versatile", "Llama 3.3 70B", context_window=128_000, is_free=True,
                 notes="Free: 30 RPM, 14,400 req/day — best quality"),
    LLMModelInfo("llama-3.1-8b-instant", "Llama 3.1 8B", context_window=128_000, is_free=True,
                 notes="Free: fastest response"),
    LLMModelInfo("mixtral-8x7b-32768", "Mixtral 8x7B", context_window=32_768, is_free=True,
                 notes="Free: good balance of speed and quality"),
]

_SETUP = (
    "1. Go to https://console.groq.com\n"
    "2. Sign up free (no credit card)\n"
    "3. Go to API Keys → Create\n"
    "4. Add GROQ_API_KEY=gsk_... to .env\n"
    "5. Restart backend"
)


class GroqProvider(BaseLLMProvider):
    """Groq provider — free, fast LLM inference."""

    def __init__(self) -> None:
        settings = get_settings()
        self._api_key = settings.groq_api_key
        self._client: Optional[object] = None
        self._available = False
        self._unavailable_reason = ""

        if not self._api_key:
            self._unavailable_reason = "No API key"
            return

        try:
            from groq import AsyncGroq  # type: ignore[import]
            self._client = AsyncGroq(api_key=self._api_key)
            self._available = True
        except ImportError:
            self._unavailable_reason = "groq not installed. Run: pip install groq"
        except Exception as exc:  # noqa: BLE001
            self._unavailable_reason = str(exc)

    async def complete(
        self,
        system: str,
        user: str,
        model: str,
        max_tokens: int,
    ) -> LLMResponse:
        if not self._available or self._client is None:
            raise LLMError("unavailable", self._unavailable_reason or "Groq provider not available")

        t0 = time.monotonic()
        try:
            response = await self._client.chat.completions.create(  # type: ignore[attr-defined]
                model=model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                max_tokens=max_tokens,
            )
            latency_ms = (time.monotonic() - t0) * 1000
            text = response.choices[0].message.content or ""
            usage = response.usage
            return LLMResponse(
                text=text,
                model=model,
                provider="groq",
                input_tokens=usage.prompt_tokens if usage else None,
                output_tokens=usage.completion_tokens if usage else None,
                latency_ms=latency_ms,
                cost_estimate_usd=0.0,  # free tier
            )
        except Exception as exc:  # noqa: BLE001
            msg = str(exc)
            if "invalid_api_key" in msg.lower() or "authentication" in msg.lower():
                raise LLMError("auth_error", "Groq API key is invalid. Check GROQ_API_KEY.", exc) from exc
            if "rate_limit" in msg.lower() or "429" in msg:
                raise LLMError(
                    "rate_limit",
                    "Groq free tier rate limit reached. "
                    "Limits: 30 RPM / 14,400 requests per day for Llama 3.3 70B. "
                    "Wait 60 seconds or switch provider in LLM Providers.",
                    exc,
                ) from exc
            raise LLMError("api_error", f"Groq API error: {msg[:120]}", exc) from exc

    async def health_check(self) -> tuple[str, str]:
        if not self._api_key:
            return "no_key", "No API key. Set GROQ_API_KEY in .env — free at console.groq.com"
        if not self._available:
            return "not_installed", self._unavailable_reason
        try:
            await self.complete(
                system="You are a test assistant.",
                user="Reply with the single word: ok",
                model="llama-3.1-8b-instant",
                max_tokens=5,
            )
            return "ready", "Groq is available (free tier — 30 RPM)"
        except LLMError as e:
            return e.error_code, e.user_message
        except Exception as exc:  # noqa: BLE001
            return "unreachable", f"Cannot reach Groq API: {exc}"

    def get_info(self) -> LLMProviderInfo:
        return LLMProviderInfo(
            provider_id="groq",
            display_name="Groq",
            models=_MODELS,
            requires_api_key=True,
            is_local=False,
            is_free=True,
            status="unknown",
            status_message="Run health check to verify",
            setup_instructions=_SETUP,
        )
