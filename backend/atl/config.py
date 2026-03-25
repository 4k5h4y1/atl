import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


def _find_env_file() -> str:
    """Locate .env file — check CWD, then parent dirs up to 3 levels."""
    for parent in [Path.cwd()] + list(Path.cwd().parents)[:3]:
        candidate = parent / ".env"
        if candidate.is_file():
            return str(candidate)
    return ".env"  # fallback — Pydantic will silently skip if not found


class Settings(BaseSettings):
    database_url: str = "sqlite+aiosqlite:///:memory:"

    # LLM provider API keys
    anthropic_api_key: str = "test-key"
    google_api_key: str = ""          # Gemini API key — https://aistudio.google.com/apikey
    groq_api_key: str = ""            # Groq API key   — https://console.groq.com/keys
    openrouter_api_key: str = ""      # OpenRouter key — https://openrouter.ai/keys

    # Ollama (local, no key needed)
    ollama_base_url: str = "http://localhost:11434"

    # Active LLM selection (overridden at runtime via /api/v1/providers/active)
    active_provider: str = "anthropic"
    active_model: str = "claude-sonnet-4-6"

    atl_env: str = "development"
    log_level: str = "INFO"

    # When True, the LLM client will cascade through other providers if the active one fails
    llm_fallback_enabled: bool = True

    # Reasoning engine settings
    max_candidates: int = 5
    command_repeat_window: int = 3  # turns before same command can repeat

    model_config = SettingsConfigDict(
        env_file=_find_env_file(),
        env_file_encoding="utf-8",
        extra="ignore",
    )


_settings: Settings | None = None


def get_settings() -> Settings:
    """Return a cached Settings instance (lazy singleton)."""
    global _settings
    if _settings is None:
        _settings = Settings()  # type: ignore[call-arg]
    return _settings


# Module-level instance for backwards compatibility
settings = get_settings()
