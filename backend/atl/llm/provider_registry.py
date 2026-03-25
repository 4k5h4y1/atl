"""Registry that manages all available LLM providers and tracks the active one."""
from __future__ import annotations

import structlog

from atl.llm.base_provider import BaseLLMProvider, LLMProviderInfo

logger = structlog.get_logger(__name__)


class ProviderRegistry:
    """
    Singleton registry of all available LLM providers.

    Providers are registered at startup. Each provider gracefully handles
    missing packages or API keys — a failed provider still shows in the GUI
    with an error status so the user knows it exists and how to fix it.
    """

    def __init__(self) -> None:
        self._providers: dict[str, BaseLLMProvider] = {}
        self._active_provider_id: str = "anthropic"
        self._active_model: str = "claude-sonnet-4-6"
        self._register_all()
        self._load_active_from_settings()

    def _register_all(self) -> None:
        """Register every provider. Errors are caught per-provider."""
        registrations = [
            ("anthropic", "atl.llm.anthropic_provider", "AnthropicProvider"),
            ("google",    "atl.llm.google_provider",    "GoogleProvider"),
            ("groq",      "atl.llm.groq_provider",      "GroqProvider"),
            ("ollama",    "atl.llm.ollama_provider",     "OllamaProvider"),
            ("openrouter","atl.llm.openrouter_provider", "OpenRouterProvider"),
        ]
        for provider_id, module_path, class_name in registrations:
            try:
                import importlib
                mod = importlib.import_module(module_path)
                cls = getattr(mod, class_name)
                instance = cls()
                self._providers[provider_id] = instance
                logger.info("provider_registry.registered", provider=provider_id)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "provider_registry.register_failed",
                    provider=provider_id,
                    error=str(exc),
                )

    def _load_active_from_settings(self) -> None:
        """Load active provider/model from settings if configured."""
        try:
            from atl.config import get_settings
            settings = get_settings()
            if settings.active_provider and settings.active_provider in self._providers:
                self._active_provider_id = settings.active_provider
            if settings.active_model:
                self._active_model = settings.active_model
        except Exception:  # noqa: BLE001
            pass

    def get_active(self) -> BaseLLMProvider:
        """Return the currently active provider."""
        provider = self._providers.get(self._active_provider_id)
        if provider is None:
            # Fallback to first available provider
            for pid, p in self._providers.items():
                logger.warning(
                    "provider_registry.active_missing",
                    requested=self._active_provider_id,
                    fallback=pid,
                )
                self._active_provider_id = pid
                return p
            raise RuntimeError("No LLM providers registered")
        return provider

    def get_active_model(self) -> str:
        return self._active_model

    def set_active(self, provider_id: str, model: str) -> None:
        """Switch the active provider and model."""
        if provider_id not in self._providers:
            raise ValueError(f"Unknown provider: {provider_id}")
        self._active_provider_id = provider_id
        self._active_model = model
        logger.info("provider_registry.switched", provider=provider_id, model=model)

    def get_provider(self, provider_id: str) -> BaseLLMProvider | None:
        return self._providers.get(provider_id)

    def list_providers(self) -> list[LLMProviderInfo]:
        """Return info for all registered providers."""
        infos = []
        for pid, provider in self._providers.items():
            try:
                info = provider.get_info()
                info.provider_id = pid
                if pid == self._active_provider_id:
                    info.status = "active"
            except Exception:  # noqa: BLE001
                pass
            else:
                infos.append(info)
        return infos

    async def health_check_all(self) -> dict[str, tuple[str, str]]:
        """Run health check on every provider concurrently."""
        import asyncio
        results: dict[str, tuple[str, str]] = {}

        async def _check(pid: str, provider: BaseLLMProvider) -> None:
            try:
                status, msg = await asyncio.wait_for(provider.health_check(), timeout=5.0)
                results[pid] = (status, msg)
            except asyncio.TimeoutError:
                results[pid] = ("unreachable", "Health check timed out after 5s")
            except Exception as exc:  # noqa: BLE001
                results[pid] = ("error", str(exc))

        await asyncio.gather(*[_check(pid, p) for pid, p in self._providers.items()])
        return results

    async def complete_with_fallback(
        self,
        system: str,
        user: str,
        model: str | None = None,
        max_tokens: int = 4096,
    ):
        """
        Try active provider first; if it fails, cascade through other providers.

        Returns the first successful LLMResponse. Each fallback attempt is logged
        so the caller knows which provider was ultimately used.

        Raises LLMError only when ALL providers have been exhausted.
        """
        import asyncio
        from atl.llm.errors import LLMError
        from atl.config import get_settings

        settings = get_settings()
        if not getattr(settings, "llm_fallback_enabled", True):
            # Fallback disabled — use active provider only (raise on error)
            active = self.get_active()
            use_model = model or self._active_model
            return await active.complete(system, user, use_model, max_tokens)

        # Build ordered list: active first, then rest in registration order
        active_id = self._active_provider_id
        ordered = [active_id] + [pid for pid in self._providers if pid != active_id]

        last_error: LLMError | None = None
        for provider_id in ordered:
            provider = self._providers.get(provider_id)
            if provider is None:
                continue
            try:
                # Quick reachability check before wasting a full request
                status, _ = await asyncio.wait_for(provider.health_check(), timeout=5.0)
                if status not in ("ready", "active"):
                    continue
                use_model = model if model else (
                    self._active_model if provider_id == active_id
                    else (provider.get_info().models[0].id if provider.get_info().models else "")
                )
                result = await provider.complete(system, user, use_model, max_tokens)
                if provider_id != active_id:
                    logger.info(
                        "provider_registry.fallback_used",
                        attempted=active_id,
                        succeeded=provider_id,
                    )
                return result
            except LLMError as exc:
                last_error = exc
                logger.warning(
                    "provider_registry.fallback_attempt_failed",
                    provider=provider_id,
                    error=exc.user_message,
                )
            except Exception as exc:  # noqa: BLE001
                last_error = LLMError(
                    error_code="api_error",
                    user_message=str(exc),
                    original=exc,
                )
                logger.warning(
                    "provider_registry.fallback_attempt_error",
                    provider=provider_id,
                    error=str(exc),
                )

        from atl.llm.errors import LLMError as _LLMError
        last_msg = last_error.user_message if last_error else "unknown error"
        raise _LLMError(
            error_code="all_providers_failed",
            user_message=(
                f"All LLM providers failed. Last error: {last_msg}. "
                "Open the LLM Providers panel in the top navigation to configure a working provider."
            ),
            original=last_error,
        )


# Module-level singleton
_registry: ProviderRegistry | None = None


def get_registry() -> ProviderRegistry:
    """Return the global ProviderRegistry singleton (lazy init)."""
    global _registry
    if _registry is None:
        _registry = ProviderRegistry()
    return _registry


def reset_registry() -> None:
    """Reset singleton — used in tests."""
    global _registry
    _registry = None
