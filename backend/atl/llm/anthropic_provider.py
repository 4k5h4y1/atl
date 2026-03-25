"""Anthropic Claude API provider."""
from __future__ import annotations

import time

import anthropic

from atl.config import get_settings
from atl.llm.base_provider import BaseLLMProvider, LLMModelInfo, LLMProviderInfo, LLMResponse
from atl.llm.errors import LLMError

_MODELS = [
    LLMModelInfo("claude-sonnet-4-6", "Claude Sonnet 4.6", context_window=200_000),
    LLMModelInfo("claude-haiku-4-5-20251001", "Claude Haiku 4.5", context_window=200_000),
    LLMModelInfo("claude-opus-4-6", "Claude Opus 4.6", context_window=200_000),
]


class AnthropicProvider(BaseLLMProvider):
    """Anthropic Claude provider."""

    def __init__(self) -> None:
        settings = get_settings()
        self._api_key = settings.anthropic_api_key
        self._client = anthropic.AsyncAnthropic(api_key=self._api_key)

    async def complete(
        self,
        system: str,
        user: str,
        model: str,
        max_tokens: int,
    ) -> LLMResponse:
        t0 = time.monotonic()
        try:
            message = await self._client.messages.create(
                model=model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
            latency_ms = (time.monotonic() - t0) * 1000
            return LLMResponse(
                text=message.content[0].text,
                model=model,
                provider="anthropic",
                input_tokens=message.usage.input_tokens,
                output_tokens=message.usage.output_tokens,
                latency_ms=latency_ms,
            )
        except anthropic.AuthenticationError as e:
            raise LLMError(
                "auth_error",
                "Anthropic API key is invalid or missing. Check ANTHROPIC_API_KEY.",
                e,
            ) from e
        except anthropic.RateLimitError as e:
            raise LLMError(
                "rate_limit",
                "Anthropic API rate limit exceeded. ATL will use deterministic analysis.",
                e,
            ) from e
        except anthropic.APIStatusError as e:
            code = e.status_code
            if code == 529:
                raise LLMError(
                    "overload",
                    "Anthropic API is overloaded. ATL will use deterministic analysis.",
                    e,
                ) from e
            if code in (402, 403):
                raise LLMError(
                    "no_credits",
                    "Anthropic API key has no credits. Visit console.anthropic.com → Billing.",
                    e,
                ) from e
            raise LLMError(
                "api_error",
                f"Anthropic API returned HTTP {code}. ATL will use deterministic analysis.",
                e,
            ) from e

    async def health_check(self) -> tuple[str, str]:
        if not self._api_key or self._api_key == "test-key":
            return "no_key", "No API key configured. Set ANTHROPIC_API_KEY in .env"
        try:
            await self._client.messages.create(
                model="claude-haiku-4-5-20251001",
                max_tokens=1,
                messages=[{"role": "user", "content": "hi"}],
            )
            return "ready", "Anthropic Claude is available"
        except anthropic.AuthenticationError:
            return "no_key", "API key is invalid. Check ANTHROPIC_API_KEY"
        except anthropic.APIStatusError as e:
            if e.status_code in (402, 403):
                return "no_credits", "No credits. Visit console.anthropic.com → Billing"
            return "api_error", f"API error: HTTP {e.status_code}"
        except Exception as exc:  # noqa: BLE001
            return "unreachable", f"Cannot reach Anthropic API: {exc}"

    def get_info(self) -> LLMProviderInfo:
        has_key = bool(self._api_key and self._api_key != "test-key")
        return LLMProviderInfo(
            provider_id="anthropic",
            display_name="Anthropic Claude",
            models=_MODELS,
            requires_api_key=True,
            is_local=False,
            is_free=False,
            status="unknown",
            status_message="Run health check to verify",
            setup_instructions=(
                "1. Go to console.anthropic.com\n"
                "2. Add billing → get API key\n"
                "3. Set ANTHROPIC_API_KEY=sk-ant-... in .env"
                if not has_key else
                "API key configured — run health check to verify credits"
            ),
        )
