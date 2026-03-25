"""Abstract base class that every LLM provider must implement."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class LLMResponse:
    """Standard response from any LLM provider."""
    text: str
    model: str
    provider: str
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    latency_ms: Optional[float] = None
    cost_estimate_usd: Optional[float] = None  # None = free / unknown


@dataclass
class LLMModelInfo:
    """Information about a single model offered by a provider."""
    id: str
    name: str
    context_window: int = 8192
    is_free: bool = False
    notes: str = ""


@dataclass
class LLMProviderInfo:
    """Metadata about a provider — returned to the GUI."""
    provider_id: str
    display_name: str
    models: list[LLMModelInfo] = field(default_factory=list)
    requires_api_key: bool = True
    is_local: bool = False
    is_free: bool = False
    status: str = "unknown"           # ready | no_key | no_credits | unreachable | not_installed
    status_message: str = ""
    setup_instructions: str = ""


class BaseLLMProvider(ABC):
    """Every LLM provider must implement this interface."""

    @abstractmethod
    async def complete(
        self,
        system: str,
        user: str,
        model: str,
        max_tokens: int,
    ) -> LLMResponse:
        """Send a prompt and return a completion."""
        ...

    @abstractmethod
    async def health_check(self) -> tuple[str, str]:
        """Return (status, message). Status values: ready | no_key | no_credits | unreachable."""
        ...

    @abstractmethod
    def get_info(self) -> LLMProviderInfo:
        """Return provider metadata for the GUI."""
        ...
