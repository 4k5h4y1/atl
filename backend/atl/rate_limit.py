"""
Lightweight per-IP sliding-window rate limiter for ATL.

No external dependencies. Uses a deque per IP to track request timestamps
and enforce a configurable request rate limit.

Usage (as a FastAPI dependency):
    from atl.rate_limit import message_rate_limit

    @router.post("/message", dependencies=[Depends(message_rate_limit)])
    async def post_message(...):
        ...

Configuration:
    ATL_RATE_LIMIT_REQUESTS  — max requests per window (default: 20)
    ATL_RATE_LIMIT_WINDOW    — window size in seconds (default: 60)

Set ATL_RATE_LIMIT_REQUESTS=0 to disable rate limiting (useful in testing).
"""
from __future__ import annotations

import os
import time
from collections import defaultdict, deque

import structlog
from fastapi import HTTPException, Request, status

logger = structlog.get_logger(__name__)

# Maximum number of distinct IPs to track (prevents unbounded memory growth
# for internet-facing deployments; older entries are dropped when full).
_MAX_TRACKED_IPS = 10_000


def _get_limits() -> tuple[int, int]:
    """Return (max_requests, window_seconds) from environment."""
    max_req = int(os.environ.get("ATL_RATE_LIMIT_REQUESTS", "20"))
    window = int(os.environ.get("ATL_RATE_LIMIT_WINDOW", "60"))
    return max_req, window


class _SlidingWindowRateLimiter:
    """
    Per-IP sliding window rate limiter.

    Thread-safety: asyncio is single-threaded, so no locking needed.
    """

    def __init__(self, max_requests: int, window_secs: int) -> None:
        self.max_requests = max_requests
        self.window_secs = window_secs
        self._calls: defaultdict[str, deque[float]] = defaultdict(deque)
        self._ip_order: deque[str] = deque()  # insertion order for eviction

    def is_allowed(self, ip: str) -> bool:
        """Return True if the request from `ip` is within the rate limit."""
        if self.max_requests == 0:
            # Disabled
            return True

        now = time.monotonic()
        window_start = now - self.window_secs
        calls = self._calls[ip]

        # Drop timestamps outside the current window
        while calls and calls[0] < window_start:
            calls.popleft()

        if len(calls) >= self.max_requests:
            return False

        calls.append(now)

        # Track insertion order for eviction; evict oldest IP when at capacity
        if ip not in self._calls or len(self._ip_order) == 0:
            self._ip_order.append(ip)
        if len(self._calls) > _MAX_TRACKED_IPS:
            oldest_ip = self._ip_order.popleft()
            self._calls.pop(oldest_ip, None)

        return True


# Module-level instance — shared across all requests in the same process
_limiter: _SlidingWindowRateLimiter | None = None


def _get_limiter() -> _SlidingWindowRateLimiter:
    global _limiter
    if _limiter is None:
        max_req, window = _get_limits()
        _limiter = _SlidingWindowRateLimiter(max_requests=max_req, window_secs=window)
        logger.info(
            "rate_limiter_initialized",
            max_requests=max_req,
            window_secs=window,
            enabled=(max_req > 0),
        )
    return _limiter


def _reset_limiter() -> None:
    """Reset the limiter singleton. Used in tests."""
    global _limiter
    _limiter = None


async def message_rate_limit(request: Request) -> None:
    """
    FastAPI dependency that enforces per-IP rate limiting.

    Apply to the /message endpoint (high-volume adaptive input).
    Returns 429 when the caller exceeds the configured rate.
    """
    ip = (request.client.host if request.client else "unknown") or "unknown"
    limiter = _get_limiter()

    if not limiter.is_allowed(ip):
        max_req, window = _get_limits()
        logger.warning(
            "rate_limit_exceeded",
            ip=ip,
            max_requests=max_req,
            window_secs=window,
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Rate limit exceeded: max {max_req} requests per "
                f"{window}s per IP. Try again shortly."
            ),
            headers={"Retry-After": str(window)},
        )
