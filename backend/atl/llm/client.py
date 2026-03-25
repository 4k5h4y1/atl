"""Provider-agnostic LLM client — routes to the active provider via ProviderRegistry."""
from __future__ import annotations

import structlog

from atl.llm.base_provider import LLMResponse

logger = structlog.get_logger()


class LLMClient:
    """
    Provider-agnostic LLM client.

    Uses the global ProviderRegistry to route requests to whichever
    provider and model are currently active. Switching providers at
    runtime only requires calling ProviderRegistry.set_active().
    """

    def __init__(self) -> None:
        # Registry is lazy — initialized on first use to avoid import cycles
        self._registry = None

    @property
    def registry(self):
        if self._registry is None:
            from atl.llm.provider_registry import get_registry
            self._registry = get_registry()
        return self._registry

    async def complete(
        self,
        system: str,
        user: str,
        model: str | None = None,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        """
        Send a completion request to the active provider.

        Returns LLMResponse with .text containing the model output.
        Raises LLMError (from atl.llm.errors) on classifiable failures.
        """
        from atl.llm.redaction import redact_sensitive
        from atl.config import get_settings

        redacted_user = redact_sensitive(user)

        if getattr(get_settings(), "llm_fallback_enabled", True):
            return await self.registry.complete_with_fallback(
                system=system,
                user=redacted_user,
                model=model,
                max_tokens=max_tokens,
            )

        active_model = model or self.registry.get_active_model()
        provider = self.registry.get_active()
        return await provider.complete(
            system=system,
            user=redacted_user,
            model=active_model,
            max_tokens=max_tokens,
        )
