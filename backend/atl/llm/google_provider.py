"""Google Gemini API provider (free tier available)."""
from __future__ import annotations

import time
from typing import Optional

import structlog

from atl.config import get_settings
from atl.llm.base_provider import BaseLLMProvider, LLMModelInfo, LLMProviderInfo, LLMResponse
from atl.llm.errors import LLMError

logger = structlog.get_logger(__name__)

_MODELS = [
    LLMModelInfo("gemini-2.5-flash", "Gemini 2.5 Flash", context_window=1_000_000, is_free=True,
                 notes="Free tier: 15 RPM, 1M tokens/day"),
    LLMModelInfo("gemini-2.5-pro", "Gemini 2.5 Pro", context_window=1_000_000, is_free=True,
                 notes="Free tier: 5 RPM, 25M tokens/day"),
    LLMModelInfo("gemini-2.5-flash-lite", "Gemini 2.5 Flash-Lite", context_window=1_000_000, is_free=True,
                 notes="Free tier: fastest, cheapest"),
]

_SETUP = (
    "1. Go to https://aistudio.google.com/apikey\n"
    "2. Sign in with Google account\n"
    "3. Click 'Create API Key'\n"
    "4. Add GOOGLE_API_KEY=your_key to .env\n"
    "5. Restart backend"
)


class GoogleProvider(BaseLLMProvider):
    """Google Gemini provider via google-genai SDK."""

    def __init__(self) -> None:
        settings = get_settings()
        self._api_key = settings.google_api_key
        self._client: Optional[object] = None
        self._available = False
        self._unavailable_reason = ""

        if not self._api_key:
            self._unavailable_reason = "No API key"
            return

        try:
            from google import genai  # type: ignore[import]
            self._client = genai.Client(api_key=self._api_key)
            self._available = True
        except ImportError:
            self._unavailable_reason = (
                "google-genai not installed. Run: pip install google-genai"
            )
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
            raise LLMError("unavailable", self._unavailable_reason or "Google provider not available")

        t0 = time.monotonic()
        try:
            from google import genai  # type: ignore[import]
            from google.genai import types  # type: ignore[import]

            contents = [
                types.Content(role="user", parts=[types.Part(text=f"{system}\n\n{user}")])
            ]
            config = types.GenerateContentConfig(max_output_tokens=max_tokens)
            response = await self._client.aio.models.generate_content(  # type: ignore[attr-defined]
                model=model,
                contents=contents,
                config=config,
            )
            latency_ms = (time.monotonic() - t0) * 1000
            text = response.text or ""
            return LLMResponse(
                text=text,
                model=model,
                provider="google",
                latency_ms=latency_ms,
                cost_estimate_usd=0.0,  # free tier
            )
        except Exception as exc:  # noqa: BLE001
            msg = str(exc)
            if "API_KEY_INVALID" in msg or "invalid api key" in msg.lower():
                raise LLMError("auth_error", "Google API key is invalid. Check GOOGLE_API_KEY.", exc) from exc
            if "quota" in msg.lower() or "rate" in msg.lower() or "429" in msg or "resource_exhausted" in msg.lower():
                raise LLMError(
                    "rate_limit",
                    "Google Gemini free tier rate limit reached. "
                    "Limits: gemini-2.5-flash = 15 RPM / 1M tokens per day. "
                    "Wait 60 seconds or switch to Groq (also free) in LLM Providers.",
                    exc,
                ) from exc
            raise LLMError("api_error", f"Google API error: {msg[:200]}", exc) from exc

    async def health_check(self) -> tuple[str, str]:
        if not self._api_key:
            return "no_key", "No API key. Set GOOGLE_API_KEY in .env"
        if not self._available:
            return "not_installed", self._unavailable_reason
        try:
            await self.complete(
                system="You are a test assistant.",
                user="Reply with the single word: ok",
                model="gemini-2.5-flash-lite",
                max_tokens=5,
            )
            return "ready", "Google Gemini is available (free tier)"
        except LLMError as e:
            return e.error_code, e.user_message
        except Exception as exc:  # noqa: BLE001
            return "unreachable", f"Cannot reach Google API: {exc}"

    def get_info(self) -> LLMProviderInfo:
        return LLMProviderInfo(
            provider_id="google",
            display_name="Google Gemini",
            models=_MODELS,
            requires_api_key=True,
            is_local=False,
            is_free=True,
            status="unknown",
            status_message="Run health check to verify",
            setup_instructions=_SETUP,
        )
