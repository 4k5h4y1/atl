"""
Tests for optional API key authentication (Iteration 6).

Auth is disabled by default when ATL_API_KEYS is not set.
When ATL_API_KEYS is set, X-ATL-API-Key header is required for all
non-health endpoints.
"""
from __future__ import annotations

import os
import pytest
from httpx import AsyncClient

import atl.auth as auth_module


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _set_api_keys(*keys: str) -> None:
    """Set ATL_API_KEYS env var and clear the LRU cache so auth re-reads it."""
    os.environ["ATL_API_KEYS"] = ",".join(keys)
    auth_module._reset_key_cache()


def _clear_api_keys() -> None:
    """Remove ATL_API_KEYS and clear cache so auth is disabled."""
    os.environ.pop("ATL_API_KEYS", None)
    auth_module._reset_key_cache()


# ---------------------------------------------------------------------------
# Unit tests for auth module functions
# ---------------------------------------------------------------------------

class TestAuthModule:
    """Unit tests for atl.auth — key loading and validation logic."""

    def setup_method(self):
        _clear_api_keys()

    def teardown_method(self):
        _clear_api_keys()

    def test_auth_disabled_when_no_env_var(self):
        assert not auth_module.auth_is_enabled()

    def test_auth_disabled_when_empty_string(self):
        os.environ["ATL_API_KEYS"] = ""
        auth_module._reset_key_cache()
        assert not auth_module.auth_is_enabled()

    def test_auth_enabled_when_keys_present(self):
        _set_api_keys("secret123")
        assert auth_module.auth_is_enabled()

    def test_auth_enabled_with_multiple_keys(self):
        _set_api_keys("key1", "key2", "key3")
        assert auth_module.auth_is_enabled()

    def test_get_valid_keys_returns_frozenset(self):
        _set_api_keys("key1", "key2")
        keys = auth_module._get_valid_keys()
        assert isinstance(keys, frozenset)
        assert "key1" in keys
        assert "key2" in keys

    def test_get_valid_keys_strips_whitespace(self):
        os.environ["ATL_API_KEYS"] = "  key1  ,  key2  "
        auth_module._reset_key_cache()
        keys = auth_module._get_valid_keys()
        assert "key1" in keys
        assert "key2" in keys

    def test_get_valid_keys_empty_when_no_var(self):
        keys = auth_module._get_valid_keys()
        assert len(keys) == 0


# ---------------------------------------------------------------------------
# Integration tests — health endpoint always passes (no auth on /health)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_health_always_accessible_without_key(client: AsyncClient):
    """GET /health must return 200 even when auth is enabled — it is exempt."""
    _set_api_keys("secret-key-abc")
    try:
        resp = await client.get("/health")
        # /health has no auth dependency — it should always be 200
        assert resp.status_code == 200
    finally:
        _clear_api_keys()


# ---------------------------------------------------------------------------
# Auth disabled (default) — all endpoints should work without key
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_sessions_accessible_when_auth_disabled(client: AsyncClient):
    """GET /api/v1/sessions works without any key when auth is disabled."""
    _clear_api_keys()
    resp = await client.get("/api/v1/sessions")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_message_accessible_when_auth_disabled(client: AsyncClient):
    """POST /message works without a key when ATL_API_KEYS is not set."""
    _clear_api_keys()
    import uuid
    session_id = str(uuid.uuid4())
    resp = await client.post(
        f"/api/v1/sessions/{session_id}/message",
        json={"content": "The VPN is down"},
    )
    assert resp.status_code == 200


# ---------------------------------------------------------------------------
# require_api_key dependency unit tests (async)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_require_api_key_passes_when_auth_disabled():
    """require_api_key is a no-op when no keys are configured."""
    _clear_api_keys()
    # Should not raise
    await auth_module.require_api_key(x_atl_api_key=None)


@pytest.mark.asyncio
async def test_require_api_key_passes_with_valid_key():
    """require_api_key passes when a valid key is provided."""
    _set_api_keys("valid-key-xyz")
    try:
        # Should not raise
        await auth_module.require_api_key(x_atl_api_key="valid-key-xyz")
    finally:
        _clear_api_keys()


@pytest.mark.asyncio
async def test_require_api_key_raises_401_when_no_key_provided():
    """require_api_key raises 401 when auth is enabled and no key is given."""
    from fastapi import HTTPException
    _set_api_keys("valid-key-xyz")
    try:
        with pytest.raises(HTTPException) as exc_info:
            await auth_module.require_api_key(x_atl_api_key=None)
        assert exc_info.value.status_code == 401
    finally:
        _clear_api_keys()


@pytest.mark.asyncio
async def test_require_api_key_raises_403_when_wrong_key():
    """require_api_key raises 403 when auth is enabled and key is wrong."""
    from fastapi import HTTPException
    _set_api_keys("correct-key")
    try:
        with pytest.raises(HTTPException) as exc_info:
            await auth_module.require_api_key(x_atl_api_key="wrong-key")
        assert exc_info.value.status_code == 403
    finally:
        _clear_api_keys()


@pytest.mark.asyncio
async def test_require_api_key_accepts_any_of_multiple_keys():
    """require_api_key accepts any key from the configured set."""
    _set_api_keys("key-a", "key-b", "key-c")
    try:
        await auth_module.require_api_key(x_atl_api_key="key-a")
        await auth_module.require_api_key(x_atl_api_key="key-b")
        await auth_module.require_api_key(x_atl_api_key="key-c")
    finally:
        _clear_api_keys()


# ---------------------------------------------------------------------------
# Cleanup
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def reset_auth_state():
    """Ensure ATL_API_KEYS is cleared before and after every test."""
    _clear_api_keys()
    yield
    _clear_api_keys()
