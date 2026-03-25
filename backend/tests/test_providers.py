"""
Tests for LLM provider registry, health checks, completions, and client routing.
Run from backend/ directory: pytest tests/test_providers.py
"""

import pytest
import pytest_asyncio
import httpx

from atl.llm.provider_registry import get_registry, reset_registry
from atl.llm.base_provider import LLMResponse, LLMProviderInfo
from atl.llm.errors import LLMError
from atl.llm.client import LLMClient
from atl.config import get_settings


# ---------------------------------------------------------------------------
# Skip markers
# ---------------------------------------------------------------------------

requires_anthropic = pytest.mark.skipif(
    not get_settings().anthropic_api_key
    or get_settings().anthropic_api_key in ("test-key", ""),
    reason="No Anthropic API key configured",
)
requires_google = pytest.mark.skipif(
    not get_settings().google_api_key,
    reason="No Google API key configured",
)
requires_groq = pytest.mark.skipif(
    not get_settings().groq_api_key,
    reason="No Groq API key configured",
)
requires_openrouter = pytest.mark.skipif(
    not get_settings().openrouter_api_key,
    reason="No OpenRouter API key configured",
)

VALID_STATUSES = {"ready", "no_key", "no_credits", "unreachable", "not_installed", "active", "unknown"}

ALL_PROVIDER_IDS = {"anthropic", "google", "groq", "ollama", "openrouter"}


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=False)
def fresh_registry():
    """Reset the provider registry before and after each test that uses it."""
    reset_registry()
    yield get_registry()
    reset_registry()


@pytest.fixture(autouse=False)
def ollama_available():
    """Skip test if Ollama is not reachable."""
    try:
        resp = httpx.get("http://localhost:11434/api/tags", timeout=2.0)
        if resp.status_code != 200:
            pytest.skip("Ollama not reachable")
    except (httpx.ConnectError, httpx.TimeoutException, Exception):
        pytest.skip("Ollama not reachable")


# ---------------------------------------------------------------------------
# TestProviderRegistry
# ---------------------------------------------------------------------------

class TestProviderRegistry:

    def test_registry_loads_all_providers(self, fresh_registry):
        providers = fresh_registry.list_providers()
        provider_ids = {p.provider_id for p in providers}
        # Providers that depend on optional packages may not be registered if the package
        # is not installed in this environment (e.g. 'anthropic' pkg only in Docker).
        installed_optional = {"google", "groq", "ollama", "openrouter"}  # always available
        for expected_id in installed_optional:
            assert expected_id in provider_ids, (
                f"Provider '{expected_id}' not found in registry. Found: {provider_ids}"
            )
        # Anthropic requires the 'anthropic' pip package — skip check if not installed
        if "anthropic" not in provider_ids:
            import importlib
            if importlib.util.find_spec("anthropic") is None:
                return  # package not installed — acceptable
            assert "anthropic" in provider_ids, "anthropic package installed but not in registry"

    def test_registry_singleton(self):
        registry_a = get_registry()
        registry_b = get_registry()
        assert id(registry_a) == id(registry_b), (
            "get_registry() must return the same singleton object"
        )

    def test_set_active_valid(self, fresh_registry):
        # Should not raise; skip if google key missing since validation may check key
        try:
            fresh_registry.set_active("google", "gemini-2.5-flash")
        except LLMError:
            pytest.skip("set_active raised LLMError (possibly missing key) — skipping")

    def test_set_active_invalid(self, fresh_registry):
        with pytest.raises((ValueError, LLMError, KeyError)):
            fresh_registry.set_active("nonexistent_xyz", "model")

    def test_provider_info_structure(self, fresh_registry):
        providers = fresh_registry.list_providers()
        assert len(providers) > 0, "list_providers() returned empty list"
        for p in providers:
            assert isinstance(p, LLMProviderInfo), (
                f"Provider entry is not LLMProviderInfo: {type(p)}"
            )
            assert p.provider_id and len(p.provider_id) > 0, (
                f"provider_id is empty for provider: {p}"
            )
            assert p.display_name and len(p.display_name) > 0, (
                f"display_name is empty for provider_id='{p.provider_id}'"
            )
            assert p.models is not None, (
                f"models is None for provider_id='{p.provider_id}'"
            )
            assert isinstance(p.models, list), (
                f"models is not a list for provider_id='{p.provider_id}'"
            )

    def test_provider_info_valid_status(self, fresh_registry):
        providers = fresh_registry.list_providers()
        for p in providers:
            assert p.status in VALID_STATUSES, (
                f"provider_id='{p.provider_id}' has invalid status '{p.status}'. "
                f"Must be one of: {VALID_STATUSES}"
            )


# ---------------------------------------------------------------------------
# TestProviderHealthChecks
# ---------------------------------------------------------------------------

class TestProviderHealthChecks:

    def _assert_health_result(self, result, provider_id: str):
        assert isinstance(result, tuple), (
            f"health_check() for '{provider_id}' must return a tuple, got {type(result)}"
        )
        assert len(result) == 2, (
            f"health_check() for '{provider_id}' must return a 2-tuple, got length {len(result)}"
        )
        status, message = result
        assert isinstance(status, str), (
            f"status for '{provider_id}' must be str, got {type(status)}"
        )
        assert isinstance(message, str), (
            f"message for '{provider_id}' must be str, got {type(message)}"
        )
        assert status in VALID_STATUSES, (
            f"status '{status}' for '{provider_id}' not in valid set {VALID_STATUSES}"
        )

    @pytest.mark.asyncio
    async def test_anthropic_health_check(self, fresh_registry):
        provider = fresh_registry.get_provider("anthropic")
        if provider is None:
            pytest.skip("anthropic provider not registered (package not installed)")
        result = await provider.health_check()
        self._assert_health_result(result, "anthropic")

    @pytest.mark.asyncio
    async def test_google_health_check(self, fresh_registry):
        provider = fresh_registry.get_provider("google")
        assert provider is not None, "google provider not found in registry"
        result = await provider.health_check()
        self._assert_health_result(result, "google")

    @pytest.mark.asyncio
    async def test_groq_health_check(self, fresh_registry):
        provider = fresh_registry.get_provider("groq")
        assert provider is not None, "groq provider not found in registry"
        result = await provider.health_check()
        self._assert_health_result(result, "groq")

    @pytest.mark.asyncio
    async def test_ollama_health_check(self, fresh_registry):
        provider = fresh_registry.get_provider("ollama")
        assert provider is not None, "ollama provider not found in registry"
        result = await provider.health_check()
        # unreachable is an acceptable status for ollama
        self._assert_health_result(result, "ollama")

    @pytest.mark.asyncio
    async def test_openrouter_health_check(self, fresh_registry):
        provider = fresh_registry.get_provider("openrouter")
        assert provider is not None, "openrouter provider not found in registry"
        result = await provider.health_check()
        self._assert_health_result(result, "openrouter")

    @pytest.mark.asyncio
    async def test_health_check_all(self, fresh_registry):
        results = await fresh_registry.health_check_all()
        assert isinstance(results, dict), (
            f"health_check_all() must return a dict, got {type(results)}"
        )
        # Only check providers that are actually registered
        registered_ids = {p.provider_id for p in fresh_registry.list_providers()}
        for provider_id in registered_ids:
            assert provider_id in results, (
                f"'{provider_id}' missing from health_check_all() result. "
                f"Keys present: {set(results.keys())}"
            )
            value = results[provider_id]
            assert isinstance(value, tuple) and len(value) == 2, (
                f"Value for '{provider_id}' must be a 2-tuple, got {value!r}"
            )
            status, message = value
            assert isinstance(status, str) and isinstance(message, str), (
                f"Both elements of health_check_all() tuple for '{provider_id}' must be str"
            )
            assert status in VALID_STATUSES, (
                f"status '{status}' for '{provider_id}' not in valid set {VALID_STATUSES}"
            )


# ---------------------------------------------------------------------------
# TestProviderCompletions
# ---------------------------------------------------------------------------

class TestProviderCompletions:

    async def _simple_completion(self, registry, provider_id: str, model: str) -> LLMResponse:
        provider = registry.get_provider(provider_id)
        assert provider is not None, f"{provider_id} provider not found"
        response = await provider.complete(
            system="You are a helpful assistant.",
            user="What is 2+2? Reply with only the number.",
            model=model,
        )
        return response

    @requires_anthropic
    @pytest.mark.asyncio
    async def test_anthropic_simple_completion(self, fresh_registry):
        response = await self._simple_completion(
            fresh_registry, "anthropic", "claude-3-haiku-20240307"
        )
        assert "4" in response.text, (
            f"Expected '4' in response text, got: {response.text!r}"
        )

    @requires_google
    @pytest.mark.asyncio
    async def test_google_simple_completion(self, fresh_registry):
        response = await self._simple_completion(
            fresh_registry, "google", "gemini-2.5-flash"
        )
        assert "4" in response.text, (
            f"Expected '4' in response text, got: {response.text!r}"
        )

    @requires_groq
    @pytest.mark.asyncio
    async def test_groq_simple_completion(self, fresh_registry):
        response = await self._simple_completion(
            fresh_registry, "groq", "llama3-8b-8192"
        )
        assert "4" in response.text, (
            f"Expected '4' in response text, got: {response.text!r}"
        )

    @pytest.mark.asyncio
    async def test_ollama_simple_completion(self, fresh_registry, ollama_available):
        provider = fresh_registry.get_provider("ollama")
        assert provider is not None, "ollama provider not found"
        # Attempt to find first available model
        info = next(
            (p for p in fresh_registry.list_providers() if p.provider_id == "ollama"),
            None,
        )
        model = info.models[0].model_id if info and info.models else "llama3"
        response = await provider.complete(
            system="You are a helpful assistant.",
            user="What is 2+2? Reply with only the number.",
            model=model,
        )
        assert "4" in response.text, (
            f"Expected '4' in response text, got: {response.text!r}"
        )

    @requires_openrouter
    @pytest.mark.asyncio
    async def test_openrouter_simple_completion(self, fresh_registry):
        response = await self._simple_completion(
            fresh_registry, "openrouter", "openai/gpt-4o-mini"
        )
        assert "4" in response.text, (
            f"Expected '4' in response text, got: {response.text!r}"
        )

    @pytest.mark.asyncio
    async def test_provider_returns_llm_response_type(self, fresh_registry):
        """Verify active provider (if any has a working key) returns a proper LLMResponse."""
        settings = get_settings()

        # Try providers in order of preference
        candidates = []
        if settings.anthropic_api_key and settings.anthropic_api_key not in ("test-key", ""):
            candidates.append(("anthropic", "claude-3-haiku-20240307"))
        if settings.google_api_key:
            candidates.append(("google", "gemini-2.5-flash"))
        if settings.groq_api_key:
            candidates.append(("groq", "llama3-8b-8192"))
        if settings.openrouter_api_key:
            candidates.append(("openrouter", "openai/gpt-4o-mini"))

        if not candidates:
            pytest.skip("No provider API keys available for response-type test")

        provider_id, model = candidates[0]
        provider = fresh_registry.get_provider(provider_id)
        assert provider is not None

        result = await provider.complete(
            system="You are helpful.",
            user="Say hi.",
            model=model,
        )

        assert isinstance(result, LLMResponse), (
            f"Expected LLMResponse, got {type(result)}"
        )
        assert result.text and len(result.text) > 0, "result.text must be non-empty"
        assert result.model and len(result.model) > 0, "result.model must be non-empty"
        assert result.provider and len(result.provider) > 0, "result.provider must be non-empty"


# ---------------------------------------------------------------------------
# TestLLMClientRouting
# ---------------------------------------------------------------------------

class TestLLMClientRouting:

    @requires_google
    @pytest.mark.asyncio
    async def test_client_routes_to_active_provider(self, fresh_registry):
        fresh_registry.set_active("google", "gemini-2.5-flash")
        client = LLMClient()
        response = await client.complete(
            system="You are helpful.",
            user="Say the word 'hello'.",
        )
        assert isinstance(response, LLMResponse), (
            f"Expected LLMResponse, got {type(response)}"
        )
        assert response.provider == "google", (
            f"Expected provider='google', got '{response.provider}'"
        )

    @pytest.mark.asyncio
    async def test_client_returns_llm_response(self, fresh_registry):
        settings = get_settings()

        # Find any available provider
        if settings.anthropic_api_key and settings.anthropic_api_key not in ("test-key", ""):
            fresh_registry.set_active("anthropic", "claude-3-haiku-20240307")
        elif settings.google_api_key:
            fresh_registry.set_active("google", "gemini-2.5-flash")
        elif settings.groq_api_key:
            fresh_registry.set_active("groq", "llama3-8b-8192")
        elif settings.openrouter_api_key:
            fresh_registry.set_active("openrouter", "openai/gpt-4o-mini")
        else:
            pytest.skip("No provider API keys available for client routing test")

        client = LLMClient()
        result = await client.complete(
            system="You are helpful.",
            user="What is the capital of France?",
        )

        assert isinstance(result, LLMResponse), (
            f"client.complete() must return LLMResponse, got {type(result)}"
        )
        assert result.text and len(result.text) > 0, "result.text must be non-empty"
