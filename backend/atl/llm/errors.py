"""Structured LLM error types for ATL."""
from __future__ import annotations


class LLMError(Exception):
    """
    Raised by LLM providers when a call fails in a classifiable way.

    error_code values:
      auth_error   — API key invalid or missing
      rate_limit   — API rate limit exceeded
      overload     — Provider overloaded / 529
      api_error    — Other HTTP-level error from the provider
    """

    def __init__(
        self,
        error_code: str,
        user_message: str,
        original: Exception | None = None,
    ) -> None:
        super().__init__(user_message)
        self.error_code = error_code
        self.user_message = user_message
        self.original = original
