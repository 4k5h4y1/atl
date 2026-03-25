"""Tests for the per-IP sliding-window rate limiter."""
from __future__ import annotations

import os
import time
from unittest.mock import MagicMock

import pytest

from atl.rate_limit import (
    _SlidingWindowRateLimiter,
    _get_limiter,
    _reset_limiter,
    message_rate_limit,
)


# ---------------------------------------------------------------------------
# Unit tests — _SlidingWindowRateLimiter
# ---------------------------------------------------------------------------

class TestSlidingWindowRateLimiter:
    def test_allows_requests_within_limit(self):
        limiter = _SlidingWindowRateLimiter(max_requests=5, window_secs=60)
        for _ in range(5):
            assert limiter.is_allowed("1.2.3.4") is True

    def test_blocks_when_limit_exceeded(self):
        limiter = _SlidingWindowRateLimiter(max_requests=3, window_secs=60)
        for _ in range(3):
            limiter.is_allowed("1.2.3.4")
        assert limiter.is_allowed("1.2.3.4") is False

    def test_allows_after_window_expires(self):
        limiter = _SlidingWindowRateLimiter(max_requests=2, window_secs=1)
        limiter.is_allowed("1.2.3.4")
        limiter.is_allowed("1.2.3.4")
        assert limiter.is_allowed("1.2.3.4") is False
        # Wait for window to expire
        time.sleep(1.05)
        assert limiter.is_allowed("1.2.3.4") is True

    def test_different_ips_are_independent(self):
        limiter = _SlidingWindowRateLimiter(max_requests=2, window_secs=60)
        limiter.is_allowed("1.2.3.4")
        limiter.is_allowed("1.2.3.4")
        # ip1 is now blocked, ip2 should still be allowed
        assert limiter.is_allowed("1.2.3.4") is False
        assert limiter.is_allowed("9.9.9.9") is True

    def test_disabled_when_max_requests_zero(self):
        limiter = _SlidingWindowRateLimiter(max_requests=0, window_secs=60)
        for _ in range(1000):
            assert limiter.is_allowed("1.2.3.4") is True

    def test_window_is_sliding_not_fixed(self):
        """Requests spread across the window should not be blocked."""
        limiter = _SlidingWindowRateLimiter(max_requests=3, window_secs=2)
        limiter.is_allowed("1.2.3.4")
        time.sleep(0.8)
        limiter.is_allowed("1.2.3.4")
        time.sleep(0.8)
        # First request is now outside the 2s window — should be allowed
        assert limiter.is_allowed("1.2.3.4") is True


# ---------------------------------------------------------------------------
# Singleton reset behaviour
# ---------------------------------------------------------------------------

class TestRateLimiterSingleton:
    def setup_method(self):
        _reset_limiter()

    def teardown_method(self):
        _reset_limiter()
        # Restore env
        os.environ.pop("ATL_RATE_LIMIT_REQUESTS", None)
        os.environ.pop("ATL_RATE_LIMIT_WINDOW", None)

    def test_reads_env_vars(self):
        os.environ["ATL_RATE_LIMIT_REQUESTS"] = "5"
        os.environ["ATL_RATE_LIMIT_WINDOW"] = "30"
        limiter = _get_limiter()
        assert limiter.max_requests == 5
        assert limiter.window_secs == 30

    def test_default_values(self):
        limiter = _get_limiter()
        assert limiter.max_requests == 20
        assert limiter.window_secs == 60

    def test_singleton_reused(self):
        l1 = _get_limiter()
        l2 = _get_limiter()
        assert l1 is l2


# ---------------------------------------------------------------------------
# FastAPI dependency — message_rate_limit
# ---------------------------------------------------------------------------

class TestMessageRateLimitDependency:
    def setup_method(self):
        _reset_limiter()
        os.environ["ATL_RATE_LIMIT_REQUESTS"] = "2"
        os.environ["ATL_RATE_LIMIT_WINDOW"] = "60"

    def teardown_method(self):
        _reset_limiter()
        os.environ.pop("ATL_RATE_LIMIT_REQUESTS", None)
        os.environ.pop("ATL_RATE_LIMIT_WINDOW", None)

    def _make_request(self, ip: str = "1.2.3.4") -> MagicMock:
        req = MagicMock()
        req.client = MagicMock()
        req.client.host = ip
        return req

    @pytest.mark.asyncio
    async def test_allows_first_requests(self):
        req = self._make_request()
        # First two should not raise
        await message_rate_limit(req)
        await message_rate_limit(req)

    @pytest.mark.asyncio
    async def test_raises_429_when_exceeded(self):
        from fastapi import HTTPException
        req = self._make_request()
        await message_rate_limit(req)
        await message_rate_limit(req)
        with pytest.raises(HTTPException) as exc_info:
            await message_rate_limit(req)
        assert exc_info.value.status_code == 429
        assert "Rate limit exceeded" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_no_client_does_not_crash(self):
        req = MagicMock()
        req.client = None
        # Should not raise even without a client (uses "unknown" IP)
        await message_rate_limit(req)
        await message_rate_limit(req)

    @pytest.mark.asyncio
    async def test_disabled_when_zero_requests(self):
        _reset_limiter()
        os.environ["ATL_RATE_LIMIT_REQUESTS"] = "0"
        req = self._make_request()
        # Should never raise
        for _ in range(100):
            await message_rate_limit(req)
