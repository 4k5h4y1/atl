"""Base types for the ATL module system.

Every pipeline component is wrapped as a BaseModule. This gives
the user a toggleable, inspectable view of every processing stage —
analogous to enabling/disabling blades on a Check Point firewall.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class ModuleCategory(str, Enum):
    INGESTION   = "ingestion"    # Log detection, segmentation, metadata extraction
    PARSING     = "parsing"      # Signal extraction from logs
    INTELLIGENCE = "intelligence" # Input classification, triage, context tracking
    REASONING   = "reasoning"    # Scoring, gap analysis, LLM synthesis
    OUTPUT      = "output"       # Validation, question generation


# Category display metadata (colors match frontend)
CATEGORY_META: dict[ModuleCategory, dict[str, str]] = {
    ModuleCategory.INGESTION:    {"color": "#00BCD4", "label": "Ingestion"},
    ModuleCategory.PARSING:      {"color": "#4CAF50", "label": "Parsing"},
    ModuleCategory.INTELLIGENCE: {"color": "#2196F3", "label": "Intelligence"},
    ModuleCategory.REASONING:    {"color": "#9C27B0", "label": "Reasoning"},
    ModuleCategory.OUTPUT:       {"color": "#FF9800", "label": "Output"},
}


@dataclass
class ModuleInfo:
    """Metadata about a module — shown in the visual pipeline builder."""
    module_id: str
    display_name: str
    category: ModuleCategory
    description: str
    version: str = "1.0"
    enabled: bool = True
    is_required: bool = False       # Cannot be toggled off
    accepts_input: str = ""         # Human description of input
    produces_output: str = ""       # Human description of output
    depends_on: list[str] = field(default_factory=list)    # module_ids
    alternatives: list[str] = field(default_factory=list)  # module_ids that can replace this


@dataclass
class ModuleResult:
    """Standard output from a module execution."""
    module_id: str
    status: str                     # success | skipped | error | bypassed
    data: Any                       # The module's output
    duration_ms: float = 0.0
    error: Optional[str] = None
    metadata: dict = field(default_factory=dict)  # Extra info for GUI (token counts, etc.)


class BaseModule(ABC):
    """Every pipeline module must implement this interface.

    Think of each module as a Check Point blade:
    - It can be enabled or disabled independently
    - When disabled, data passes through unchanged (passthrough)
    - When enabled, it processes its input and produces output
    - Each module declares what it needs and what it produces
    """

    @abstractmethod
    def get_info(self) -> ModuleInfo:
        """Return static metadata about this module."""
        ...

    @abstractmethod
    async def execute(self, input_data: dict, context: dict) -> ModuleResult:
        """
        Run this module.

        input_data: dict of {module_id: ModuleResult} from upstream modules
        context: session state, config, raw_input, etc.
        Returns a ModuleResult with status and data.
        """
        ...

    async def passthrough(self, input_data: dict, context: dict) -> ModuleResult:
        """Default behavior when module is disabled — pass data through unchanged."""
        return ModuleResult(
            module_id=self.get_info().module_id,
            status="skipped",
            data=input_data,
            duration_ms=0.0,
            metadata={"reason": "module_disabled"},
        )
