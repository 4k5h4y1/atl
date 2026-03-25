"""Conftest for test_knowledge — sets minimal env vars so the global conftest
can initialize atl.config without a real database or Anthropic API key."""

import os

# Set required env vars before any atl imports touch pydantic-settings.
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key-placeholder")
