"""Simple in-memory rate limiter for LLM calls."""

import time
from collections import deque


class RateLimiter:
    """Simple token bucket rate limiter for LLM calls."""

    def __init__(self, max_calls: int = 20, window_seconds: int = 60) -> None:
        self.max_calls = max_calls
        self.window = window_seconds
        self._calls: deque[float] = deque()

    def check_and_record(self) -> bool:
        """Return True if call is allowed, False if rate limited."""
        now = time.monotonic()
        # Remove old calls outside window
        while self._calls and self._calls[0] < now - self.window:
            self._calls.popleft()

        if len(self._calls) >= self.max_calls:
            return False

        self._calls.append(now)
        return True
