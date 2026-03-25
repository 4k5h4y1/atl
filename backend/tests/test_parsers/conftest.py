"""conftest.py for test_parsers — sets stub env vars so atl.config can load
without a real database or Anthropic key. The parser tests are pure-Python
and do not touch the database or any external service.
"""
import os

# Set required env vars before any atl module is imported during collection.
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key-not-used")
