"""
Local conftest for test_eval — isolates these tests from the database-heavy
root conftest so they can run without Postgres or asyncpg installed.
"""
import os

# Provide dummy env vars before any atl.config import happens
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
